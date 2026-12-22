"""Gezinme ve uygulama penceresi. Ekranların içeriği screens klasöründedir."""

from datetime import date, datetime
import asyncio
import logging
from pathlib import Path
import sys
import flet as ft
from ..i18n import translate
from .. import __version__
from ..notifications import NotificationService
from ..attendance import AttendanceService
from ..attendance_windows import set_background_reminder, hold_app_mutex
from ..campus import CampusService

from .common import RED, DARK, GRAY, BORDER, BACKGROUND, SIDEBAR, TINT, label, icon_tile
from .dialogs import Dialogs
from .presentation import next_lesson, upcoming_items
from .update_panel import UpdatePanel
from .screens import (
    dashboard,
    courses,
    tasks,
    grades,
    calendar_view,
    settings,
    schedule,
    insights,
    attendance_view,
    buses,
    campus,
)

NAV = [
    ("dashboard", "Bugün", ft.Icons.HOME_OUTLINED),
    ("courses", "Dersler", ft.Icons.BOOK_OUTLINED),
    ("tasks", "Ödev ve sınavlar", ft.Icons.CHECKLIST),
    ("grades", "Notlar", ft.Icons.CALCULATE_OUTLINED),
    ("coursework", "Ödev ve sınavlar", ft.Icons.CHECKLIST),
    ("calendar", "Takvim", ft.Icons.CALENDAR_MONTH_OUTLINED),
    ("schedule", "Ders programı", ft.Icons.SCHEDULE),
    ("settings", "Ayarlar", ft.Icons.SETTINGS_OUTLINED),
    ("insights", "Durum", ft.Icons.INSIGHTS_OUTLINED),
    ("attendance", "Devam", ft.Icons.HOW_TO_REG_OUTLINED),
    ("buses", "Otobüsler", ft.Icons.DIRECTIONS_BUS_OUTLINED),
    ("campus", "Kampüs", ft.Icons.PUBLIC_OUTLINED),
]

SCREENS = {
    "buses": buses.build,
    "campus": campus.build,
    "dashboard": dashboard.build,
    "courses": courses.build,
    "tasks": tasks.build,
    "grades": grades.build,
    "coursework": tasks.build,
    "calendar": calendar_view.build,
    "settings": settings.build,
    "schedule": schedule.build,
    "insights": insights.build,
    "attendance": attendance_view.build,
}


class CompanionApp:
    def __init__(self, page, repo, feed=None):
        self.page = page
        self.repo = repo
        self.notifications = NotificationService(repo)
        self.attendance = AttendanceService(repo)
        self.campus = CampusService(repo)
        self.campus_tab = "news"
        self.campus_category = "all"
        self.campus_audience = "general"
        self.campus_busy = False
        self.insight_view = "overview"
        self.attendance_limit = 12
        self.feed = feed
        self.status_text = None
        saved_language = repo.setting("language", "tr")
        self.language = saved_language if saved_language in ("tr", "en") else "tr"
        self.route = "dashboard"
        self.course_id = None
        self.task_filter = "all"
        self.search = ""
        self.calendar_date = date.today().replace(day=1)
        self.selected_day = None
        self.home_day = None
        self.home_week_start = date.today()
        self.display_day = date.today()
        self.view_clock_key = None
        self.narrow = False
        self.shell = ft.Row(
            expand=True, spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH
        )
        self.dialogs = Dialogs(self)
        self.closed = False
        self.updater = UpdatePanel(self)

    def t(self, message, **values):
        return translate(self.language, message, **values)

    def change_language(self, language):
        self.repo.set_language(language)
        self.language = language
        self.update_locale()
        self.render()

    def update_locale(self):
        self.page.locale_configuration = ft.LocaleConfiguration(
            supported_locales=[ft.Locale("tr", "TR"), ft.Locale("en", "US")],
            current_locale=(
                ft.Locale("tr", "TR") if self.language == "tr" else ft.Locale("en", "US")
            ),
        )

    def start(self):
        hold_app_mutex()
        self.page.title = f"NEU Smart Academic Companion · {__version__}"
        self.page.padding = 0
        self.page.bgcolor = BACKGROUND
        self.page.theme_mode = ft.ThemeMode.LIGHT
        self.page.theme = ft.Theme(
            color_scheme_seed=RED,
            font_family="Segoe UI",
            use_material3=True,
            visual_density=ft.VisualDensity.COMFORTABLE,
        )
        self.update_locale()
        self.page.window.width = 1280
        self.page.window.height = 860
        self.page.window.min_width = 840
        self.page.window.min_height = 650
        root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
        icon = root / "assets" / "app.ico"
        if icon.exists():
            self.page.window.icon = str(icon)
        self.page.on_resized = self.resize
        self.page.on_disconnect = self.disconnect
        self.page.add(self.shell)
        self.render()
        self.page.run_task(self.initialize_background_reminder)
        if self.feed is not None:
            self.page.run_task(self.feed_loop)

    async def disconnect(self, event):
        self.closed = True

    async def initialize_background_reminder(self):
        key = "attendance_background_enabled"
        if sys.platform != "win32" or self.repo.setting(key, "1") != "1":
            return
        enabled = await asyncio.to_thread(set_background_reminder, True, self.repo.path)
        if self.repo.setting(key, "1") == "0":
            if enabled:
                await asyncio.to_thread(set_background_reminder, False, self.repo.path)
            return
        self.repo.set_setting(key, "1" if enabled else "0")
        if self.closed:
            return
        if self.route == "settings":
            self.render()
        if not enabled:
            self.notify(self.t("Windows hatırlatması ayarlanamadı."))

    async def feed_loop(self):
        while not self.closed:
            previous_status = self.feed.status
            changed = await asyncio.to_thread(self.feed.refresh)
            if self.closed:
                return
            await asyncio.to_thread(
                self.notifications.check,
                self.language,
                source_current=self.feed.status == "current",
            )
            try:
                await asyncio.to_thread(self.attendance.refresh, self.language)
            except Exception:
                logging.exception("Kişisel devam soruları yenilenemedi")
            await self.updater.check(automatic=True)
            campus_changed = await asyncio.to_thread(self.campus.refresh, self.language)
            if self.closed:
                return
            if (
                changed
                or campus_changed
                or previous_status != self.feed.status
                or self.clock_state() != self.view_clock_key
            ):
                self.render()
            elif self.status_text is not None:
                self.status_text.value = self.feed_status()
                self.page.update()
            await asyncio.sleep(self.feed.interval)

    async def refresh_campus(self):
        if self.campus_busy:
            return
        self.campus_busy = True
        self.render()
        try:
            await asyncio.to_thread(self.campus.refresh, self.language, True)
        finally:
            self.campus_busy = False
            if not self.closed:
                self.render()

    def clock_state(self, now=None):
        """Yalnızca ekrandaki gün veya sıradaki kayıt değiştiğinde yenile."""
        now = now or datetime.now().astimezone()
        state = [now.date().isoformat(), self.repo.setting("feed_hash")]
        if self.route in ("dashboard", "campus", "calendar"):
            state.append(self.campus.signature())
        if self.route in ("dashboard", "insights", "attendance", "grades"):
            state.append(
                tuple((row["key"], row["status"]) for row in self.attendance.history())
            )
        if self.route in ("insights", "schedule", "buses"):
            state.append(int(now.timestamp()) // 300)
        if self.route == "dashboard":
            from ..transport import load_timetable, selected_route, next_departures

            bus = selected_route(self.repo, load_timetable())
            if bus:
                state.append(tuple(value.isoformat() for value in next_departures(bus)))
            tasks = upcoming_items(
                self.repo.tasks(), self.repo.details, today=now.date(), now=now
            )
            state.append(tuple(row["id"] for row in tasks))
            lesson = next_lesson(self.repo.schedule(), self.repo.details, now=now)
            if lesson:
                row, start, end = lesson
                state.append(
                    (row["id"], start.isoformat(), end.isoformat(), start <= now < end)
                )
        return tuple(state)

    def feed_status(self):
        if self.feed is None:
            return self.t("Örnek dönem")
        status = self.t(
            {"waiting": "Yükleniyor", "current": "Güncel", "offline": "Çevrimdışı"}[
                self.feed.status
            ]
        )
        if self.feed.last_success:
            stamp = datetime.fromisoformat(self.feed.last_success).astimezone()
            status += " · " + stamp.strftime("%H:%M")
        return status

    def resize(self, event):
        narrow = (self.page.width or 1280) < 1000
        if narrow != self.narrow:
            self.render()

    def go(self, route, course_id=None):
        self.route = route
        if course_id is not None:
            self.course_id = course_id
        self.render()

    def current_course(self):
        for course in self.courses:
            if course["id"] == self.course_id:
                return course
        return None

    def notify(self, message):
        self.page.open(ft.SnackBar(label(message, color="white"), bgcolor=DARK))

    def navigation(self):
        active = self.route
        if active in ("grades", "coursework"):
            active = "courses"
        if active == "schedule":
            active = "calendar"

        def item(route, title, icon):
            selected = active == route
            return ft.Container(
                ft.Column(
                    [
                        icon_tile(
                            icon,
                            color="white" if selected else GRAY,
                            bgcolor=RED if selected else "transparent",
                            size=36,
                        ),
                        label(self.t(title), 10, RED if selected else GRAY, selected),
                    ],
                    spacing=4,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    alignment=ft.MainAxisAlignment.CENTER,
                ),
                height=62,
                width=80,
                ink=True,
                bgcolor=TINT if selected else SIDEBAR,
                border_radius=10,
                on_click=lambda event: self.go(route),
            )

        brand = ft.Container(
            label("N", 24, "white", True),
            width=38,
            height=38,
            bgcolor=RED,
            border_radius=9,
            alignment=ft.alignment.center,
        )
        languages = ft.Row(
            [
                ft.TextButton(
                    code.upper(),
                    on_click=lambda event, code=code: self.change_language(code),
                    style=ft.ButtonStyle(
                        color=RED if self.language == code else GRAY, padding=3
                    ),
                    width=34,
                )
                for code in ("tr", "en")
            ],
            spacing=0,
            alignment=ft.MainAxisAlignment.CENTER,
        )
        return ft.Container(
            ft.Column(
                [
                    ft.Container(brand, padding=ft.padding.only(top=18, bottom=26)),
                    ft.Column(
                        [
                            item("dashboard", "Bugün", ft.Icons.SPACE_DASHBOARD_OUTLINED),
                            item("insights", "Durum", ft.Icons.INSIGHTS_OUTLINED),
                            item("tasks", "Ödev / Sınav", ft.Icons.EVENT_NOTE_OUTLINED),
                            item("courses", "Dersler", ft.Icons.BOOK_OUTLINED),
                            item("calendar", "Takvim", ft.Icons.CALENDAR_MONTH_OUTLINED),
                            item("attendance", "Devam", ft.Icons.HOW_TO_REG_OUTLINED),
                            item("buses", "Otobüsler", ft.Icons.DIRECTIONS_BUS_OUTLINED),
                            item("campus", "Kampüs", ft.Icons.PUBLIC_OUTLINED),
                        ],
                        spacing=5,
                        expand=True,
                        scroll=ft.ScrollMode.AUTO,
                    ),
                    item("settings", "Ayarlar", ft.Icons.SETTINGS_OUTLINED),
                    languages,
                ],
                spacing=5,
                expand=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            width=96,
            padding=ft.padding.only(bottom=14),
            bgcolor=SIDEBAR,
            border=ft.border.only(right=ft.BorderSide(1, BORDER)),
        )

    def top_bar(self):
        self.status_text = label(self.feed_status(), 11, GRAY)
        controls = [label("NEU Companion", 15, DARK, True), ft.Container(expand=True)]
        if self.repo.setting("sample_notice") == "1":
            controls.append(label(self.t("Örnek dönem"), 11, GRAY))
        controls.extend(
            [
                ft.Icon(
                    (
                        ft.Icons.CLOUD_OFF_OUTLINED
                        if self.feed and self.feed.status == "offline"
                        else ft.Icons.CLOUD_DONE_OUTLINED
                    ),
                    size=16,
                    color=GRAY,
                ),
                self.status_text,
            ]
        )
        return ft.Container(
            ft.Row(controls, spacing=12),
            height=62,
            bgcolor="white",
            padding=ft.padding.symmetric(horizontal=32),
            border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
        )

    def render(self):
        today = date.today()
        if today != self.display_day:
            if self.home_day is None and self.home_week_start == self.display_day:
                self.home_week_start = today
            self.display_day = today
        self.narrow = (self.page.width or 1280) < 1000
        self.courses = self.repo.courses()
        self.tasks = self.repo.tasks()
        course_ids = [course["id"] for course in self.courses]
        if self.course_id not in course_ids:
            self.course_id = course_ids[0] if course_ids else None
        controls = SCREENS[self.route](self)
        content = ft.Container(
            ft.Column(
                controls,
                spacing=26,
                scroll=ft.ScrollMode.AUTO,
                expand=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            padding=ft.padding.symmetric(horizontal=24 if self.narrow else 38, vertical=28),
            expand=True,
        )
        self.shell.controls = [
            self.navigation(),
            ft.Column([self.top_bar(), content], expand=True, spacing=0),
        ]
        self.view_clock_key = self.clock_state()
        self.page.update()
