"""Daily source summary and real timetable overlaps."""

from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import json
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _zone(name, fallback):
    try:
        return ZoneInfo(name) if name else fallback
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        return fallback


def school_zone(repo):
    """Use an explicit campus setting, otherwise the university's local time."""
    default = ZoneInfo("Asia/Nicosia")
    for key in ("school_timezone", "study_timezone"):
        zone = _zone(repo.setting(key), None)
        if zone is not None:
            return zone
    return default


def _local_now(now, zone):
    if now is None:
        return datetime.now(zone)
    if now.tzinfo is None:
        return now.replace(tzinfo=zone)
    return now.astimezone(zone)


def _clock(value):
    try:
        return time.fromisoformat(value).replace(tzinfo=None) if value else None
    except (ValueError, TypeError):
        return None


def _event(entity, row, start, end, source_zone, day):
    stamp = start.isoformat() if start else day.isoformat()
    return {
        "key": f"{entity}:{row['id']}:{stamp}",
        "entity": entity,
        "id": row["id"],
        "course_id": row["course_id"],
        "code": row.get("code", ""),
        "title": row["title"],
        "kind": "class" if entity == "schedule" else row["kind"],
        "date": (start.date() if start else day).isoformat(),
        "start": start,
        "end": end,
        "room": row.get("room", ""),
        "source_timezone": str(source_zone),
    }


def _events(repo, day, days, zone):
    first = datetime.combine(day, time.min, zone)
    last = first + timedelta(days=days)
    classes, deadlines = [], []
    for row in repo.schedule():
        details = repo.details("schedule", row["id"])
        source_zone = _zone(details.get("timezone"), zone)
        start_clock, end_clock = _clock(row["start_time"]), _clock(row["end_time"])
        if start_clock is None or end_clock is None:
            continue
        source_day = first.astimezone(source_zone).date() - timedelta(days=1)
        final_day = last.astimezone(source_zone).date() + timedelta(days=1)
        while source_day <= final_day:
            if source_day.weekday() == row["weekday"]:
                start = datetime.combine(source_day, start_clock, source_zone).astimezone(zone)
                end = datetime.combine(source_day, end_clock, source_zone).astimezone(zone)
                if end > start and end > first and start < last:
                    classes.append(
                        _event("schedule", row, start, end, source_zone, source_day)
                    )
            source_day += timedelta(days=1)

    for row in repo.tasks():
        if row["done"]:
            continue
        details = repo.details("tasks", row["id"])
        source_zone = _zone(details.get("timezone"), zone)
        source_day = date.fromisoformat(row["due_date"])
        start_clock, end_clock = _clock(details.get("time")), _clock(details.get("end_time"))
        start = (
            datetime.combine(source_day, start_clock, source_zone).astimezone(zone)
            if start_clock
            else None
        )
        end = (
            datetime.combine(source_day, end_clock, source_zone).astimezone(zone)
            if start_clock and end_clock
            else None
        )
        if end is not None and end <= start:
            end = None
        local_day = start.date() if start else source_day
        if day <= local_day < day + timedelta(days=days):
            deadlines.append(_event("tasks", row, start, end, source_zone, source_day))
    classes.sort(key=lambda item: (item["start"], item["key"]))
    deadlines.sort(
        key=lambda item: (
            item["date"],
            item["start"].isoformat() if item["start"] else "~",
            item["key"],
        )
    )
    return classes, deadlines


def _public_event(event):
    return {
        key: value.isoformat() if isinstance(value, datetime) else value
        for key, value in event.items()
    }


def schedule_conflicts(repo, now=None, days=7):
    """Return upcoming intersections; date-only deadlines never create conflicts."""
    if days < 1:
        return []
    zone = school_zone(repo)
    now = _local_now(now, zone)
    classes, deadlines = _events(repo, now.date(), days, zone)
    exams = [
        item for item in deadlines if item["kind"] == "Sınav" and item["start"] is not None
    ]
    events = sorted(classes + exams, key=lambda item: (item["start"], item["key"]))
    conflicts = []
    for index, first in enumerate(events):
        for second in events[index + 1 :]:
            if first["end"] is None or second["end"] is None:
                if first["start"] != second["start"] or first["start"] < now:
                    continue
                start, end, kind = first["start"], None, "same_start"
            else:
                start = max(first["start"], second["start"])
                end = min(first["end"], second["end"])
                if start >= end or end <= now:
                    continue
                kind = "overlap"
            pair = sorted((first["key"], second["key"]))
            signature = "|".join(pair + [start.isoformat(), end.isoformat() if end else ""])
            conflicts.append(
                {
                    "key": sha256(signature.encode()).hexdigest()[:24],
                    "kind": kind,
                    "date": start.date().isoformat(),
                    "start": start.isoformat(),
                    "end": end.isoformat() if end else None,
                    "timezone": str(zone),
                    "course_ids": sorted({first["course_id"], second["course_id"]}),
                    "first": _public_event(first),
                    "second": _public_event(second),
                }
            )
    return sorted(conflicts, key=lambda item: (item["start"], item["key"]))


def _today_updates(repo, now, zone):
    rows = repo.query(
        "SELECT * FROM record_changes WHERE entity IN ('schedule','tasks','assessments','announcements') ORDER BY id"
    )
    latest = {}
    for row in rows:
        try:
            stamp = datetime.fromisoformat(row["changed_at"])
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            stamp = stamp.astimezone(zone)
            if stamp.date() != now.date() or stamp > now:
                continue
            old, new = json.loads(row["old_values"]), json.loads(row["new_values"])
        except (ValueError, TypeError):
            continue
        latest[(row["entity"], row["local_id"])] = {
            "id": row["id"],
            "entity": row["entity"],
            "local_id": row["local_id"],
            "kind": row["kind"],
            "changed_at": stamp.isoformat(),
            "course_id": new.get("course_id", old.get("course_id")),
            "title": new.get("title", old.get("title", "")),
            "old": old,
            "new": new,
        }
    return list(latest.values())


def period_deadlines(repo, first_day, days=7):
    _, deadlines = _events(repo, first_day, days, school_zone(repo))
    return [_public_event(item) for item in deadlines]


def morning_overview(repo, now=None):
    """Build a read-only summary of the campus day, without delivery side effects."""
    zone = school_zone(repo)
    now = _local_now(now, zone)
    classes, deadlines = _events(repo, now.date(), 1, zone)
    updates = _today_updates(repo, now, zone)
    scheduled_courses = set()
    for row in repo.schedule():
        start, end = _clock(row["start_time"]), _clock(row["end_time"])
        if start is not None and end is not None and start < end:
            scheduled_courses.add(row["course_id"])
    return {
        "date": now.date().isoformat(),
        "timezone": str(zone),
        "class_count": len(classes),
        "deadline_count": len(deadlines),
        "exam_count": sum(item["kind"] == "Sınav" for item in deadlines),
        "update_count": len(updates),
        "timetable_pending": sum(
            course["id"] not in scheduled_courses for course in repo.courses()
        ),
        "classes": [_public_event(item) for item in classes],
        "deadlines": [_public_event(item) for item in deadlines],
        "updates": updates,
    }
