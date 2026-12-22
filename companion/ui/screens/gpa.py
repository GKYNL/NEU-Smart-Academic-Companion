import flet as ft

from ..common import RED, GRAY, label, section_title, surface


def semester_panel(app, semester):
    gpa = semester["gpa"]
    rows = [section_title(app.t("Dönem ortalaması"), ft.Icons.CALCULATE_OUTLINED)]
    if gpa is None:
        rows.append(label(app.t("Ders puanları bekleniyor."), 14, GRAY))
    else:
        rows.append(ft.Row([
            label(f"{gpa} / 4.00", 24, RED, True),
            label(app.t("{n:g} kredi", n=semester["credits"]), 14, GRAY),
        ], spacing=20))
    for course in semester["courses"]:
        points = course["points"]
        rows.append(ft.Row([
            ft.Container(label(course["code"], 14, bold=True), expand=True),
            label(app.t("{n:g} kredi", n=course["credits"]), 13, GRAY),
            ft.Container(
                label("—" if points is None else f"{points:.2f}", 16, bold=True),
                width=60, alignment=ft.alignment.center_right,
            ),
        ], spacing=18))
    rows.append(label(app.t("Yalnızca puanı açıklanmış kredili dersler dahil."), 12, GRAY))
    return surface(ft.Column(rows, spacing=18))
