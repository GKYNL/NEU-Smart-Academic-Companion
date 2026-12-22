import flet as ft
from ...academic import course_analysis
from ...domain import number
from ...i18n import ValidationError
from ..common import (
    RED,
    GRAY,
    BORDER,
    SIDEBAR,
    TINT,
    label,
    heading,
    empty,
    course_header,
    change_badge,
    icon_tile,
    surface,
    section_title,
)


def number_cell(value, width, color=GRAY, bold=False):
    return ft.Container(
        label(value, 14, color, bold),
        width=width,
        alignment=ft.alignment.center_right,
    )


def assessment_row(app, assessment):
    badge = change_badge(app, "assessments", assessment["id"])
    score = "—" if assessment["score"] is None else f"{assessment['score']:g}"
    weight = "—"
    if assessment["weight"] is not None:
        value = f"{assessment['weight']:g}"
        weight = f"%{value}" if app.language == "tr" else f"{value}%"
    title = label(assessment["title"], 16, bold=True)
    title.max_lines = 2
    title.overflow = ft.TextOverflow.ELLIPSIS
    return ft.Container(
        ft.Row(
            [
                icon_tile(ft.Icons.ASSIGNMENT_OUTLINED, size=36),
                ft.Column([title, *([badge] if badge else [])], spacing=5, expand=True),
                number_cell(weight, 80),
                ft.Container(
                    label(score, 20, RED if assessment["score"] is not None else GRAY, True),
                    width=64,
                    height=44,
                    alignment=ft.alignment.center,
                    bgcolor=TINT if assessment["score"] is not None else SIDEBAR,
                    border_radius=8,
                ),
            ],
            spacing=20,
        ),
        on_click=lambda event: app.dialogs.record("assessments", assessment),
        padding=ft.padding.symmetric(vertical=20, horizontal=4),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
        bgcolor="white",
        ink=True,
    )


def final_calculator(app):
    course = app.current_course()
    analysis = course_analysis(app.repo, course, app.language)
    result = analysis["result"]
    target = ft.TextField(
        label=app.t("Kişisel hedef"),
        value=f"{analysis['target']:g}",
        width=160,
        suffix_text="/ 100",
        keyboard_type=ft.KeyboardType.NUMBER,
        text_size=14,
        border_color=BORDER,
        focused_border_color=RED,
    )
    floor = ft.TextField(
        label=app.t("Kişisel final alt sınırı"),
        value=f"{analysis['final_floor']:g}",
        width=190,
        suffix_text="/ 100",
        keyboard_type=ft.KeyboardType.NUMBER,
        text_size=14,
        border_color=BORDER,
        focused_border_color=RED,
    )

    def calculate(event):
        valid = True
        values = []
        for control, title in [(target, "Hedef"), (floor, "Final alt sınırı")]:
            try:
                values.append(number(control.value, title))
                control.error_text = None
            except ValidationError:
                control.error_text = app.t("0–100 arasında bir sayı girin.")
                valid = False
        if not valid:
            app.page.update()
            return
        app.repo.set_setting(f"grade_target_{course['id']}", values[0])
        app.repo.set_setting(f"grade_final_floor_{course['id']}", values[1])
        app.render()

    unavailable = {
        "invalid_weights": "Açıklanan ağırlıkların toplamı %100 değil.",
        "invalid_final": "Kaynakta tek bir final değerlendirmesi tanımlı değil.",
        "incomplete": "Notlar ve ağırlıklar tamamlanınca hesaplanabilir.",
    }
    if result.status in unavailable:
        value = "—"
        message = app.t(unavailable[result.status])
    elif result.status == "impossible":
        value = ">100"
        message = app.t("Bu hedef, mevcut notlarla finalden 100 alınsa da sağlanamıyor.")
    elif result.status in ("passed", "below_target"):
        value = f"{result.contribution:g}"
        if result.status == "passed":
            message = app.t("Ağırlıklı sonuç · Hedef sağlandı")
        elif result.contribution >= analysis["target"]:
            message = app.t("Kişisel final alt sınırı sağlanmadı.")
        else:
            message = app.t("Ağırlıklı sonuç · Hedefin altında")
    else:
        value = f"{result.required_final:.2f}"
        message = app.t("Hedef için finalden gereken en düşük puan")
    result_panel = ft.Container(
        ft.Column(
            [
                label(app.t("Final hesabı"), 12, GRAY),
                ft.Row([label(value, 36, RED, True), label("/ 100", 13, GRAY)], spacing=8),
                label(message, 13, GRAY),
            ],
            spacing=8,
        ),
        bgcolor=TINT,
        padding=20,
        border_radius=10,
    )
    return surface(
        ft.Column(
            [
                section_title(app.t("Hedefim"), ft.Icons.CALCULATE_OUTLINED),
                label(app.t("Kişisel hesap · Resmî geçme koşulu değildir."), 11, GRAY),
                ft.Row(
                    [
                        target,
                        floor,
                        ft.FilledButton(
                            app.t("Hesapla"),
                            on_click=calculate,
                            style=ft.ButtonStyle(bgcolor=RED, color="white"),
                        ),
                    ],
                    wrap=True,
                    spacing=14,
                    run_spacing=14,
                ),
                result_panel,
            ],
            spacing=20,
        )
    )


def build(app):
    if not app.courses:
        return [heading(app.t("Notlar")), empty(app.t("Henüz açıklanan kayıt yok."))]
    assessments = app.repo.assessments(app.course_id)
    if not assessments:
        return [
            course_header(app),
            empty(app.t("Henüz not açıklanmadı.")),
            final_calculator(app),
        ]
    columns = ft.Container(
        ft.Row(
            [
                ft.Container(
                    label(app.t("Değerlendirme"), 12, GRAY),
                    expand=True,
                    padding=ft.padding.only(left=56),
                ),
                number_cell(app.t("Ağırlık"), 80),
                ft.Container(
                    label(app.t("Not"), 12, GRAY),
                    width=64,
                    alignment=ft.alignment.center,
                ),
            ],
            spacing=20,
        ),
        padding=ft.padding.symmetric(horizontal=4, vertical=13),
        bgcolor=SIDEBAR,
        border_radius=7,
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
    )
    return [
        course_header(app),
        surface(
            ft.Column([columns, *[assessment_row(app, row) for row in assessments]], spacing=0)
        ),
        final_calculator(app),
    ]
