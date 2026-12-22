from datetime import date, datetime, timedelta
import flet as ft
from ..common import (
    RED,
    GRAY,
    BORDER,
    TINT,
    label,
    heading,
    change_badge,
    icon_button,
    icon_tile,
    surface,
    section_title,
)
from ..presentation import short_date, upcoming_items, next_lesson
from .tasks import task_row
from .schedule import DAYS
from .insights import performance_panel
from .attendance_view import question_row
from ...academic import course_analysis
from ..alerts import conflict_panel
from ...notice_rules import classify_notice
from ...notifications import record_text
from ...reminders import notice_label
from ...transport import week_summary
from .buses import saved_bus_card
from .campus import dashboard_card


def semester_summary(app):
    summary = week_summary(app.repo)
    cells = []
    for key, title, icon, route in [
        ("courses", "Ders sayısı", ft.Icons.BOOK_OUTLINED, "courses"),
        ("credits", "Toplam kredi", ft.Icons.SCHOOL_OUTLINED, "courses"),
        ("exams", "Bu hafta sınav", ft.Icons.EVENT_OUTLINED, "tasks"),
        ("deadlines", "Bu hafta teslim", ft.Icons.CHECKLIST, "tasks"),
    ]:
        cells.append(
            ft.Container(
                surface(
                    ft.Row(
                        [
                            icon_tile(icon, size=36),
                            ft.Column(
                                [
                                    label(f"{summary[key]:g}", 26, bold=True),
                                    label(app.t(title), 11, GRAY),
                                ],
                                spacing=5,
                            ),
                        ],
                        spacing=14,
                    ),
                    padding=18,
                ),
                col={"xs": 6, "lg": 3},
                on_click=lambda event, route=route: app.go(route),
            )
        )
    return ft.ResponsiveRow(cells, spacing=14, run_spacing=14)


def select_home_day(app, day):
    value = day.isoformat() if isinstance(day, date) else day
    app.home_day = None if app.home_day == value else value
    app.render()


def move_week(app, step):
    app.home_week_start += timedelta(days=7 * step)
    app.home_day = None
    app.render()


def week_strip(app):
    start = app.home_week_start
    end = start + timedelta(days=6)
    names = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
    days = []
    schedule = app.repo.schedule()
    for offset in range(7):
        day = start + timedelta(days=offset)
        selected = app.home_day == day.isoformat()
        has_event = any(row["due_date"] == day.isoformat() for row in app.tasks) or any(
            row["weekday"] == day.weekday() for row in schedule
        )
        number_color = "white" if selected else RED if day == date.today() else "#242A30"
        days.append(
            ft.Container(
                ft.Column(
                    [
                        label(app.t(names[day.weekday()]), 11, "white" if selected else GRAY),
                        ft.Container(
                            label(day.day, 20, number_color, True),
                            width=38,
                            height=38,
                            alignment=ft.alignment.center,
                            bgcolor=None,
                            border_radius=19,
                        ),
                        ft.Container(
                            width=4,
                            height=4,
                            border_radius=2,
                            bgcolor=(
                                ("white" if selected else RED) if has_event else "transparent"
                            ),
                        ),
                    ],
                    spacing=9,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                expand=True,
                padding=ft.padding.symmetric(vertical=10),
                bgcolor=RED if selected else TINT if day == date.today() else "#F7F8FA",
                on_click=lambda event, day=day: select_home_day(app, day),
                border_radius=10,
                ink=True,
            )
        )
    return surface(
        ft.Column(
            [
                ft.Row(
                    [
                        icon_tile(ft.Icons.CALENDAR_MONTH_OUTLINED, size=32),
                        label(
                            f"{short_date(start, app.language)} – {short_date(end, app.language)}",
                            13,
                            bold=True,
                        ),
                        ft.Container(expand=True),
                        icon_button(
                            ft.Icons.CHEVRON_LEFT,
                            app.t("Önceki hafta"),
                            lambda event: move_week(app, -1),
                        ),
                        icon_button(
                            ft.Icons.CHEVRON_RIGHT,
                            app.t("Sonraki hafta"),
                            lambda event: move_week(app, 1),
                        ),
                    ],
                    spacing=10,
                ),
                ft.Row(days, spacing=6),
            ],
            spacing=16,
        ),
        padding=18,
    )


def announcement_row(app, row):
    badge = change_badge(app, "announcements", row["id"])
    signal = classify_notice(
        record_text({**row, "details": app.repo.details("announcements", row["id"])}),
        default_subject="class",
    )
    metadata = [label(row["code"], 11, GRAY)]
    if signal:
        metadata.append(label(notice_label(signal["kind"], app.language), 11, RED))
    if badge:
        metadata.append(badge)
    return ft.Container(
        ft.Row(
            [
                icon_tile(
                    ft.Icons.PRIORITY_HIGH if signal else ft.Icons.CAMPAIGN_OUTLINED,
                    color=RED if signal else GRAY,
                    bgcolor=TINT if signal else "#F2F3F6",
                    size=36,
                ),
                ft.Column(
                    [
                        label(row["title"], 14, bold=True),
                        ft.Row(metadata, spacing=8, wrap=True),
                    ],
                    spacing=5,
                    expand=True,
                ),
                ft.Icon(ft.Icons.CHEVRON_RIGHT, size=18, color=GRAY),
            ],
            spacing=14,
        ),
        padding=ft.padding.symmetric(vertical=16),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
        border_radius=6,
        ink=True,
        on_click=lambda event: app.dialogs.record("announcements", row),
    )


def lesson_row(app, row):
    return ft.Container(
        ft.Row(
            [
                ft.Container(
                    label(row["start_time"], 14, RED, True),
                    width=48,
                    height=50,
                    alignment=ft.alignment.center,
                    bgcolor=TINT,
                    border_radius=8,
                ),
                ft.Column(
                    [
                        label(row["title"], 15, bold=True),
                        label(f"{row['code']} · {row['end_time']}", 11, GRAY),
                    ],
                    spacing=5,
                    expand=True,
                ),
                label(row["room"], 12, GRAY),
                ft.Icon(ft.Icons.CHEVRON_RIGHT, size=18, color=GRAY),
            ],
            spacing=16,
        ),
        padding=ft.padding.symmetric(vertical=18),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
        on_click=lambda event: app.go("schedule"),
    )


def agenda(app):
    if app.home_day:
        selected = date.fromisoformat(app.home_day)
        rows = [
            (row["start_time"], lesson_row(app, row))
            for row in app.repo.schedule()
            if row["weekday"] == selected.weekday()
        ]
        rows += [
            (
                app.repo.details("tasks", row["id"]).get("time", "23:59"),
                task_row(app, row, show_date=False),
            )
            for row in app.tasks
            if row["due_date"] == app.home_day
        ]
        title = f"{short_date(app.home_day, app.language)} · {app.t(DAYS[selected.weekday()])}"
        controls = [control for _, control in sorted(rows, key=lambda item: item[0])]
    else:
        title = app.t("Yaklaşanlar")
        controls = [
            task_row(app, row, compact=True)
            for row in upcoming_items(app.tasks, app.repo.details)
        ]
    return surface(
        ft.Column(
            [
                section_title(
                    title,
                    ft.Icons.EVENT_NOTE_OUTLINED,
                    ft.TextButton(app.t("Tümü"), on_click=lambda event: app.go("tasks")),
                ),
                ft.Container(height=8),
                *controls,
                *(
                    []
                    if controls
                    else [
                        ft.Container(
                            label(app.t("Kayıt yok."), 13, GRAY),
                            padding=ft.padding.symmetric(vertical=24),
                        )
                    ]
                ),
            ],
            spacing=0,
        )
    )


def next_class(app):
    following = next_lesson(app.repo.schedule(), app.repo.details)
    controls = [
        ft.Row(
            [
                icon_tile(ft.Icons.SCHOOL_OUTLINED, "white", "#22FFFFFF", size=34),
                label(app.t("Sıradaki ders"), 12, "white"),
                ft.Container(expand=True),
                ft.Icon(ft.Icons.NORTH_EAST, color="white", size=18),
            ],
            spacing=10,
        )
    ]
    if following:
        row, start, end = following
        now = datetime.now(start.tzinfo)
        day = (
            app.t("Şimdi")
            if start <= now < end
            else (
                app.t("Bugün")
                if start.date() == now.date()
                else short_date(start.date(), app.language)
            )
        )
        controls += [
            ft.Container(
                label(row["start_time"], 42, "white", True), padding=ft.padding.only(top=8)
            ),
            label(row["title"], 17, "white", True),
            label(row["code"], 12, "#F2C7D3"),
            ft.Container(height=4),
            ft.Divider(height=1, color="#33FFFFFF"),
            ft.Row(
                [
                    label(f"{day} · {row['end_time']}", 12, "white"),
                    ft.Container(expand=True),
                    *(
                        [
                            ft.Icon(ft.Icons.LOCATION_ON_OUTLINED, size=14, color="white"),
                            label(row["room"], 12, "white"),
                        ]
                        if row["room"]
                        else []
                    ),
                ]
            ),
        ]
    else:
        controls.append(label(app.t("Program açıklanmadı."), 15, "white"))
    return ft.Container(
        ft.Stack(
            [
                ft.Container(
                    ft.Icon(ft.Icons.ACCOUNT_BALANCE_OUTLINED, size=128, color="#13FFFFFF"),
                    top=42,
                    right=-18,
                ),
                ft.Container(ft.Column(controls, spacing=10), padding=22),
            ]
        ),
        bgcolor=RED,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        border_radius=12,
        on_click=lambda event: app.go("schedule"),
    )


def personal_risks(app):
    rows = [
        item
        for course in app.courses
        for item in course_analysis(app.repo, course, app.language)["reasons"]
    ]
    rows.sort(key=lambda row: -row["severity"])
    if not rows:
        return None
    controls = [section_title(app.t("Öncelikler"), ft.Icons.FLAG_OUTLINED)]
    for row in rows[:2]:
        controls.append(
            ft.Container(
                ft.Column(
                    [label(row["title"], 13, bold=True), label(row["reason"], 12, GRAY)],
                    spacing=6,
                ),
                padding=ft.padding.symmetric(vertical=12),
                on_click=lambda event, row=row: app.go(
                    "attendance" if row["kind"] == "attendance" else "grades", row["course_id"]
                ),
            )
        )
    return surface(ft.Column(controls, spacing=8))


def build(app):
    today = date.today()
    left = [] if app.home_day else [performance_panel(app, compact=True)]
    left.append(agenda(app))
    news = app.repo.announcements()
    if news:
        left.append(
            surface(
                ft.Column(
                    [
                        section_title(app.t("Duyurular"), ft.Icons.CAMPAIGN_OUTLINED),
                        *[announcement_row(app, row) for row in news[:2]],
                    ],
                    spacing=0,
                )
            )
        )
    right = [] if app.home_day else [next_class(app)]
    campus_news = dashboard_card(app)
    if campus_news:
        left.append(campus_news)
    right.append(week_strip(app))
    right.append(saved_bus_card(app))
    conflicts = conflict_panel(app, compact=True)
    if conflicts:
        right.append(conflicts)
    pending = app.attendance.pending()
    if pending:
        right.append(
            surface(
                ft.Column(
                    [
                        section_title(app.t("Derse gittin mi?"), ft.Icons.HOW_TO_REG_OUTLINED),
                        question_row(app, pending[0], compact=True),
                        ft.TextButton(
                            app.t("Tümü"), on_click=lambda event: app.go("attendance")
                        ),
                    ],
                    spacing=8,
                )
            )
        )
    risks = personal_risks(app)
    if risks:
        right.append(risks)
    return [
        heading(
            app.t("Bugün"),
            f"{short_date(today, app.language)} · {app.t(DAYS[today.weekday()])}",
        ),
        semester_summary(app),
        ft.ResponsiveRow(
            [
                ft.Container(ft.Column(left, spacing=20), col={"xs": 12, "lg": 8}),
                ft.Container(ft.Column(right, spacing=20), col={"xs": 12, "lg": 4}),
            ],
            spacing=20,
            run_spacing=20,
        ),
    ]
