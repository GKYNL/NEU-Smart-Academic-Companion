"""Kaynak güncellemeleri, günün özeti ve yakın tarihler için bildirimler."""

from datetime import date, datetime, timedelta
import hashlib
import json
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .daily_overview import morning_overview, schedule_conflicts, school_zone
from .notice_rules import classify_notice, normalize_notice
from .reminders import (
    send_windows_notification,
    send_exam_reminder,
    send_academic_alert,
    send_morning_summary,
    send_conflict_warning,
)


def record_text(record):
    details = record.get("details", {})
    parts = [record.get(key, "") for key in ("title", "body", "notes")]
    parts.append(details.get("description", ""))
    return "\n".join(str(part or "") for part in parts)


class NotificationService:
    def __init__(
        self,
        repo,
        sender=None,
        clock=None,
        alert_sender=None,
        morning_sender=None,
        conflict_sender=None,
        exam_sender=None,
    ):
        self.repo = repo
        self.sender = sender or send_windows_notification
        self.alert_sender = alert_sender or send_academic_alert
        self.morning_sender = morning_sender or send_morning_summary
        self.conflict_sender = conflict_sender or send_conflict_warning
        self.exam_sender = exam_sender or send_exam_reminder
        self.clock = clock or (lambda: datetime.now().astimezone())

    def check(self, language="tr", source_current=True):
        enabled = self.repo.setting("notifications_enabled", "1") == "1"
        delivered = self._morning(language, enabled, source_current)
        if not source_current:
            return delivered
        events, due = self._claim_updates()
        changed = {
            (event["entity"], event["local_id"])
            for event in events
            if meaningful_change(event)
        }
        urgent, alert_sent = self._send_alerts(events, language, enabled)
        delivered = alert_sent or delivered

        changed -= urgent
        deadlines = 0
        tasks = {row["id"]: row for row in self.repo.tasks()} if due else {}
        for task_id in due:
            key = ("tasks", task_id)
            task = tasks.get(task_id)
            if not task or key in urgent:
                continue
            if enabled and task["kind"] == "Sınav":
                details = self.repo.details("tasks", task_id)
                if self._send(self.exam_sender, task["code"], task["due_date"],
                              details.get("time", ""), language):
                    delivered = True
                    changed.discard(key)
                    continue
            if key not in changed:
                deadlines += 1
        if enabled and (changed or deadlines):
            sent = self._send(self.sender, len(changed), deadlines, language)
            delivered = sent or delivered

        new_conflicts = []
        for conflict in schedule_conflicts(self.repo, self.clock()):
            if self._claim_receipt("notice_conflict_" + conflict["key"]):
                new_conflicts.append(conflict)
        if enabled and new_conflicts:
            sent = self._send(self.conflict_sender, len(new_conflicts), language)
            delivered = sent or delivered
        return delivered

    def _send_alerts(self, events, language, enabled):
        courses = {row["id"]: row for row in self.repo.courses()}
        urgent = set()
        delivered = False
        for event in events:
            identity = (event["entity"], event["local_id"])
            new = event["new"]
            course = courses.get(new.get("course_id"))
            text = normalize_notice(record_text(new))
            if not course or not text or text == normalize_notice(record_text(event["old"])):
                continue
            signal = classify_notice(record_text(new), default_subject="class")
            if signal is None:
                continue
            urgent.add(identity)
            receipt = self._key(
                "text", [event["source_id"], event["entity"], event["external_id"], text]
            )
            if self._claim_receipt(receipt) and enabled:
                sent = self._send(
                    self.alert_sender,
                    course["code"],
                    signal["kind"],
                    signal["subject"],
                    language,
                )
                delivered = sent or delivered
        return urgent, delivered

    @staticmethod
    def _send(sender, *args):
        try:
            return bool(sender(*args))
        except Exception:
            return False

    @staticmethod
    def _key(kind, values):
        digest = hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()
        return "notice_" + kind + "_" + digest

    def _claim_receipt(self, key, db=None):
        # Aynı kaydı uygulama ve Windows görevi birlikte kontrol edebilir.
        sql = "INSERT OR IGNORE INTO settings(key,value) VALUES(?, '1')"
        if db is not None:
            return db.execute(sql, (key,)).rowcount == 1
        with self.repo.connection() as db:
            return db.execute(sql, (key,)).rowcount == 1

    def _claim_updates(self):
        with self.repo.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            events = self._claim_changes(db)
            due = []
            for task_id, receipt in self._due_reminders():
                if self._claim_receipt(receipt, db):
                    due.append(task_id)
            return events, due

    def _claim_changes(self, db):
        rows = list(
            db.execute("SELECT * FROM record_changes WHERE seen=0 AND notified=0 ORDER BY id")
        )
        latest = {}
        for row in rows:
            db.execute("UPDATE record_changes SET notified=1 WHERE id=?", (row["id"],))
            key = (row["entity"], row["local_id"])
            event = self.repo._change_value(row)
            if key in latest:
                event["old"] = latest[key]["old"]
            latest[key] = event
        current = []
        for key, event in latest.items():
            newest = db.execute(
                "SELECT MAX(id) FROM record_changes WHERE entity=? AND local_id=?", key
            ).fetchone()[0]
            exists = db.execute(
                "SELECT 1 FROM imported_records WHERE entity=? AND local_id=?", key
            ).fetchone()
            if exists and newest == event["id"]:
                current.append(event)
        return current

    def _morning(self, language, enabled, source_current):
        now = self.clock()
        zone = school_zone(self.repo)
        now = now.replace(tzinfo=zone) if now.tzinfo is None else now.astimezone(zone)
        if not 8 <= now.hour < 12 or not self.repo.courses():
            return False
        overview = morning_overview(self.repo, now)
        if not self._claim_receipt("notice_morning_" + overview["date"]):
            return False
        if not enabled or self.repo.setting("morning_summary_enabled", "1") != "1":
            return False
        return self._send(self.morning_sender, overview, language, source_current)

    def _due_reminders(self):
        mappings = {
            row["local_id"]: (row["source_id"], row["external_id"])
            for row in self.repo.query(
                "SELECT source_id,external_id,local_id FROM imported_records WHERE entity='tasks'"
            )
        }
        now = self.clock()
        due = []
        for task in self.repo.tasks():
            if (
                task["done"]
                or task["id"] not in mappings
                or task["kind"] not in ("Ödev", "Proje", "Sınav")
            ):
                continue
            details = self.repo.details("tasks", task["id"])
            local_now = now
            if details.get("timezone"):
                try:
                    local_now = now.astimezone(ZoneInfo(details["timezone"]))
                except (ZoneInfoNotFoundError, ValueError):
                    pass
            today = local_now.date()
            due_date = date.fromisoformat(task["due_date"])
            if not today <= due_date <= today + timedelta(days=1):
                continue
            due_time = details.get("time", "")
            if due_date == today and due_time and due_time < local_now.strftime("%H:%M"):
                continue
            receipt = self._key(
                "due",
                [
                    *mappings[task["id"]],
                    task["due_date"],
                    due_time,
                    details.get("timezone", ""),
                ],
            )
            if self.repo.setting(receipt) != "1":
                due.append((task["id"], receipt))
        return due


def meaningful_change(event):
    old, new = event["old"], event["new"]
    if event["entity"] == "courses":
        return old.get("details", {}).get("grade_points") != new.get("details", {}).get("grade_points")
    if event["entity"] == "assessments":
        return new.get("score") is not None and old.get("score") != new.get("score")
    if event["entity"] != "tasks" or new.get("kind") not in ("Ödev", "Proje", "Sınav"):
        return False
    return (
        event["kind"] == "new"
        or old.get("due_date") != new.get("due_date")
        or any(
            old.get("details", {}).get(key) != new.get("details", {}).get(key)
            for key in ("time", "end_time", "timezone")
        )
    )
