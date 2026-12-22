"""Ekranlarda kullanılan küçük arayüz yardımcıları."""

import flet as ft

RED = "#BD0034"
DARK = "#242A30"
GRAY = "#798087"
BORDER = "#E9EBEF"
BACKGROUND = "#F5F6F8"
SIDEBAR = "#FFFFFF"
TINT = "#FAEDF1"


def label(value, size=14, color=DARK, bold=False):
    weight = ft.FontWeight.W_600 if bold else ft.FontWeight.NORMAL
    return ft.Text(str(value), size=size, color=color, weight=weight)


def icon_tile(icon, color=RED, bgcolor=TINT, size=42):
    return ft.Container(
        ft.Icon(icon, size=round(size * 0.48), color=color),
        width=size,
        height=size,
        bgcolor=bgcolor,
        border_radius=round(size * 0.28),
        alignment=ft.alignment.center,
    )


def surface(content, padding=22):
    return ft.Container(
        content,
        bgcolor="white",
        padding=padding,
        border=ft.border.all(1, BORDER),
        border_radius=12,
    )


def section_title(text, icon, action=None):
    return ft.Row(
        [
            icon_tile(icon, size=32),
            label(text, 16, bold=True),
            ft.Container(expand=True),
            *([action] if action else []),
        ],
        spacing=10,
    )


def change_badge(app, entity, local_id):
    change = app.repo.change(entity, local_id)
    if change is None:
        return None
    text = "Yeni" if change["kind"] in ("new", "published") else "Değişti"
    return ft.Container(
        label(app.t(text), 10, RED, True),
        bgcolor=TINT,
        border_radius=4,
        padding=ft.padding.symmetric(horizontal=6, vertical=3),
    )


def panel(controls):
    column = ft.Column(
        controls, spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH
    )
    return ft.Container(
        column,
        padding=0,
    )


def heading(title, subtitle="", control=None):
    text = [label(title, 31, bold=True)]
    if subtitle:
        text.append(label(subtitle, 13, GRAY))
    return ft.Row(
        [
            ft.Container(width=4, height=38, bgcolor=RED, border_radius=2),
            ft.Column(text, spacing=6, expand=True),
            *([control] if control else []),
        ],
        spacing=14,
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
    )


def tabs(app, choices, selected):
    return ft.Row(
        [
            ft.Container(
                ft.TextButton(
                    app.t(title),
                    on_click=lambda event, route=route: app.go(route),
                    style=ft.ButtonStyle(
                        color=RED if selected == route else GRAY,
                        shape=ft.RoundedRectangleBorder(radius=0),
                        padding=ft.padding.symmetric(horizontal=2, vertical=12),
                    ),
                ),
                border=ft.border.only(
                    bottom=ft.BorderSide(2, RED if selected == route else "transparent")
                ),
            )
            for route, title in choices
        ],
        spacing=28,
    )


def course_header(app):
    course = app.current_course()
    if course is None:
        return heading(app.t("Ödev ve sınavlar"))
    return ft.Column(
        [
            ft.TextButton(
                app.t("Dersler"),
                icon=ft.Icons.ARROW_BACK,
                on_click=lambda event: app.go("courses"),
            ),
            heading(course["title"], course["code"]),
            tabs(app, [("grades", "Notlar"), ("coursework", "Ödev ve sınavlar")], app.route),
        ],
        spacing=14,
    )


def empty(message="Henüz ders eklenmedi."):
    return panel([label(message, color=GRAY)])


def icon_button(icon, tooltip, callback):
    return ft.IconButton(
        icon, tooltip=tooltip, on_click=callback, icon_color=GRAY, icon_size=20
    )
