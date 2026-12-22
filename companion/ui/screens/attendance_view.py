import flet as ft

from ..common import RED, GRAY, BORDER, TINT, label, heading, surface, section_title
from ..presentation import short_date


def save_answer(app, key, status):
    if app.attendance.answer(key, status):
        app.render()


def question_row(app, row, compact=False):
    return ft.Container(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Column(
                            [
                                label(row["title"], 15, bold=True),
                                label(
                                    f"{row['code']} · {short_date(row['day'], app.language)} · {row['start_time']}–{row['end_time']}",
                                    11,
                                    GRAY,
                                ),
                            ],
                            spacing=5,
                            expand=True,
                        ),
                        ft.Icon(ft.Icons.HOW_TO_REG_OUTLINED, color=RED, size=24),
                    ],
                ),
                ft.Row(
                    [
                        ft.FilledButton(
                            app.t("Gittim"),
                            icon=ft.Icons.CHECK,
                            style=ft.ButtonStyle(bgcolor=RED, color="white", elevation=0),
                            on_click=lambda event: save_answer(app, row["key"], "present"),
                        ),
                        ft.OutlinedButton(
                            app.t("Gitmedim"),
                            icon=ft.Icons.CLOSE,
                            style=ft.ButtonStyle(color=GRAY, side=ft.BorderSide(1, BORDER)),
                            on_click=lambda event: save_answer(app, row["key"], "absent"),
                        ),
                        *(
                            []
                            if compact
                            else [
                                ft.TextButton(
                                    app.t("Ders iptaldi"),
                                    on_click=lambda event: save_answer(
                                        app, row["key"], "cancelled"
                                    ),
                                )
                            ]
                        ),
                    ],
                    spacing=8,
                    wrap=True,
                ),
            ],
            spacing=14,
        ),
        padding=ft.padding.symmetric(vertical=18),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
    )


def history_row(app, row):
    names = {"present": "Gittim", "absent": "Gitmedim", "cancelled": "Ders iptaldi"}
    status = names.get(row["status"], "Yanıt bekliyor")
    return ft.Container(
        ft.Row(
            [
                ft.Container(label(short_date(row["day"], app.language), 12, GRAY), width=64),
                ft.Column(
                    [label(row["code"], 13, bold=True), label(row["start_time"], 11, GRAY)],
                    spacing=4,
                    expand=True,
                ),
                label(app.t(status), 12, RED if row["status"] == "absent" else GRAY),
                ft.PopupMenuButton(
                    icon=ft.Icons.MORE_HORIZ,
                    icon_color=GRAY,
                    tooltip=app.t("Düzenle"),
                    items=[
                        ft.PopupMenuItem(
                            text=app.t(title),
                            on_click=lambda event, value=value: save_answer(
                                app, row["key"], value
                            ),
                        )
                        for value, title in names.items()
                    ],
                ),
            ],
            spacing=12,
        ),
        padding=ft.padding.symmetric(vertical=10),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
    )


def build(app):
    pending = app.attendance.pending()
    history = [row for row in app.attendance.history() if row["status"]]
    summary = app.attendance.summary()
    value = summary.get("percent")
    ring = ft.Stack(
        [
            ft.ProgressRing(
                value=value / 100 if value is not None else 0,
                width=104,
                height=104,
                stroke_width=8,
                color=RED,
                bgcolor=TINT,
            ),
            ft.Container(
                label(f"{value:.0f}%" if value is not None else "—", 25, bold=True),
                width=104,
                height=104,
                alignment=ft.alignment.center,
            ),
        ],
        width=104,
        height=104,
    )
    stats = surface(
        ft.Row(
            [
                ring,
                ft.Column(
                    [
                        label(app.t("Kişisel devam"), 18, bold=True),
                        label(
                            app.t(
                                "{present} / {held} ders",
                                present=summary["present"],
                                held=summary["held"],
                            ),
                            13,
                            GRAY,
                        ),
                        label(app.t("Yanıtsız dersler hesaba katılmaz."), 11, GRAY),
                    ],
                    spacing=8,
                    expand=True,
                ),
            ],
            spacing=24,
        )
    )
    courses = []
    for course in app.courses:
        item = app.attendance.summary(course["id"])
        percent = item.get("percent")
        courses.append(
            ft.Container(
                ft.Row(
                    [
                        ft.Column(
                            [
                                label(course["code"], 13, bold=True),
                                label(course["title"], 12, GRAY),
                                *([label(app.t("Devam eşiğinin altında"), 12, RED, True)]
                                  if item["at_risk"] else []),
                            ],
                            spacing=4,
                            expand=True,
                        ),
                        label(
                            f"{percent:.0f}%" if percent is not None else "—",
                            20,
                            RED if item.get("at_risk") else GRAY,
                            True,
                        ),
                    ],
                    spacing=16,
                ),
                padding=ft.padding.symmetric(vertical=16),
                border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
            )
        )

    minimum = ft.TextField(
        value=app.repo.setting("attendance_minimum", "70"),
        suffix_text="%",
        width=84,
        height=40,
        text_size=13,
        border_color=BORDER,
        keyboard_type=ft.KeyboardType.NUMBER,
        content_padding=10,
    )

    def change_minimum(event):
        try:
            number = float(str(minimum.value).replace(",", "."))
            if not 0 <= number <= 100:
                raise ValueError
        except (ValueError, TypeError):
            minimum.error_text = app.t("0–100 arası gir.")
            app.page.update()
            return
        app.repo.set_setting("attendance_minimum", f"{number:g}")
        app.render()

    minimum.on_submit = change_minimum
    threshold = ft.Row(
        [
            label(app.t("Kişisel uyarı eşiği"), 12, GRAY),
            minimum,
            ft.IconButton(
                ft.Icons.CHECK,
                icon_color=RED,
                tooltip=app.t("Kaydet"),
                on_click=change_minimum,
            ),
        ],
        spacing=12,
        wrap=True,
    )
    rows = [section_title(app.t("Derse gittin mi?"), ft.Icons.HOW_TO_REG_OUTLINED)]
    rows.extend(question_row(app, row) for row in pending)
    if not pending:
        rows.append(
            ft.Container(label(app.t("Yanıt bekleyen ders yok."), 13, GRAY), padding=20)
        )
    limit = getattr(app, "attendance_limit", 12)
    records = [section_title(app.t("Geçmiş kayıtlar"), ft.Icons.HISTORY)]
    records.extend(history_row(app, row) for row in history[:limit])
    if not history:
        records.append(label(app.t("Henüz kişisel kayıt yok."), 13, GRAY))
    if len(history) > limit:

        def more(event):
            app.attendance_limit = limit + 20
            app.render()

        records.append(ft.TextButton(app.t("Daha fazla"), on_click=more))
    return [
        heading(app.t("Devam"), app.t("Kişisel kayıt · Resmî yoklama değildir")),
        ft.ResponsiveRow(
            [
                ft.Container(
                    ft.Column(
                        [
                            surface(ft.Column(rows, spacing=8)),
                            surface(ft.Column(records, spacing=8)),
                        ],
                        spacing=20,
                    ),
                    col={"xs": 12, "lg": 8},
                ),
                ft.Container(
                    ft.Column(
                        [stats, surface(ft.Column([*courses, threshold], spacing=12))],
                        spacing=20,
                    ),
                    col={"xs": 12, "lg": 4},
                ),
            ],
            spacing=20,
            run_spacing=20,
        ),
    ]
