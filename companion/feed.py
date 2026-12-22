"""Öğrenciye özel kaynağı okur ve yerel görüntüleme kopyasını yeniler."""

from datetime import date, datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
from threading import Lock

from .i18n import ValidationError
from .sources import JsonProvider, SqliteExportProvider, SOURCE_FIELDS, validate_snapshot


class AcademicFeed:
    def __init__(self, repo, provider, interval=60, label="Demo kaynağı"):
        self.repo = repo
        self.provider = provider
        self.interval = interval
        self.label = label
        self.status = "waiting"
        self.last_success = repo.setting("feed_last_success")
        self.lock = Lock()

    def refresh(self):
        with self.lock:
            try:
                # Keep app and background reads in order before either updates the cache.
                with self.repo.connection() as db:
                    db.execute("BEGIN IMMEDIATE")
                    snapshot = validate_snapshot(self.provider.fetch_snapshot())
                    changed = self._save(snapshot, db)
                    last_success = datetime.now(timezone.utc).isoformat()
                    db.execute(
                        "INSERT OR REPLACE INTO settings VALUES('feed_last_success',?)",
                        (last_success,),
                    )
                self.last_success = last_success
                self.status = "current"
                return changed
            except Exception:
                logging.exception("Akademik kaynak yenilenemedi; önceki kayıtlar korunuyor")
                self.status = "offline"
                return False

    def _save(self, snapshot, db):
        # Sadece satır sırası veya üretim saati değiştiyse tekrar yazma.
        content = {key: value for key, value in snapshot.items() if key != "generated_at"}
        for entity in SOURCE_FIELDS:
            content[entity] = sorted(snapshot[entity], key=lambda row: row["external_id"])
        digest = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
        source = snapshot["source_id"]
        bound = db.execute("SELECT value FROM settings WHERE key='feed_source'").fetchone()
        if bound and bound[0] != source:
            raise ValidationError("Öğrenci veya dönem kaynağı değişti.")
        previous = db.execute("SELECT value FROM settings WHERE key='feed_hash'").fetchone()
        baseline = db.execute(
            "SELECT value FROM settings WHERE key='feed_change_baseline'"
        ).fetchone()
        track_changes = bool(baseline and baseline[0] == source)
        if previous and previous[0] == digest:
            if not track_changes:
                db.execute(
                    "INSERT OR REPLACE INTO settings VALUES('feed_change_baseline',?)",
                    (source,),
                )
            return False
        mappings = {
            (row["entity"], row["external_id"]): row["local_id"]
            for row in db.execute(
                "SELECT * FROM imported_records WHERE source_id=?", (source,)
            )
        }
        if snapshot["complete"]:
            for entity in reversed(SOURCE_FIELDS):
                incoming_ids = {row["external_id"] for row in snapshot[entity]}
                for (kind, external), local in list(mappings.items()):
                    if kind == entity and external not in incoming_ids:
                        db.execute(f"DELETE FROM {entity} WHERE id=?", (local,))
                        db.execute(
                            "DELETE FROM imported_records WHERE source_id=? AND entity=? AND external_id=?",
                            (source, entity, external),
                        )
                        del mappings[(kind, external)]
        course_map = {
            external: local
            for (entity, external), local in mappings.items()
            if entity == "courses"
        }
        for entity, fields in SOURCE_FIELDS.items():
            for row in snapshot[entity]:
                external = row["external_id"]
                values = {key: row[key] for key in fields if key != "course_id"}
                if entity != "courses":
                    values["course_id"] = course_map[row["course_external_id"]]
                local = mappings.get((entity, external))
                old = {}
                if local is not None:
                    exists = db.execute(
                        f"SELECT * FROM {entity} WHERE id=?", (local,)
                    ).fetchone()
                    if not exists:
                        local = None
                    else:
                        old = {key: exists[key] for key in fields}
                        detail_row = db.execute(
                            "SELECT details FROM record_details WHERE entity=? AND local_id=?",
                            (entity, local),
                        ).fetchone()
                        old["details"] = json.loads(detail_row[0]) if detail_row else {}
                if local is None:
                    defaults = {
                        "courses": {"target": 60, "final_floor": 0, "attendance_min": 70},
                        "tasks": {"priority": "normal", "done": 0, "notes": ""},
                    }.get(entity, {})
                    insert = {**values, **defaults}
                    marks = ",".join("?" for key in insert)
                    local = db.execute(
                        f"INSERT INTO {entity}({','.join(insert)}) VALUES({marks})",
                        tuple(insert.values()),
                    ).lastrowid
                else:
                    columns = ",".join(f"{key}=?" for key in values)
                    db.execute(
                        f"UPDATE {entity} SET {columns} WHERE id=?",
                        (*values.values(), local),
                    )
                details = row.get("details", {})
                db.execute(
                    "INSERT OR REPLACE INTO record_details VALUES(?,?,?)",
                    (entity, local, json.dumps(details, sort_keys=True)),
                )
                new = {**values, "details": details}
                kind = self._change_kind(entity, old, new) if track_changes else ""
                if kind:
                    db.execute(
                        "INSERT INTO record_changes(entity,local_id,external_id,source_id,kind,old_values,new_values,changed_at) VALUES(?,?,?,?,?,?,?,?)",
                        (
                            entity,
                            local,
                            external,
                            source,
                            kind,
                            json.dumps(old, sort_keys=True),
                            json.dumps(new, sort_keys=True),
                            datetime.now(timezone.utc).isoformat(),
                        ),
                    )
                db.execute(
                    "INSERT OR REPLACE INTO imported_records VALUES(?,?,?,?,?)",
                    (source, entity, external, local, json.dumps(values, sort_keys=True)),
                )
                if entity == "courses":
                    course_map[external] = local
        for key, value in {
            "feed_source": source,
            "feed_hash": digest,
            "feed_change_baseline": source,
            "sample_notice": "1" if snapshot["is_demo"] else "0",
        }.items():
            db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, value))
        if "academic_record" in snapshot:
            if snapshot["academic_record"] is None:
                db.execute("DELETE FROM settings WHERE key='academic_record'")
            else:
                db.execute(
                    "INSERT OR REPLACE INTO settings VALUES('academic_record',?)",
                    (json.dumps(snapshot["academic_record"], sort_keys=True),),
                )
        return True

    @staticmethod
    def _change_kind(entity, old, new):
        if not old:
            if entity in ("tasks", "announcements"):
                return "new"
            if entity == "assessments" and new.get("score") is not None:
                return "published"
            return ""
        if (
            entity == "assessments"
            and old.get("score") is None
            and new.get("score") is not None
        ):
            return "published"

        def important(record):
            values = {
                key: value
                for key, value in record.items()
                if key not in ("details", "published_at")
            }
            details = record.get("details", {})
            values["details"] = {
                key: details[key]
                for key in ("description", "time", "end_time", "room", "timezone", "grade_points")
                if key in details
            }
            values["details"]["attachments"] = sorted(
                details.get("attachments", []), key=lambda item: (item["name"], item["url"])
            )
            return values

        return "changed" if important(old) != important(new) else ""


def configured_feed(repo, demo_timeline=False):
    path = None
    if not demo_timeline:
        explicit_path = os.environ.get("NEU_ACADEMIC_SOURCE")
        path = explicit_path or repo.setting("academic_source_path")
    if path:
        path = Path(path).expanduser().resolve()
        if explicit_path:
            repo.set_setting("academic_source_path", str(path))
        provider = (
            JsonProvider(path)
            if path.suffix.lower() == ".json"
            else SqliteExportProvider(path)
        )
        return AcademicFeed(repo, provider, label="Yetkili veri kaynağı")
    from .demo_feed import DemoProvider

    if demo_timeline:
        return AcademicFeed(repo, DemoProvider(True), interval=5)

    # Keep sample deadlines fixed when the app restarts on a different day.
    with repo.connection() as db:
        db.execute("INSERT OR IGNORE INTO settings VALUES('sample_start', ?)",
                   (date.today().isoformat(),))
    start = date.fromisoformat(repo.setting("sample_start"))
    return AcademicFeed(repo, DemoProvider(start_date=start))
