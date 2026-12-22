from datetime import datetime
from zoneinfo import ZoneInfo
import flet as ft
from ..common import RED, GRAY, BORDER, TINT, label, heading, tabs, surface

DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def zone_label(app, zone):
    if zone in ("Asia/Nicosia", "Europe/Nicosia"):
        return app.t("KKTC saati")
    if zone == "Europe/Istanbul":
        return app.t("Türkiye saati")
    return zone


def session_card(app, session, zone=""):
    return ft.Container(
        ft.Row(
            [
                ft.Container(
                    ft.Column(
                        [
                            label(session["start_time"], 16, RED, True),
                            label(session["end_time"], 12, GRAY),
                        ],
                        spacing=4,
                    ),
                    width=84,
                    padding=ft.padding.symmetric(horizontal=12, vertical=10),
                    border_radius=9,
                    bgcolor=TINT,
                ),
                ft.Column(
                    [
                        label(session["title"], 15, bold=True),
                        label(session["code"], 12, GRAY),
                        *([label(zone_label(app, zone), 11, GRAY)] if zone else []),
                    ],
                    spacing=5,
                    expand=True,
                ),
                *(
                    [
                        ft.Row(
                            [
                                ft.Icon(ft.Icons.LOCATION_ON_OUTLINED, size=15, color=GRAY),
                                label(session["room"], 13, GRAY),
                            ],
                            spacing=5,
                        )
                    ]
                    if session["room"]
                    else []
                ),
            ],
            spacing=24,
        ),
        padding=ft.padding.symmetric(vertical=14),
    )


def build(app):
    sessions = app.repo.schedule()
    zones = {
        row["id"]: app.repo.details("schedule", row["id"]).get("timezone", "")
        for row in sessions
    }
    unique_zones = set(zones.values())
    shared_zone = next(iter(unique_zones)) if len(unique_zones) == 1 else ""
    today = (
        datetime.now(ZoneInfo(shared_zone)).date() if shared_zone else datetime.now().date()
    )
    scheduled = {row["course_id"] for row in sessions}
    pending = [
        course["code"] for course in app.repo.courses() if course["id"] not in scheduled
    ]
    controls = [
        heading(app.t("Takvim"), zone_label(app, shared_zone)),
        tabs(app, [("calendar", "Aylık"), ("schedule", "Ders programı")], "schedule"),
    ]
    if pending:
        controls.append(
            surface(
                ft.Row(
                    [
                        ft.Icon(ft.Icons.SCHEDULE_OUTLINED, color=GRAY, size=20),
                        ft.Column(
                            [
                                label(app.t("Program bekleniyor"), 13, bold=True),
                                label(" · ".join(pending), 12, GRAY),
                            ],
                            spacing=5,
                            expand=True,
                        ),
                    ],
                    spacing=12,
                ),
                padding=16,
            )
        )
    if not sessions:
        if not pending:
            controls.append(
                surface(label(app.t("Ders programı henüz paylaşılmadı."), color=GRAY))
            )
        return controls
    days = []
    for day, name in enumerate(DAYS):
        day_sessions = sorted(
            [row for row in sessions if row["weekday"] == day],
            key=lambda row: row["start_time"],
        )
        if day >= 5 and not day_sessions:
            continue
        items = [
            session_card(app, row, "" if shared_zone else zones[row["id"]])
            for row in day_sessions
        ]
        is_today = day == today.weekday()
        days.append(
            ft.Container(
                ft.Row(
                    [
                        ft.Container(
                            ft.Row(
                                [
                                    ft.Container(
                                        width=4,
                                        height=20,
                                        border_radius=2,
                                        bgcolor=RED if is_today else TINT,
                                    ),
                                    label(app.t(name), 13, RED if is_today else GRAY, True),
                                ],
                                spacing=10,
                            ),
                            width=120,
                            padding=ft.padding.only(top=30),
                        ),
                        ft.Column(
                            items or [ft.Container(label("—", 13, GRAY), padding=14)],
                            spacing=0,
                            expand=True,
                        ),
                    ],
                    spacing=20,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                ),
                padding=ft.padding.symmetric(vertical=10),
                border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
            )
        )
    controls.append(surface(ft.Column(days, spacing=0)))
    return controls
