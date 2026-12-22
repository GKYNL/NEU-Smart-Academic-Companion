import flet as ft
from ..common import RED, GRAY, label, heading, empty, icon_tile, surface


def course_card(app, course):
    title = label(course["title"], 18, bold=True)
    title.max_lines = 2
    title.overflow = ft.TextOverflow.ELLIPSIS
    details = [label(course["code"], 12, RED, True), title]
    if course["instructor"]:
        details.append(label(course["instructor"], 12, GRAY))
    card = surface(
        ft.Column(
            [
                ft.Row(
                    [
                        icon_tile(ft.Icons.MENU_BOOK_OUTLINED),
                        ft.Icon(ft.Icons.ARROW_OUTWARD, size=18, color=GRAY),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Column(details, spacing=6),
            ],
            spacing=18,
        ),
    )
    card.ink = True
    card.on_click = lambda event: app.go("grades", course["id"])
    card.col = {"xs": 12, "md": 6}
    return card


def build(app):
    return [
        heading(app.t("Dersler")),
        (
            ft.ResponsiveRow(
                [course_card(app, course) for course in app.courses],
                spacing=18,
                run_spacing=18,
            )
            if app.courses
            else empty(app.t("Henüz açıklanan kayıt yok."))
        ),
    ]
