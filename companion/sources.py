"""Yetkili dışa aktarım verilerini ortak bir biçime çeviren salt okunur adaptörler."""

from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .domain import iso_date, number, text, time_value
from .i18n import ValidationError

SOURCE_FIELDS = {
    "courses": ("code", "title", "instructor", "credits"),
    "assessments": ("course_id", "title", "weight", "score", "is_final"),
    "tasks": ("course_id", "title", "due_date", "kind"),
    "schedule": ("course_id", "weekday", "start_time", "end_time", "room"),
    "announcements": ("course_id", "title", "body", "published_at"),
}


def safe_web_url(value):
    if not isinstance(value, str) or not value or len(value) > 2048:
        return ""
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value):
        return ""
    try:
        address = urlsplit(value)
        if (
            address.scheme.lower() not in ("http", "https")
            or not address.hostname
            or address.username is not None
            or address.password is not None
            or "\\" in value
        ):
            return ""
        address.port
    except ValueError:
        return ""
    return value


def normalize_details(value):
    """İsteğe bağlı kaynak alanları yoksa boş bırak; geçersiz bağlantıyı gösterme."""
    if not isinstance(value, dict):
        return {}
    details = {}
    for key, limit in (("description", 4000), ("room", 80), ("source_name", 100)):
        if isinstance(value.get(key), str) and value[key].strip():
            details[key] = value[key].strip()[:limit]
    for key in ("time", "end_time"):
        if value.get(key):
            try:
                details[key] = time_value(value[key])
            except (ValidationError, TypeError):
                pass
    if isinstance(value.get("timezone"), str):
        try:
            ZoneInfo(value["timezone"])
            details["timezone"] = value["timezone"]
        except (ZoneInfoNotFoundError, ValueError):
            pass
    source_url = safe_web_url(value.get("source_url"))
    if source_url:
        details["source_url"] = source_url
    if isinstance(value.get("published_at"), str):
        try:
            stamp = datetime.fromisoformat(value["published_at"].replace("Z", "+00:00"))
            if stamp.tzinfo is not None:
                details["published_at"] = stamp.astimezone(timezone.utc).isoformat()
        except ValueError:
            pass
    attachments = []
    if isinstance(value.get("attachments"), list):
        for item in value["attachments"][:10]:
            if not isinstance(item, dict):
                continue
            address = safe_web_url(item.get("url"))
            name = item.get("name")
            if address and isinstance(name, str) and name.strip():
                attachment = {"name": name.strip()[:160], "url": address}
                if attachment not in attachments:
                    attachments.append(attachment)
    if attachments:
        details["attachments"] = attachments
    return details


def academic_record(value):
    """GPA is supplied by the university, never inferred from assessment scores."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValidationError("Akademik kayıt geçersiz.")
    scale = number(value.get("gpa_scale"), "GPA ölçeği", 0.01, 100)
    record = {"gpa": number(value.get("gpa"), "GPA", 0, scale), "gpa_scale": scale}
    for field in ("term", "source_name"):
        if value.get(field):
            record[field] = text(value[field], "Akademik kayıt", 100)
    return record


class JsonProvider:
    def __init__(self, path):
        self.path = Path(path)

    def fetch_snapshot(self):
        if self.path.stat().st_size > 5_000_000:
            raise ValidationError("Kaynak dosyası çok büyük.")
        with self.path.open(encoding="utf-8-sig") as source:
            return validate_snapshot(json.load(source))


class SqliteExportProvider:
    """Sabit export_* sözleşmesini okur. Kaynak veritabanına yazmaz."""

    def __init__(self, path):
        self.path = Path(path).resolve()

    def fetch_snapshot(self):
        database = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)
        database.row_factory = sqlite3.Row
        try:
            database.execute("PRAGMA query_only=ON")
            database.execute("BEGIN")
            meta = dict(database.execute("SELECT key,value FROM snapshot_meta"))
            snapshot = {
                "schema_version": int(meta["schema_version"]),
                "source_id": meta["source_id"],
                "generated_at": meta["generated_at"],
                "is_demo": meta.get("is_demo") == "1",
                "complete": meta.get("complete") == "1",
            }
            if "academic_record" in meta:
                try:
                    snapshot["academic_record"] = json.loads(meta["academic_record"])
                except (ValueError, TypeError):
                    raise ValidationError("Akademik kayıt geçersiz.") from None
            tables = {
                row[0]
                for row in database.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            for entity, fields in SOURCE_FIELDS.items():
                if f"export_{entity}" not in tables:
                    if not snapshot["complete"] and entity != "courses":
                        continue
                    raise ValidationError("Tam kaynakta kayıt listesi eksik.")
                columns = ["external_id", *fields]
                if entity != "courses":
                    columns[1] = "course_external_id"
                available = {
                    row[1] for row in database.execute(f"PRAGMA table_info(export_{entity})")
                }
                if "details" in available:
                    columns.append("details")
                if entity == "courses" and "grade_points" in available:
                    columns.append("grade_points")
                query = f"SELECT {','.join(columns)} FROM export_{entity} LIMIT 5001"
                snapshot[entity] = [dict(row) for row in database.execute(query)]
                for row in snapshot[entity]:
                    if isinstance(row.get("details"), str):
                        try:
                            row["details"] = json.loads(row["details"])
                        except (ValueError, TypeError):
                            row["details"] = {}
            return validate_snapshot(snapshot)
        finally:
            database.close()


def validate_snapshot(snapshot):
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1:
        raise ValidationError("Kaynak veri biçimi desteklenmiyor.")
    result = {
        "schema_version": 1,
        "source_id": text(snapshot.get("source_id"), "Kaynak kimliği", 100),
        "generated_at": text(snapshot.get("generated_at"), "Kaynak tarihi", 60),
        "is_demo": snapshot.get("is_demo") is True,
        "complete": snapshot.get("complete") is True,
    }
    if "academic_record" in snapshot or result["complete"]:
        result["academic_record"] = academic_record(snapshot.get("academic_record"))
    try:
        datetime.fromisoformat(result["generated_at"].replace("Z", "+00:00"))
    except ValueError:
        raise ValidationError("Kaynak tarihi geçersiz.") from None
    course_ids = set()
    for entity in SOURCE_FIELDS:
        if result["complete"] and entity not in snapshot:
            raise ValidationError("Tam kaynakta kayıt listesi eksik.")
        rows = snapshot.get(entity, [])
        if not isinstance(rows, list) or len(rows) > 5000:
            raise ValidationError("Kaynak kayıt listesi geçersiz veya çok büyük.")
        result[entity] = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                raise ValidationError("Kaynak veri biçimi desteklenmiyor.")
            external_id = text(row.get("external_id"), "Dış kayıt kimliği", 100)
            if external_id in seen:
                raise ValidationError("Kaynakta tekrarlanan kayıt kimliği var.")
            seen.add(external_id)
            item = {"external_id": external_id}
            if entity == "courses":
                item.update(
                    code=text(row.get("code"), "Ders kodu", 30).upper(),
                    title=text(row.get("title"), "Ders adı", 120),
                    instructor=str(row.get("instructor", ""))[:100],
                    credits=number(row.get("credits", 3), "Kredi", 0, 30),
                )
                course_ids.add(external_id)
            else:
                parent = text(row.get("course_external_id"), "Dış ders kimliği", 100)
                if parent not in course_ids:
                    raise ValidationError("Kaynakta tanımlanmamış bir derse bağlı kayıt var.")
                item["course_external_id"] = parent
                if entity == "assessments":
                    if row.get("is_final") not in (0, 1, False, True):
                        raise ValidationError("Kaynak final işareti geçersiz.")
                    item.update(
                        title=text(row.get("title"), "Değerlendirme adı", 80),
                        weight=(
                            None
                            if row.get("weight") is None
                            else number(row["weight"], "Ağırlık", 0.01, 100)
                        ),
                        score=(
                            None if row.get("score") is None else number(row["score"], "Not")
                        ),
                        is_final=int(bool(row.get("is_final"))),
                    )
                elif entity == "tasks":
                    if row.get("kind") not in ("Ödev", "Sınav", "Proje", "Diğer"):
                        raise ValidationError("Geçerli bir görev türü seçin.")
                    item.update(
                        title=text(row.get("title"), "Başlık"),
                        due_date=iso_date(row.get("due_date")),
                        kind=row["kind"],
                    )
                elif entity == "schedule":
                    day = number(row.get("weekday"), "Gün", 0, 6)
                    start, end = time_value(row.get("start_time")), time_value(
                        row.get("end_time")
                    )
                    if int(day) != day or start >= end:
                        raise ValidationError("Kaynak ders saati geçersiz.")
                    item.update(
                        weekday=int(day),
                        start_time=start,
                        end_time=end,
                        room=str(row.get("room", ""))[:80],
                    )
                else:
                    published = text(row.get("published_at"), "Kaynak tarihi", 60)
                    try:
                        stamp = datetime.fromisoformat(published.replace("Z", "+00:00"))
                    except ValueError:
                        raise ValidationError("Kaynak tarihi geçersiz.") from None
                    if stamp.tzinfo is None:
                        raise ValidationError("Kaynak tarihi geçersiz.")
                    item.update(
                        title=text(row.get("title"), "Başlık"),
                        body=text(row.get("body"), "İçerik", 4000),
                        published_at=stamp.astimezone(timezone.utc).isoformat(),
                    )
            item["details"] = normalize_details(row.get("details"))
            if entity == "courses":
                # The adapter supplies the final course points on a 4.0 scale.
                details = row.get("details")
                saved = details.get("grade_points") if isinstance(details, dict) else None
                points = row.get("grade_points", saved)
                if points is not None:
                    if "credits" not in row:
                        raise ValidationError("Ders kredisi eksik.")
                    item["details"]["grade_points"] = number(points, "GPA", 0, 4)
            result[entity].append(item)
    codes = [course["code"] for course in result["courses"]]
    if len(codes) != len(set(codes)):
        raise ValidationError("Kaynakta aynı ders kodu birden fazla kez kullanılmış.")
    final_courses = set()
    for assessment in result["assessments"]:
        if not assessment["is_final"]:
            continue
        course_id = assessment["course_external_id"]
        if course_id in final_courses:
            raise ValidationError("Kaynakta bir ders için birden fazla final var.")
        final_courses.add(course_id)
    return result


def demo_snapshot(today=None):
    today = today or date.today()
    return {
        "schema_version": 1,
        "source_id": "FICTIONAL-UNIVERSITY-2026-FALL",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "is_demo": True,
        "courses": [
            {
                "external_id": "c101",
                "code": "DEMO-IMP101",
                "title": "Örnek Yazılım Tasarımı",
                "instructor": "Kurgusal Öğretim Üyesi E",
                "credits": 3,
            },
            {
                "external_id": "c102",
                "code": "DEMO-IMP102",
                "title": "Örnek Veri Analizi",
                "instructor": "Kurgusal Öğretim Üyesi F",
                "credits": 4,
            },
        ],
        "assessments": [
            {
                "external_id": "a1",
                "course_external_id": "c101",
                "title": "Vize",
                "weight": 40,
                "score": 68,
                "is_final": False,
            },
            {
                "external_id": "a2",
                "course_external_id": "c101",
                "title": "Final",
                "weight": 60,
                "score": None,
                "is_final": True,
            },
            {
                "external_id": "a3",
                "course_external_id": "c102",
                "title": "Vize",
                "weight": 40,
                "score": 75,
                "is_final": False,
            },
            {
                "external_id": "a4",
                "course_external_id": "c102",
                "title": "Final",
                "weight": 60,
                "score": None,
                "is_final": True,
            },
        ],
        "tasks": [
            {
                "external_id": "t1",
                "course_external_id": "c101",
                "title": "Kurgusal tasarım ödevi",
                "due_date": (today + timedelta(days=3)).isoformat(),
                "kind": "Ödev",
            },
            {
                "external_id": "t2",
                "course_external_id": "c102",
                "title": "Kurgusal veri projesi",
                "due_date": (today + timedelta(days=7)).isoformat(),
                "kind": "Proje",
            },
        ],
        "schedule": [
            {
                "external_id": "s1",
                "course_external_id": "c101",
                "weekday": 0,
                "start_time": "15:00",
                "end_time": "16:30",
                "room": "Örnek A101",
                "details": {"timezone": "Asia/Nicosia"},
            },
            {
                "external_id": "s2",
                "course_external_id": "c102",
                "weekday": 2,
                "start_time": "15:00",
                "end_time": "16:30",
                "room": "Örnek B102",
                "details": {"timezone": "Asia/Nicosia"},
            },
        ],
    }


def create_demo_database(path):
    """Sadece seçilen kurgusal deneme veritabanını oluşturur."""
    path = Path(path)
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    snapshot = demo_snapshot()
    db = sqlite3.connect(path)
    try:
        with db:
            db.execute("CREATE TABLE snapshot_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
            for key in ("schema_version", "source_id", "generated_at", "is_demo"):
                value = str(int(snapshot[key])) if key == "is_demo" else str(snapshot[key])
                db.execute("INSERT INTO snapshot_meta VALUES(?,?)", (key, value))
            for entity in SOURCE_FIELDS:
                rows = snapshot.get(entity, [])
                columns = ["external_id", *SOURCE_FIELDS[entity]]
                if entity != "courses":
                    columns[1] = "course_external_id"
                if any("details" in row for row in rows):
                    columns.append("details")
                db.execute(f"CREATE TABLE export_{entity}({','.join(columns)})")
                marks = ",".join("?" for _ in columns)
                db.executemany(
                    f"INSERT INTO export_{entity} VALUES({marks})",
                    [
                        tuple(
                            json.dumps(row.get(c, {})) if c == "details" else row[c]
                            for c in columns
                        )
                        for row in rows
                    ],
                )
    finally:
        db.close()
    return path
