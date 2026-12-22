from datetime import date

import flet as ft

from ...academic import academic_overview
from ..charts import score_chart
from ..common import RED, DARK, GRAY, BORDER, TINT, label, heading, surface, section_title
from ..presentation import MONTHS
from .gpa import semester_panel


def performance_panel(app, compact=True, overview=None):
    overview = overview or academic_overview(app.repo, app.language)
    record = overview.get("academic_record") or {}
    header = section_title(
        app.t("Açıklanan notlar"),
        ft.Icons.BAR_CHART_ROUNDED,
        (
            ft.TextButton(app.t("Tümü"), on_click=lambda event: app.go("insights"))
            if compact
            else None
        ),
    )
    controls = [header]
    if record.get("gpa") is not None and record.get("gpa_scale"):
        controls.append(
            ft.Row(
                [
                    label(app.t("Genel not ortalaması"), 12, GRAY),
                    label(f"{record['gpa']:g} / {record['gpa_scale']:g}", 19, DARK, True),
                    *([label(record["term"], 11, GRAY)] if record.get("term") else []),
                ],
                wrap=True,
                spacing=14,
            )
        )
    semester = overview.get("semester", {})
    if semester.get("gpa") is not None:
        controls.append(ft.Row([
            label(app.t("Dönem ortalaması"), 12, GRAY),
            label(f"{semester['gpa']} / 4.00", 19, DARK, True),
            label(app.t("{n:g} kredi", n=semester["credits"]), 12, GRAY),
        ], spacing=14, wrap=True))
    controls += [
        label(app.t("Her çubuk bir değerlendirme · 0–100"), 11, GRAY),
        ft.Container(height=5),
        score_chart(app, overview["score_points"], compact),
    ]
    limit = 6 if compact else 10
    if len(overview["score_points"]) > limit:
        controls.append(
            label(
                app.t(
                    "{shown} / {total} değerlendirme gösteriliyor.",
                    shown=limit,
                    total=len(overview["score_points"]),
                ),
                11,
                GRAY,
            )
        )
    return surface(ft.Column(controls, spacing=12))


def open_priority(app, item):
    if item.get("task_id") is not None:
        task = next((row for row in app.repo.tasks() if row["id"] == item["task_id"]), None)
        if task is not None:
            app.dialogs.record("tasks", task)
            return
    route = {"grades": "grades", "attendance": "attendance", "tasks": "coursework"}
    app.go(route.get(item["kind"], "tasks"), item.get("course_id"))


def priority_panel(app, items):
    controls = [section_title(app.t("Öncelikler"), ft.Icons.FLAG_OUTLINED)]
    for item in items[:5]:
        urgent = item["severity"] >= 2
        controls.append(
            ft.Container(
                ft.Row(
                    [
                        ft.Container(
                            width=3,
                            height=38,
                            bgcolor=RED if urgent else "#B7BCC4",
                            border_radius=2,
                        ),
                        ft.Column(
                            [
                                label(item["title"], 14, bold=True),
                                label(item["reason"], 12, GRAY),
                            ],
                            spacing=5,
                            expand=True,
                        ),
                        ft.Icon(ft.Icons.CHEVRON_RIGHT, size=18, color=GRAY),
                    ],
                    spacing=13,
                ),
                padding=ft.padding.symmetric(vertical=15),
                border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
                on_click=lambda event, item=item: open_priority(app, item),
                ink=True,
            )
        )
    if not items:
        controls.append(
            ft.Container(
                label(app.t("Mevcut kayıtlarda öne çıkan bir uyarı yok."), 13, GRAY),
                padding=ft.padding.symmetric(vertical=20),
            )
        )
    controls.append(
        label(app.t("Kişisel değerlendirme · Resmî akademik karar değildir."), 11, GRAY)
    )
    return surface(ft.Column(controls, spacing=12))


def select_view(app, view):
    app.insight_view = view
    app.render()


def plan_preferences(app):
    value = app.repo.setting("study_daily_minutes", "90")
    if value not in ("30", "60", "90", "120"):
        value = "90"

    def change(event):
        app.repo.set_setting("study_daily_minutes", event.control.value)
        app.render()

    return ft.Dropdown(
        label=app.t("Günlük çalışma süresi"),
        value=value,
        options=[
            ft.dropdown.Option(str(minutes), f"{minutes} {app.t('dk')}")
            for minutes in (30, 60, 90, 120)
        ],
        on_change=change,
        width=215,
        dense=True,
        border_color=BORDER,
        focused_border_color=RED,
        text_size=13,
    )


def plan_panel(app, overview):
    days = []
    for day in overview["plan"]:
        selected_date = date.fromisoformat(day["date"])
        sessions = day["sessions"]
        content = []
        for session in sessions:
            content.append(
                ft.Container(
                    ft.Row(
                        [
                            ft.Column(
                                [
                                    label(session["start"], 14, RED, True),
                                    label(f"{session['duration']} {app.t('dk')}", 11, GRAY),
                                ],
                                width=58,
                                spacing=4,
                            ),
                            ft.Column(
                                [
                                    label(
                                        f"{session['code']} · {session['title']}",
                                        14,
                                        bold=True,
                                    ),
                                    label(session["reason"], 12, GRAY),
                                ],
                                spacing=4,
                                expand=True,
                            ),
                            label(session["end"], 12, GRAY),
                        ],
                        spacing=12,
                    ),
                    padding=ft.padding.symmetric(vertical=13),
                    border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
                    on_click=lambda event, session=session: open_priority(
                        app,
                        {"kind": "tasks" if "task_id" in session else "grades", **session},
                    ),
                    ink=True,
                )
            )
        if not sessions:
            content.append(
                ft.Container(
                    label(app.t("Planlanan oturum yok."), 12, GRAY),
                    padding=ft.padding.symmetric(vertical=15),
                )
            )
        days.append(
            ft.Row(
                [
                    ft.Container(
                        ft.Column(
                            [
                                label(selected_date.day, 22, RED, True),
                                label(MONTHS[app.language][selected_date.month - 1], 11, GRAY),
                            ],
                            spacing=3,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        width=52,
                        padding=ft.padding.symmetric(vertical=13),
                        bgcolor=TINT,
                        border_radius=9,
                    ),
                    ft.Column(content, spacing=0, expand=True),
                ],
                spacing=18,
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
        )
    controls = [
        section_title(app.t("7 günlük çalışma planı"), ft.Icons.EDIT_CALENDAR_OUTLINED),
        plan_preferences(app),
        label(app.t("Öneri · Yaklaşan tarihlere ve ders programına göre"), 12, GRAY),
    ]
    if overview.get("timezone"):
        zone = overview["timezone"]
        caption = {
            "Asia/Nicosia": "KKTC saati",
            "Europe/Nicosia": "KKTC saati",
            "Europe/Istanbul": "Türkiye saati",
        }.get(zone, zone)
        controls.append(label(app.t(caption), 11, GRAY))
    controls.extend(days)
    if overview.get("unallocated"):
        controls += [
            ft.Divider(color=BORDER),
            label(app.t("Bu haftaya sığmayanlar"), 14, bold=True),
        ]
        for item in overview["unallocated"]:
            controls.append(
                label(
                    f"{item['code']} · {item['title']} · {item['minutes']} {app.t('dk')}",
                    12,
                    GRAY,
                )
            )
    return surface(ft.Column(controls, spacing=18))


def build(app):
    overview = academic_overview(app.repo, app.language)
    view = getattr(app, "insight_view", "overview")
    choices = [("overview", "Genel görünüm"), ("gpa", "GPA"), ("plan", "Çalışma planı")]
    switch = ft.Row(
        [
            ft.TextButton(
                app.t(title),
                on_click=lambda event, view=value: select_view(app, view),
                style=ft.ButtonStyle(
                    color=RED if view == value else GRAY,
                    bgcolor=TINT if view == value else "transparent",
                    shape=ft.RoundedRectangleBorder(radius=8),
                    padding=ft.padding.symmetric(horizontal=18, vertical=14),
                ),
            )
            for value, title in choices
        ],
        spacing=8,
    )
    panels = [heading(app.t("Akademik durum")), switch]
    if view == "gpa":
        panels.append(semester_panel(app, overview["semester"]))
    elif view == "plan":
        panels.append(plan_panel(app, overview))
    else:
        panels.append(performance_panel(app, compact=False, overview=overview))
        panels.append(priority_panel(app, overview["priorities"]))
    return panels
