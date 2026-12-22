"""Only show a schedule warning when published times actually conflict."""

from datetime import date, datetime

import flet as ft

from .common import BORDER, GRAY, RED, label, section_title, surface
from .presentation import short_date
from ..daily_overview import schedule_conflicts


def open_conflict(app, conflict, compact):
    exam = next(
        (
            event
            for event in (conflict["first"], conflict["second"])
            if event["entity"] == "tasks"
        ),
        None,
    )
    if compact and exam:
        selected = date.fromisoformat(conflict["date"])
        app.calendar_date = selected.replace(day=1)
        app.selected_day = selected.isoformat()
        app.go("calendar")
        return
    if exam:
        row = next((task for task in app.repo.tasks() if task["id"] == exam["id"]), None)
        if row:
            app.dialogs.record("tasks", row)
            return
    app.go("schedule")


def conflict_row(app, conflict, compact=False):
    events = [conflict["first"], conflict["second"]]
    title = " / ".join(
        f"{event['code']} · {app.t('Ders' if event['entity'] == 'schedule' else 'Sınav')}"
        for event in events
    )
    start = datetime.fromisoformat(conflict["start"])
    clock = start.strftime("%H:%M")
    if conflict["end"]:
        clock += "–" + datetime.fromisoformat(conflict["end"]).strftime("%H:%M")
    kind = "Aynı başlangıç saati" if conflict["kind"] == "same_start" else "Saatler çakışıyor"
    return ft.Container(
        ft.Row(
            [
                ft.Icon(ft.Icons.EVENT_BUSY_OUTLINED, color=RED, size=18),
                ft.Column(
                    [
                        label(title, 13, bold=True),
                        label(
                            f"{short_date(conflict['date'], app.language)} · {clock}", 12, GRAY
                        ),
                        label(app.t(kind), 11, RED),
                    ],
                    spacing=5,
                    expand=True,
                ),
                ft.Icon(ft.Icons.CHEVRON_RIGHT, color=GRAY, size=17),
            ],
            spacing=10,
        ),
        padding=ft.padding.symmetric(vertical=14),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
        border_radius=5,
        ink=True,
        on_click=lambda event: open_conflict(app, conflict, compact),
    )


def conflict_panel(app, compact=False, now=None):
    conflicts = schedule_conflicts(app.repo, now=now)
    if not conflicts:
        return None
    action = (
        ft.TextButton(app.t("Tümü"), on_click=lambda event: app.go("calendar"))
        if compact
        else None
    )
    shown = conflicts[:2] if compact else conflicts
    return surface(
        ft.Column(
            [
                section_title(app.t("Çakışmalar"), ft.Icons.EVENT_BUSY_OUTLINED, action),
                label(app.t("Önümüzdeki 7 gün"), 11, GRAY),
                *[conflict_row(app, item, compact) for item in shown],
            ],
            spacing=8,
        ),
        padding=18,
    )
