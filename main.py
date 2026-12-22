"""Uygulamanın başlangıç dosyası."""

import argparse
import sys
import logging
from logging.handlers import RotatingFileHandler
import sqlite3
from pathlib import Path

if __name__ == "__main__" and not getattr(sys, "frozen", False):
    if not (Path(__file__).parent / "scripts" / "bootstrap.py").is_file():
        input("Extract the entire ZIP first. / Önce ZIP'in tamamını çıkarın. [Enter]")
        raise SystemExit(1)
    from scripts.bootstrap import prepare

    prepare()

import flet as ft

from companion.storage import Repository, default_data_dir
from companion.ui import CompanionApp
from companion.feed import configured_feed
from companion import __version__

def configure_logging():
    try:
        folder = default_data_dir()
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            folder / "app.log", maxBytes=512_000, backupCount=2, encoding="utf-8"
        )
    except OSError:
        # Klasör açılamıyorsa hata ekranı yine de gösterilebilsin.
        handler = logging.NullHandler()
    logging.basicConfig(
        handlers=[handler],
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(message)s",
    )


def main(page: ft.Page):
    try:
        repository = Repository(default_data_dir() / "academic-feed.sqlite3", seed=False)
    except (OSError, sqlite3.Error, RuntimeError):
        logging.exception("Veritabanı açılamadı")
        page.title = "NEU Smart Academic Companion"
        page.add(
            ft.Text("NEU Companion", size=24, weight=ft.FontWeight.W_600),
            ft.Text("Veri klasörü açılamadı. / Could not open the data folder."),
            ft.Text(str(default_data_dir()), selectable=True),
        )
        return
    CompanionApp(page, repository, configured_feed(repository)).start()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--web", action="store_true")
    parser.add_argument("--port", type=int, default=8550)
    attendance_mode = parser.add_mutually_exclusive_group()
    attendance_mode.add_argument("--attendance-check", action="store_true")
    attendance_mode.add_argument("--background-check", action="store_true")
    attendance_mode.add_argument("--uninstall-cleanup", action="store_true")
    attendance_mode.add_argument("--attendance-action")
    parser.add_argument("--attendance-db", type=Path)
    args = parser.parse_args()
    if args.uninstall_cleanup:
        from companion.attendance_windows import remove_windows_integration

        raise SystemExit(0 if remove_windows_integration() else 2)
    has_attendance_action = args.attendance_action is not None
    headless_check = args.attendance_check or args.background_check
    if args.attendance_db is not None and not (headless_check or has_attendance_action):
        parser.error("--attendance-db requires a background check or attendance action")
    if headless_check or has_attendance_action:
        from companion.attendance import AttendanceService, consume_action, parse_action

        if has_attendance_action and parse_action(args.attendance_action) is None:
            raise SystemExit(2)
        database = args.attendance_db or default_data_dir() / "academic-feed.sqlite3"
        if not database.is_file():
            raise SystemExit(2)
        try:
            repository = Repository(database, seed=False)
            if has_attendance_action:
                accepted = consume_action(repository, args.attendance_action)
                raise SystemExit(0 if accepted else 2)
            language = repository.setting("language", "tr")
            if args.background_check:
                from companion.notifications import NotificationService

                try:
                    feed = configured_feed(repository)
                    feed.refresh()
                    NotificationService(repository).check(
                        language, source_current=feed.status == "current"
                    )
                    from companion.campus import CampusService

                    CampusService(repository).refresh(language)
                finally:
                    AttendanceService(repository).refresh(language)
            else:
                AttendanceService(repository).refresh(language)
        except (OSError, sqlite3.Error, RuntimeError):
            raise SystemExit(2)
        raise SystemExit(0)
    configure_logging()
    ft.app(
        target=main,
        view=ft.AppView.WEB_BROWSER if args.web else ft.AppView.FLET_APP,
        port=args.port if args.web else 0,
        host="127.0.0.1" if args.web else None,
    )
