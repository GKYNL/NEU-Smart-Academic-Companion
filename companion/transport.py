"""Yayımlanan hafta içi tarifesi. Konum veya ara durak varış tahmini üretmez."""

from datetime import date, datetime, time, timedelta
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

from .daily_overview import morning_overview, period_deadlines

BUS_URL = "https://bus.neu.edu.tr/"
CAMPUS_ZONE = ZoneInfo("Asia/Nicosia")


def campus_now(now=None):
    now = now or datetime.now(CAMPUS_ZONE)
    if now.tzinfo is None:
        return now.replace(tzinfo=CAMPUS_ZONE)
    return now.astimezone(CAMPUS_ZONE)


def load_timetable():
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    try:
        data = json.loads((root / "assets/bus-timetable.json").read_text("utf-8"))
        date.fromisoformat(data["verified_at"])
        for route in data["routes"]:
            route["weekdays"] = sorted(set(route["weekdays"]))
            for clock in route["weekdays"]:
                if time.fromisoformat(clock).strftime("%H:%M") != clock:
                    raise ValueError("Invalid bus time")
        return data
    except (OSError, ValueError, KeyError, TypeError):
        return {"verified_at": "", "routes": []}


def selected_route(repo, data):
    saved = repo.setting("bus_route")
    return next((route for route in data["routes"] if route["id"] == saved), None)


def next_departures(route, now=None, limit=3):
    if limit < 1:
        return []
    now = campus_now(now).replace(second=0, microsecond=0)
    departures = []
    for offset in range(8):
        day = now.date() + timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        for clock in route["weekdays"]:
            departure = datetime.combine(day, time.fromisoformat(clock), CAMPUS_ZONE)
            if departure >= now:
                departures.append(departure)
                if len(departures) == limit:
                    return departures
    return departures


def timetable_stale(data, now=None):
    try:
        age = (campus_now(now).date() - date.fromisoformat(data["verified_at"])).days
        return age < 0 or age > 7
    except (ValueError, KeyError):
        return True


def return_after_classes(repo, route, now=None):
    if not route or not route["campus_departure"]:
        return {"state": "inbound"}
    now = campus_now(now)
    day = now.date()
    while day.weekday() >= 5:
        day += timedelta(days=1)
    overview = morning_overview(repo, datetime.combine(day, time.min, CAMPUS_ZONE))
    if overview["timetable_pending"]:
        return {"state": "pending"}
    if not overview["classes"]:
        return {"state": "no_classes"}
    last_end = max(datetime.fromisoformat(row["end"]) for row in overview["classes"])
    ready = max(last_end + timedelta(minutes=10), now)
    departures = []
    for clock in route["weekdays"]:
        departure = datetime.combine(day, time.fromisoformat(clock), CAMPUS_ZONE)
        if departure >= ready:
            departures.append(departure)
    return {
        "state": "ready" if departures else "no_bus",
        "day": day,
        "class_end": last_end,
        "departures": departures[:3],
    }


def week_summary(repo, now=None):
    now = campus_now(now)
    monday = now.date() - timedelta(days=now.weekday())
    deadlines = period_deadlines(repo, monday)
    courses = repo.courses()
    return {
        "courses": len(courses),
        "credits": sum(row["credits"] for row in courses),
        "exams": sum(row["kind"] == "Sınav" for row in deadlines),
        "deadlines": sum(row["kind"] in ("Ödev", "Proje") for row in deadlines),
    }
