import calendar
from datetime import date
import flet as ft
from ..common import (
    RED,
    DARK,
    GRAY,
    BORDER,
    BACKGROUND,
    TINT,
    label,
    heading,
    icon_button,
    tabs,
    surface,
    icon_tile,
    section_title,
)
from .tasks import task_row
from ..alerts import conflict_panel
from .campus import date_row, source_status

MONTHS = [
    "",
    "Ocak",
    "Şubat",
    "Mart",
    "Nisan",
    "Mayıs",
    "Haziran",
    "Temmuz",
    "Ağustos",
    "Eylül",
    "Ekim",
    "Kasım",
    "Aralık",
]


def change_month(app, step):
    index = app.calendar_date.year * 12 + app.calendar_date.month - 1 + step
    app.calendar_date = date(index // 12, index % 12 + 1, 1)
    app.selected_day = None
    app.render()


def select_day(app, day):
    app.selected_day = day
    app.render()


def day_cell(app, day, tasks, campus_dates=()):
    if day == 0:
        return ft.Container(expand=True, height=78)
    current = app.calendar_date
    day_iso = date(current.year, current.month, day).isoformat()
    day_tasks = [task for task in tasks if task["due_date"] == day_iso]
    campus_day = any(row["start"] <= day_iso <= row["end"] for row in campus_dates)
    selected = app.selected_day == day_iso
    today = day_iso == date.today().isoformat()
    number = ft.Container(
        label(day, 14, "white" if selected else RED if today else DARK, selected or today),
        width=36,
        height=36,
        border_radius=11,
        alignment=ft.alignment.center,
        bgcolor=RED if selected else TINT if today else None,
    )
    controls = [number]
    if day_tasks:
        controls.append(
            ft.Row(
                [
                    ft.Container(width=5, height=5, border_radius=3, bgcolor=RED)
                    for task in day_tasks[:3]
                ],
                spacing=3,
                alignment=ft.MainAxisAlignment.CENTER,
            )
        )
    elif campus_day:
        controls.append(ft.Container(width=5, height=5, border_radius=3, bgcolor=GRAY))
    return ft.Container(
        ft.Column(controls, spacing=6, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        expand=True,
        height=78,
        padding=ft.padding.only(top=10),
        on_click=lambda event: select_day(app, day_iso),
    )


def build(app):

    def this_month(event):
        app.calendar_date = date.today().replace(day=1)
        app.selected_day = None
        app.render()

    current = app.calendar_date
    first_day = current.replace(day=1)
    last_day = current.replace(day=calendar.monthrange(current.year, current.month)[1])
    campus_dates = app.campus.dates(first_day, last_day)
    month_tasks = [
        task for task in app.tasks if task["due_date"].startswith(current.strftime("%Y-%m"))
    ]
    calendar_rows = [
        ft.Container(
            ft.Row(
                [
                    ft.Container(
                        label(app.t(day), 11, GRAY, True),
                        expand=True,
                        height=34,
                        alignment=ft.alignment.center,
                    )
                    for day in ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
                ],
                spacing=0,
            ),
            bgcolor=BACKGROUND,
            border_radius=8,
        )
    ]
    weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(current.year, current.month)
    for index, week in enumerate(weeks):
        cells = [day_cell(app, day, month_tasks, campus_dates) for day in week]
        calendar_rows.append(
            ft.Container(
                ft.Row(cells, spacing=0),
                border=(
                    ft.border.only(bottom=ft.BorderSide(1, BORDER))
                    if index < len(weeks) - 1
                    else None
                ),
            )
        )
    shown = []
    for task in sorted(month_tasks, key=lambda task: (task["due_date"], task["title"])):
        if app.selected_day is None or task["due_date"] == app.selected_day:
            shown.append(task_row(app, task))
    agenda_title = app.t("Bu ay")
    if app.selected_day:
        selected = date.fromisoformat(app.selected_day)
        agenda_title = f"{selected.day} {app.t(MONTHS[selected.month])}"
    reset = (
        ft.TextButton(app.t("Ayın tümü"), on_click=lambda event: select_day(app, None))
        if app.selected_day
        else None
    )
    agenda = [
        section_title(agenda_title, ft.Icons.EVENT_NOTE_OUTLINED, reset),
        ft.Container(height=4),
        *shown,
        *(
            []
            if shown
            else [
                ft.Container(
                    ft.Column(
                        [
                            ft.Icon(ft.Icons.EVENT_AVAILABLE_OUTLINED, color=GRAY, size=30),
                            label(app.t("Kayıt yok."), 13, GRAY),
                        ],
                        spacing=12,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    alignment=ft.alignment.center,
                    padding=ft.padding.symmetric(vertical=36),
                )
            ]
        ),
    ]
    month_header = ft.Row(
        [
            icon_tile(ft.Icons.CALENDAR_MONTH_OUTLINED),
            label(f"{app.t(MONTHS[current.month])} {current.year}", 18, bold=True),
            ft.Container(expand=True),
            ft.TextButton(app.t("Bu ay"), on_click=this_month),
            icon_button(
                ft.Icons.CHEVRON_LEFT,
                app.t("Önceki ay"),
                lambda event: change_month(app, -1),
            ),
            icon_button(
                ft.Icons.CHEVRON_RIGHT,
                app.t("Sonraki ay"),
                lambda event: change_month(app, 1),
            ),
        ],
        spacing=10,
    )
    side = [surface(ft.Column(agenda, spacing=8))]
    selected_dates = [
        row
        for row in campus_dates
        if app.selected_day is None or row["start"] <= app.selected_day <= row["end"]
    ]
    if selected_dates:
        side.append(
            surface(
                ft.Column(
                    [
                        section_title(app.t("Genel NEU takvimi"), ft.Icons.PUBLIC_OUTLINED),
                        source_status(app, "dates"),
                        *[date_row(app, row) for row in selected_dates[:6]],
                        ft.TextButton(
                            app.t("Tüm resmî tarihler"),
                            on_click=lambda event: open_campus_dates(app),
                        ),
                    ],
                    spacing=8,
                )
            )
        )
    conflicts = conflict_panel(app)
    if conflicts:
        side.append(conflicts)
    return [
        heading(app.t("Takvim")),
        tabs(app, [("calendar", "Aylık"), ("schedule", "Ders programı")], "calendar"),
        ft.ResponsiveRow(
            [
                ft.Container(
                    surface(
                        ft.Column(
                            [month_header, ft.Container(height=8), *calendar_rows], spacing=0
                        )
                    ),
                    col={"xs": 12, "lg": 7},
                ),
                ft.Container(
                    ft.Column(side, spacing=20),
                    col={"xs": 12, "lg": 5},
                ),
            ],
            spacing=24,
            run_spacing=20,
        ),
    ]


def open_campus_dates(app):
    app.campus_tab = "dates"
    app.go("campus")
