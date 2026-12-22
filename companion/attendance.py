"""Ders sonu soruları ve öğrencinin resmî olmayan kişisel devam kaydı."""

from datetime import datetime, time, timedelta
import hashlib
import json
import re
import secrets
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .domain import attendance_summary
from .attendance_windows import send_attendance_notification


def _now(clock):
    value = clock()
    return value.astimezone() if value.tzinfo is None else value


def action_uri(key, token, status):
    if not re.fullmatch(r"[a-f0-9]{64}", key or ""):
        raise ValueError("Invalid attendance key")
    if not re.fullmatch(r"[a-f0-9]{64}", token or ""):
        raise ValueError("Invalid attendance token")
    if status not in ("present", "absent"):
        raise ValueError("Invalid attendance answer")
    return "neucompanion-attendance://answer/?" + urlencode(
        {"key": key, "token": token, "status": status}
    )


def _answer(db, question, status, now):
    session = "personal:" + question["key"][:32]
    db.execute(
        "INSERT INTO attendance(course_id,day,session,status) VALUES(?,?,?,?) "
        "ON CONFLICT(course_id,day,session) DO UPDATE SET status=excluded.status",
        (question["course_id"], question["day"], session, status),
    )
    db.execute(
        "UPDATE attendance_questions SET status=?,answered_at=?,token=NULL,token_expires=NULL WHERE key=?",
        (status, now.isoformat(), question["key"]),
    )


def parse_action(uri):
    """Dosya açmadan bağlantının tam biçimini kontrol eder."""
    if not isinstance(uri, str) or len(uri) > 512 or any(c.isspace() for c in uri):
        return None
    try:
        parts = urlsplit(uri)
        if (
            parts.scheme != "neucompanion-attendance"
            or parts.netloc != "answer"
            or parts.path not in ("", "/")
            or parts.fragment
        ):
            return None
        query = parse_qs(parts.query, strict_parsing=True, keep_blank_values=True)
        if set(query) != {"key", "token", "status"} or any(
            len(v) != 1 for v in query.values()
        ):
            return None
        key, token, status = (query[name][0] for name in ("key", "token", "status"))
        canonical = action_uri(key, token, status)
        if uri not in (canonical, canonical.replace("://answer/?", "://answer?", 1)):
            return None
        return {"key": key, "token": token, "status": status}
    except (ValueError, TypeError, KeyError):
        return None


def consume_action(repo, uri, clock=None):
    """Bildirim bağlantısı yalnızca kendi, süresi dolmamış tek kullanımlık kaydını yanıtlar."""
    action = parse_action(uri)
    if action is None:
        return False
    key, token, status = (action[name] for name in ("key", "token", "status"))
    try:
        now = _now(clock or (lambda: datetime.now().astimezone()))
        with repo.connection() as db:
            # The transaction also prevents two rapid toast clicks from answering twice.
            db.execute("BEGIN IMMEDIATE")
            question = db.execute(
                "SELECT * FROM attendance_questions WHERE key=?", (key,)
            ).fetchone()
            if not question or not question["token"] or question["status"] is not None:
                return False
            if not secrets.compare_digest(question["token"], token):
                return False
            expiry = datetime.fromisoformat(question["token_expires"])
            if expiry.tzinfo is None or now >= expiry:
                return False
            _answer(db, question, status, now)
        return True
    except (ValueError, TypeError, KeyError):
        return False


class AttendanceService:
    def __init__(self, repo, clock=None, sender=None):
        self.repo = repo
        self.clock = clock or (lambda: datetime.now().astimezone())
        self.sender = sender or (
            lambda question, present, absent, language: send_attendance_notification(
                question, present, absent, language, database_path=self.repo.path
            )
        )
        self._state = self._signature()

    def _signature(self):
        return [
            (row["key"], row["status"], row["answered_at"])
            for row in self.repo.query(
                "SELECT key,status,answered_at FROM attendance_questions ORDER BY key"
            )
        ]

    def _changed(self, changed):
        state = self._signature()
        changed = changed or state != self._state
        self._state = state
        return changed

    def refresh(self, language="tr"):
        now = _now(self.clock)
        changed = self._create_today(now)
        if self.repo.setting("attendance_notifications_enabled", "1") != "1":
            return self._changed(changed)
        for question in self.pending():
            if question["notified"]:
                continue
            # Previous unanswered days stay in the app, but do not produce old toasts.
            zone = self._zone(question["timezone"], now)
            local_now = now.astimezone(zone)
            if question["day"] != local_now.date().isoformat():
                continue
            token = secrets.token_hex(32)
            with self.repo.connection() as db:
                claimed = db.execute(
                    "UPDATE attendance_questions SET notified=1,token=?,token_expires=? "
                    "WHERE key=? AND notified=0 AND status IS NULL",
                    (token, (now + timedelta(days=7)).isoformat(), question["key"]),
                ).rowcount
            if not claimed:
                continue
            changed = True
            try:
                self.sender(
                    question,
                    action_uri(question["key"], token, "present"),
                    action_uri(question["key"], token, "absent"),
                    language,
                )
            except Exception:
                # Answers are always available inside the app if Windows rejects a toast.
                pass
        return self._changed(changed)

    check = refresh

    @staticmethod
    def _zone(name, now):
        try:
            return ZoneInfo(name) if name else now.tzinfo
        except (ZoneInfoNotFoundError, ValueError):
            return now.tzinfo

    def _create_today(self, now):
        mappings = {
            row["local_id"]: (row["source_id"], row["external_id"])
            for row in self.repo.query(
                "SELECT local_id,source_id,external_id FROM imported_records WHERE entity='schedule'"
            )
        }
        meetings = []
        for row in self.repo.schedule():
            details = self.repo.details("schedule", row["id"])
            zone = self._zone(details.get("timezone", ""), now)
            local_now = now.astimezone(zone)
            if row["weekday"] != local_now.weekday():
                continue
            day = local_now.date()
            end = datetime.combine(day, time.fromisoformat(row["end_time"]), zone)
            evening = datetime.combine(day, time(18), zone)
            meetings.append((row, details, day, max(end, evening)))
        # Even an early class is asked about after the last class of that day has ended.
        if not meetings or now < max(meeting[3] for meeting in meetings):
            return False
        changed = False
        with self.repo.connection() as db:
            for row, details, day, _ in meetings:
                source, external = mappings.get(
                    row["id"], (self.repo.setting("feed_source", "local"), str(row["id"]))
                )
                key = hashlib.sha256(
                    json.dumps([source, external, day.isoformat()]).encode()
                ).hexdigest()
                token = secrets.token_hex(32)
                created = db.execute(
                    "INSERT OR IGNORE INTO attendance_questions("
                    "key,source_id,external_id,course_id,schedule_id,day,start_time,end_time,"
                    "timezone,code,title,created_at,token,token_expires) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        key,
                        source,
                        external,
                        row["course_id"],
                        row["id"],
                        day.isoformat(),
                        row["start_time"],
                        row["end_time"],
                        details.get("timezone", ""),
                        row["code"],
                        row["title"],
                        now.isoformat(),
                        token,
                        (now + timedelta(days=7)).isoformat(),
                    ),
                ).rowcount
                changed = bool(created) or changed
        return changed

    def history(self, course_id=None):
        sql = "SELECT * FROM attendance_questions"
        args = ()
        if course_id is not None:
            sql += " WHERE course_id=?"
            args = (course_id,)
        return self.repo.query(sql + " ORDER BY day DESC,start_time,key", args)

    def pending(self, course_id=None):
        return [row for row in self.history(course_id) if row["status"] is None]

    def answer(self, key, status):
        if status not in ("present", "absent", "cancelled"):
            raise ValueError("Invalid attendance answer")
        with self.repo.connection() as db:
            question = db.execute(
                "SELECT * FROM attendance_questions WHERE key=?", (key,)
            ).fetchone()
            if not question:
                return False
            _answer(db, question, status, _now(self.clock))
        return True

    def summary(self, course_id=None):
        records = (
            self.repo.query("SELECT * FROM attendance")
            if course_id is None
            else self.repo.attendance(course_id)
        )
        try:
            minimum = float(self.repo.setting("attendance_minimum", "70"))
            if not 0 <= minimum <= 100:
                minimum = 70
        except (TypeError, ValueError):
            minimum = 70
        result = attendance_summary(records, minimum)
        result["pending"] = len(self.pending(course_id))
        return result
