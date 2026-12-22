import flet as ft

from .common import RED, GRAY, BORDER, TINT, label
from .presentation import short_date


def score_chart(app, points, compact=False):
    """Each bar is one published assessment, on its original 0–100 scale."""
    if not points:
        return ft.Container(
            ft.Column(
                [
                    ft.Icon(ft.Icons.BAR_CHART_ROUNDED, size=42, color=BORDER),
                    label(app.t("Notlar açıklandığında grafik burada görünecek."), 13, GRAY),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=12,
            ),
            height=190 if compact else 240,
            alignment=ft.alignment.center,
        )

    shown = points[-6:] if compact else points[-10:]
    groups = []
    labels = []
    for index, point in enumerate(shown):
        score = point["score"]
        caption = f"{point['code']} · {point['title']}\n{score:g} / 100"
        if point.get("date"):
            caption += f" · {short_date(point['date'], app.language)}"
        groups.append(
            ft.BarChartGroup(
                x=index,
                bar_rods=[
                    ft.BarChartRod(
                        from_y=0,
                        to_y=score,
                        width=24 if compact else 30,
                        color=RED,
                        border_radius=ft.border_radius.only(top_left=5, top_right=5),
                        bg_from_y=0,
                        bg_to_y=100,
                        bg_color=TINT,
                        tooltip=caption,
                        tooltip_style=ft.TextStyle(color="white", size=12),
                    )
                ],
            )
        )
        labels.append(
            ft.ChartAxisLabel(
                value=index,
                label=ft.Column(
                    [label(point["code"], 10, GRAY), label(f"{score:g}", 12, RED, True)],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=3,
                ),
            )
        )
    return ft.BarChart(
        bar_groups=groups,
        min_y=0,
        max_y=100,
        baseline_y=0,
        height=205 if compact else 270,
        interactive=True,
        animate=ft.Animation(0),
        tooltip_bgcolor="#242A30",
        horizontal_grid_lines=ft.ChartGridLines(color=BORDER, width=1, interval=25),
        vertical_grid_lines=ft.ChartGridLines(color="transparent"),
        left_axis=ft.ChartAxis(
            labels=[
                ft.ChartAxisLabel(value=value, label=label(value, 10, GRAY))
                for value in (0, 25, 50, 75, 100)
            ],
            labels_size=30,
        ),
        bottom_axis=ft.ChartAxis(labels=labels, labels_size=42),
        top_axis=ft.ChartAxis(show_labels=False),
        right_axis=ft.ChartAxis(show_labels=False),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
    )
