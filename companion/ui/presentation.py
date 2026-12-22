"""Ekranlarda kullanılan kısa tarih ve sıralama kuralları."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MONTHS = {
    "tr": ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"],
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
}


def short_date(value, language="tr", year=False):
    day = date.fromisoformat(str(value)[:10])
    month = MONTHS[language][day.month - 1]
    text = f"{day.day} {month}" if language == "tr" else f"{month} {day.day}"
    return text + (f" {day.year}" if year else "")


def upcoming_items(tasks, details_for, today=None, now=None):
    now = now or datetime.now().astimezone()
    today = today or now.date()
    rows = []
    metadata = {}
    for row in tasks:
        details = details_for("tasks", row["id"])
        metadata[row["id"]] = details
        local_now = now
        if details.get("timezone"):
            try:
                local_now = now.astimezone(ZoneInfo(details["timezone"]))
            except ZoneInfoNotFoundError:
                pass
        day = local_now.date() if details.get("timezone") else today
        if row["due_date"] < day.isoformat():
            continue
        if row["due_date"] == day.isoformat() and details.get(
            "time", "23:59"
        ) < local_now.strftime("%H:%M"):
            continue
        rows.append(row)
    rows.sort(
        key=lambda row: (
            row["due_date"],
            metadata[row["id"]].get("time", "23:59"),
            row["id"],
        )
    )
    selected = rows[:3]
    exam = next((row for row in rows if row["kind"] == "Sınav"), None)
    if exam and exam not in selected:
        selected = rows[:2] + [exam]
    return selected


def next_lesson(schedule, details_for, now=None):
    now = now or datetime.now().astimezone()
    candidates = []
    for row in schedule:
        timezone = now.tzinfo
        zone_name = details_for("schedule", row["id"]).get("timezone")
        if zone_name:
            try:
                timezone = ZoneInfo(zone_name)
            except ZoneInfoNotFoundError:
                pass
        local_now = now.astimezone(timezone)
        day = local_now.date() + timedelta(days=(row["weekday"] - local_now.weekday()) % 7)
        start = datetime.fromisoformat(f"{day}T{row['start_time']}").replace(tzinfo=timezone)
        end = datetime.fromisoformat(f"{day}T{row['end_time']}").replace(tzinfo=timezone)
        if end <= local_now:
            start += timedelta(days=7)
            end += timedelta(days=7)
        candidates.append((max(start, local_now), row, start, end))
    return min(candidates, key=lambda item: item[0])[1:] if candidates else None
