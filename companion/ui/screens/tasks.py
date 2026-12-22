from datetime import date
import flet as ft
from ..presentation import MONTHS
from ..common import (
    RED,
    GRAY,
    BORDER,
    TINT,
    label,
    heading,
    empty,
    icon_button,
    course_header,
    change_badge,
    icon_tile,
    surface,
    section_title,
)


def task_row(app, task, compact=False, show_date=True):
    metadata = app.repo.details("tasks", task["id"])
    badge = change_badge(app, "tasks", task["id"])
    day = date.fromisoformat(task["due_date"])
    days = (day - date.today()).days
    icon = ft.Icons.SCHOOL_OUTLINED if task["kind"] == "Sınav" else ft.Icons.ARTICLE_OUTLINED
    date_column = ft.Container(
        ft.Column(
            [
                label(day.day, 24, RED if days == 0 else "#242A30", True),
                label(MONTHS[app.language][day.month - 1], 11, GRAY),
                *([label(day.year, 10, GRAY)] if day.year != date.today().year else []),
            ],
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        width=48,
        padding=ft.padding.symmetric(vertical=7),
        bgcolor=TINT,
        border=ft.border.only(top=ft.BorderSide(2, RED)),
        border_radius=8,
    )

    def details(event):
        app.dialogs.record("tasks", task)

    return ft.Container(
        ft.Row(
            [
                (date_column if show_date else icon_tile(icon, size=48)),
                ft.Column(
                    [
                        label(task["title"], 15, bold=True),
                        ft.Row(
                            [
                                label(f"{task['code']} · {app.t(task['kind'])}", 11, GRAY),
                                *([badge] if badge else []),
                            ],
                            spacing=8,
                        ),
                    ],
                    spacing=5,
                    expand=True,
                ),
                *([label(metadata["time"], 12, GRAY)] if metadata.get("time") else []),
                ft.Icon(ft.Icons.CHEVRON_RIGHT, size=18, color=GRAY),
            ],
            spacing=16,
        ),
        on_click=details,
        padding=ft.padding.symmetric(horizontal=4, vertical=14),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
        border_radius=6,
        ink=True,
    )


def build(app):
    def change_filter(key):
        app.task_filter = key
        app.render()

    def search(event):
        app.search = search_field.value.strip()
        app.render()

    filters = ft.Row(
        [
            ft.TextButton(
                app.t(title),
                icon=icon,
                on_click=lambda event, key=key: change_filter(key),
                style=ft.ButtonStyle(
                    color="white" if app.task_filter == key else GRAY,
                    bgcolor=RED if app.task_filter == key else "white",
                    icon_size=16,
                    shape=ft.RoundedRectangleBorder(radius=7),
                    padding=ft.padding.symmetric(horizontal=12, vertical=12),
                ),
            )
            for key, title, icon in [
                ("all", "Tümü", ft.Icons.FORMAT_LIST_BULLETED),
                ("assignments", "Ödevler", ft.Icons.ARTICLE_OUTLINED),
                ("exams", "Sınavlar", ft.Icons.SCHOOL_OUTLINED),
            ]
        ],
        spacing=6,
    )
    search_field = ft.TextField(
        hint_text=app.t("Ara"),
        value=app.search,
        width=220,
        height=42,
        text_size=13,
        border_color=BORDER,
        border_radius=7,
        content_padding=10,
        bgcolor="white",
        on_submit=search,
    )
    search_field.suffix = icon_button(ft.Icons.SEARCH, app.t("Ara"), search)
    records = app.tasks
    if app.route == "coursework":
        records = [row for row in records if row["course_id"] == app.course_id]
    today = date.today().isoformat()
    records = sorted(records, key=lambda row: (row["due_date"] < today, row["due_date"]))
    rows = []
    history_started = False
    for task in records:
        if app.task_filter == "assignments" and task["kind"] == "Sınav":
            continue
        if app.task_filter == "exams" and task["kind"] != "Sınav":
            continue
        if app.search.casefold() in (task["title"] + task["code"]).casefold():
            if task["due_date"] < today and not history_started:
                rows.append(
                    ft.Container(
                        label(app.t("Geçmiş"), 12, GRAY), padding=ft.padding.only(top=22)
                    )
                )
                history_started = True
            rows.append(task_row(app, task))
    controls = [
        (
            course_header(app)
            if app.route == "coursework"
            else heading(app.t("Ödev ve sınavlar"))
        ),
        ft.Row(
            [filters, search_field], wrap=True, alignment=ft.MainAxisAlignment.SPACE_BETWEEN
        ),
        (
            surface(
                ft.Column(rows, spacing=0),
                padding=ft.padding.symmetric(horizontal=20, vertical=4),
            )
            if rows
            else surface(empty(app.t("Henüz açıklanan kayıt yok.")))
        ),
    ]
    if app.route == "coursework":
        from .dashboard import announcement_row

        news = app.repo.announcements(app.course_id)
        if news:
            controls.append(
                surface(
                    ft.Column(
                        [
                            section_title(app.t("Duyurular"), ft.Icons.CAMPAIGN_OUTLINED),
                            *[announcement_row(app, row) for row in news],
                        ],
                        spacing=8,
                    )
                )
            )
    return controls
