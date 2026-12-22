"""Kampüs önbelleği ve hatırlatmaları. Kişisel ders kayıtlarından ayrıdır."""

from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import threading
from urllib.error import HTTPError
from xml.etree.ElementTree import ParseError

from .campus_sources import (
    SOURCES,
    fetch_public,
    parse_rss,
    parse_calendar,
    news_record,
    date_record,
)
from .reminders import send_campus_notification
from .transport import campus_now


def bundled_campus():
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return json.loads((root / "assets/campus.json").read_text("utf-8"))


class CampusService:
    def __init__(self, repo, fetcher=None, clock=None, sender=None):
        self.repo = repo
        self.path = repo.path.with_name(repo.path.stem + "-campus.sqlite3")
        self.fetcher = fetcher or fetch_public
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.sender = sender or send_campus_notification
        self.lock = threading.Lock()
        data = bundled_campus()
        self.directory = data["directory"]
        self.academic_year = data["academic_year"]
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS items(source TEXT, id TEXT, body TEXT NOT NULL,
                    PRIMARY KEY(source,id));
                CREATE TABLE IF NOT EXISTS state(source TEXT PRIMARY KEY, status TEXT NOT NULL,
                    checked_at TEXT NOT NULL, next_attempt TEXT NOT NULL, live INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS receipts(key TEXT PRIMARY KEY);
            """)
            for source in SOURCES:
                if db.execute("SELECT 1 FROM state WHERE source=?", (source,)).fetchone():
                    continue
                rows = (
                    data["dates"]
                    if source == "dates"
                    else [
                        row
                        for row in data["news"]
                        if (news_record(row)["category"] == "news") == (source == "news")
                    ]
                )
                normalizer = date_record if source == "dates" else news_record
                self._replace(db, source, [normalizer(row) for row in rows])
                db.execute(
                    "INSERT INTO state VALUES(?,?,?,?,0)",
                    (source, "snapshot", data["verified_at"] + "T00:00:00+02:00", ""),
                )

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            with db:
                yield db
        finally:
            db.close()

    def _replace(self, db, source, rows):
        db.execute("DELETE FROM items WHERE source=?", (source,))
        db.executemany(
            "INSERT OR REPLACE INTO items VALUES(?,?,?)",
            [(source, row["id"], json.dumps(row, ensure_ascii=False)) for row in rows],
        )

    def state(self, source):
        with self.connection() as db:
            return dict(db.execute("SELECT * FROM state WHERE source=?", (source,)).fetchone())

    def fresh(self, source):
        checked = datetime.fromisoformat(self.state(source)["checked_at"])
        return timedelta(0) <= self.clock() - checked <= timedelta(days=7)

    def records(self, source):
        with self.connection() as db:
            return [
                json.loads(row[0])
                for row in db.execute("SELECT body FROM items WHERE source=?", (source,))
            ]

    def signature(self):
        with self.connection() as db:
            rows = [
                tuple(row)
                for row in db.execute("SELECT source,id,body FROM items ORDER BY source,id")
            ]
            states = [
                tuple(row)
                for row in db.execute(
                    "SELECT source,status,checked_at FROM state ORDER BY source"
                )
            ]
        return hashlib.sha256(json.dumps([rows, states]).encode()).hexdigest()

    def news(self, category="all", audience="all"):
        items = {}
        for source in ("announcements", "news"):
            for row in self.records(source):
                items[row["id"]] = row
        rows = [
            row
            for row in items.values()
            if (category == "all" or row["category"] == category)
            and (audience == "all" or row["audience"] in ("general", audience))
        ]
        return sorted(rows, key=lambda row: row["published_at"], reverse=True)

    def dates(self, first=None, last=None, audience="general"):
        rows = self.records("dates")
        rows = [
            row
            for row in rows
            if (not first or row["end"] >= str(first))
            and (not last or row["start"] <= str(last))
            and (audience == "all" or row["audience"] in ("general", audience))
        ]
        return sorted(rows, key=lambda row: (row["start"], row["title"]))

    def _claim_attempt(self, source, force):
        now = self.clock()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            state = dict(
                db.execute("SELECT * FROM state WHERE source=?", (source,)).fetchone()
            )
            next_attempt = (
                datetime.fromisoformat(state["next_attempt"]) if state["next_attempt"] else now
            )
            # Engellenen kaynağı yenile düğmesiyle tekrar tekrar zorlamayız.
            if next_attempt > now and (not force or state["status"] == "blocked"):
                return None
            db.execute(
                "UPDATE state SET next_attempt=? WHERE source=?",
                ((now + timedelta(minutes=30)).isoformat(), source),
            )
            return state

    def _receipt(self, key):
        with self.connection() as db:
            return (
                db.execute("SELECT 1 FROM receipts WHERE key=?", (key,)).fetchone() is not None
            )

    def _remember(self, key):
        with self.connection() as db:
            db.execute("INSERT OR IGNORE INTO receipts VALUES(?)", (key,))

    def _claim_receipt(self, key):
        with self.connection() as db:
            return db.execute("INSERT OR IGNORE INTO receipts VALUES(?)", (key,)).rowcount == 1

    def _forget(self, keys):
        with self.connection() as db:
            db.executemany("DELETE FROM receipts WHERE key=?", [(key,) for key in keys])

    def _notify_news(self, source, rows, first_live, language):
        pending = []
        for row in rows:
            revision = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
            key = "news:" + row["id"] + ":" + revision
            if self._receipt(key):
                continue
            recent = (
                timedelta(0)
                <= self.clock() - datetime.fromisoformat(row["published_at"])
                <= timedelta(days=2)
            )
            notify = (
                not first_live and recent and row["important"] and row["audience"] == "general"
            )
            enabled = (
                self.repo.setting("notifications_enabled", "1") == "1"
                and self.repo.setting("campus_notifications_enabled", "1") == "1"
            )
            if not notify or not enabled:
                self._remember(key)
            elif self._claim_receipt(key):
                pending.append(key)
        if pending and not self.sender("news", len(pending), language):
            self._forget(pending)

    def refresh(self, language="tr", force=False):
        if not self.lock.acquire(blocking=False):
            return False
        changed = False
        try:
            export = os.environ.get("NEU_CAMPUS_SOURCE")
            if export:
                changed = self._refresh_export(Path(export), language)
            else:
                for source, url in SOURCES.items():
                    previous = self._claim_attempt(source, force)
                    if previous is None:
                        continue
                    try:
                        body = self.fetcher(url)
                        rows = parse_calendar(body) if source == "dates" else parse_rss(body)
                        changed |= self._accept(
                            source, rows, self.clock().isoformat(), previous, language
                        )
                    except (OSError, ValueError, TypeError, ParseError) as error:
                        blocked = isinstance(error, HTTPError) and error.code in (
                            401,
                            403,
                            429,
                        )
                        delay = timedelta(days=1) if blocked else timedelta(minutes=30)
                        with self.connection() as db:
                            db.execute(
                                "UPDATE state SET status=?,next_attempt=? WHERE source=?",
                                (
                                    "blocked" if blocked else "offline",
                                    (self.clock() + delay).isoformat(),
                                    source,
                                ),
                            )
                        changed |= previous["status"] != ("blocked" if blocked else "offline")
            self.check_reminders(language)
            return changed
        finally:
            self.lock.release()

    def _accept(self, source, rows, checked, previous, language):
        before = self.records(source)
        incoming = rows
        if source != "dates":
            # RSS yalnızca son haberleri içerir; eski ilanları sırf listeden düştü diye silmeyiz.
            saved = {row["id"]: row for row in before}
            saved.update({row["id"]: row for row in rows})
            rows = sorted(saved.values(), key=lambda row: row["published_at"], reverse=True)[
                :200
            ]
        with self.connection() as db:
            self._replace(db, source, rows)
            db.execute(
                "UPDATE state SET status='current',checked_at=?,live=1 WHERE source=?",
                (checked, source),
            )
        if source != "dates":
            self._notify_news(source, incoming, not previous["live"], language)
        return {row["id"]: row for row in before} != {
            row["id"]: row for row in rows
        } or previous["status"] != "current"

    def _refresh_export(self, path, language):
        try:
            if path.stat().st_size > 1_500_000:
                raise ValueError("Campus export too large")
            data = json.loads(path.read_text("utf-8-sig"))
            checked = datetime.fromisoformat(data["checked_at"])
            if checked.tzinfo is None or checked > self.clock() + timedelta(minutes=5):
                raise ValueError("Invalid campus export date")
            dates = [date_record(row) for row in data["dates"]]
            news = [news_record(row) for row in data["news"]]
            if len(dates) > 500 or len(news) > 200:
                raise ValueError("Campus export too large")
        except (OSError, ValueError, KeyError, TypeError):
            changed = any(self.state(name)["status"] != "offline" for name in SOURCES)
            with self.connection() as db:
                db.execute(
                    "UPDATE state SET status='offline' WHERE source IN ('dates','announcements','news')"
                )
            return changed
        states = {name: self.state(name) for name in SOURCES}
        changed = (
            self.records("dates") != dates
            or self.news() != sorted(news, key=lambda row: row["published_at"], reverse=True)
            or any(
                state["status"] != "current" or state["checked_at"] != checked.isoformat()
                for state in states.values()
            )
        )
        # İki bölüm aynı dışa aktarımın parçasıdır; yarım kayıt bırakmayız.
        with self.connection() as db:
            for name, rows in (("dates", dates), ("announcements", news), ("news", [])):
                self._replace(db, name, rows)
                db.execute(
                    "UPDATE state SET status='current',checked_at=?,live=1,next_attempt=? WHERE source=?",
                    (
                        checked.isoformat(),
                        (self.clock() + timedelta(minutes=5)).isoformat(),
                        name,
                    ),
                )
        self._notify_news("announcements", news, not states["announcements"]["live"], language)
        return changed

    def check_reminders(self, language="tr"):
        if (
            not self.fresh("dates")
            or self.repo.setting("notifications_enabled", "1") != "1"
            or self.repo.setting("campus_notifications_enabled", "1") != "1"
        ):
            return False
        today = campus_now(self.clock()).date()
        due = []
        for row in self.dates(today, today + timedelta(days=3)):
            remaining = (date.fromisoformat(row["end"]) - today).days
            key = f"date:{row['id']}:{remaining}"
            if (
                row["kind"] == "deadline"
                and remaining in (0, 1, 3)
                and self._claim_receipt(key)
            ):
                due.append(key)
        if due and self.sender("dates", len(due), language):
            return True
        if due:
            self._forget(due)
        return False
