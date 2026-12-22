import flet as ft

from ...transport import (
    BUS_URL,
    campus_now,
    load_timetable,
    next_departures,
    return_after_classes,
    selected_route,
    timetable_stale,
)
from ..common import RED, GRAY, TINT, BORDER, label, heading, surface, section_title
from ..presentation import short_date


def route_title(route, language):
    return route["name"].replace("Kampüs", "Campus") if language == "en" else route["name"]


def saved_bus_card(app):
    data = load_timetable()
    route = selected_route(app.repo, data)
    title = section_title(app.t("Otobüsüm"), ft.Icons.DIRECTIONS_BUS_OUTLINED)
    if not route:
        return surface(
            ft.Column(
                [
                    title,
                    ft.TextButton(app.t("Hat seç"), on_click=lambda event: app.go("buses")),
                ],
                spacing=10,
            ),
            padding=18,
        )
    departures = next_departures(route)
    controls = [title, label(route_title(route, app.language), 13)]
    if departures and not timetable_stale(data):
        following = departures[0]
        controls += [
            label(following.strftime("%H:%M"), 30, RED, True),
            label(
                f"{short_date(following.date(), app.language)} · {app.t('Tarifeli kalkış')}",
                11,
                GRAY,
            ),
        ]
    controls += [
        label(app.t("Tarife kontrolü: {day}", day=data["verified_at"]), 10, GRAY),
        ft.TextButton(app.t("Saatleri aç"), on_click=lambda event: app.go("buses")),
    ]
    if timetable_stale(data):
        controls.append(label(app.t("Tarifenin güncelliğini resmî siteden doğrula."), 11, RED))
    return surface(ft.Column(controls, spacing=8), padding=18)


def return_card(app, route, data):
    if timetable_stale(data):
        return None
    result = return_after_classes(app.repo, route)
    if result["state"] == "inbound":
        return None
    messages = {
        "pending": "Dönüş planı için ders programının tamamı bekleniyor.",
        "no_classes": "Bu iş günü için açıklanan ders yok.",
        "no_bus": "Ders sonrasında kalan tarifeli sefer yok.",
    }
    controls = [section_title(app.t("Dersten sonra dönüş"), ft.Icons.SCHOOL_OUTLINED)]
    if result["state"] == "ready":
        controls += [
            label(
                f"{short_date(result['day'], app.language)} · {app.t('Son ders')} {result['class_end']:%H:%M}",
                13,
            ),
            ft.Row(
                [
                    label(value.strftime("%H:%M"), 22, RED, True)
                    for value in result["departures"]
                ],
                spacing=22,
            ),
            label(
                app.t("Ders bitişi + 10 dk · Kalkış durağına yürüyüşünü hesaba kat."), 11, GRAY
            ),
        ]
    else:
        controls.append(label(app.t(messages[result["state"]]), 12, GRAY))
    return surface(ft.Column(controls, spacing=14))


def build(app):
    data = load_timetable()
    route = selected_route(app.repo, data)

    def select(event):
        app.repo.set_setting("bus_route", event.control.value)
        app.render()

    header = heading(
        app.t("Otobüsler"),
        app.t("Hafta içi · KKTC saati"),
        ft.TextButton(
            app.t("Resmî tarife"),
            icon=ft.Icons.OPEN_IN_NEW,
            on_click=lambda event: app.page.launch_url(BUS_URL),
        ),
    )
    if not data["routes"]:
        return [header, surface(label(app.t("Tarife yüklenemedi."), 13, GRAY))]
    selector = ft.Dropdown(
        label=app.t("Güzergâh"),
        value=route["id"] if route else None,
        options=[
            ft.dropdown.Option(row["id"], f"{row['id']} · {route_title(row, app.language)}")
            for row in data["routes"]
        ],
        on_change=select,
        border_color=BORDER,
        focused_border_color=RED,
        dense=True,
    )
    controls = [
        header,
        surface(
            ft.ResponsiveRow(
                [
                    ft.Container(selector, col={"xs": 12, "md": 6}),
                    ft.Container(
                        ft.Column(
                            [
                                label(
                                    app.t("Tarife kontrolü: {day}", day=data["verified_at"]),
                                    11,
                                    GRAY,
                                ),
                                label(
                                    app.t(
                                        "Kayıtlı tarife · Resmî tatillerde seferler değişebilir."
                                    ),
                                    11,
                                    GRAY,
                                ),
                            ],
                            spacing=8,
                        ),
                        col={"xs": 12, "md": 6},
                    ),
                ],
                run_spacing=16,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        ),
    ]
    if not route:
        return controls
    if timetable_stale(data):
        controls.append(label(app.t("Tarifenin güncelliğini resmî siteden doğrula."), 13, RED))
    now = campus_now()
    departures = next_departures(route, now)
    summary_cards = []
    if departures and not timetable_stale(data):
        following = departures[0]
        summary_cards.append(
            surface(
                ft.Row(
                    [
                        ft.Icon(ft.Icons.DIRECTIONS_BUS_OUTLINED, color=RED, size=38),
                        ft.Column(
                            [
                                label(app.t("Tarifeye göre sıradaki kalkış"), 12, GRAY),
                                label(following.strftime("%H:%M"), 38, RED, True),
                                label(short_date(following.date(), app.language), 12, GRAY),
                            ],
                            spacing=6,
                        ),
                    ],
                    spacing=22,
                )
            )
        )
    after_class = return_card(app, route, data)
    if after_class:
        summary_cards.append(after_class)
    if summary_cards:
        controls.append(
            ft.ResponsiveRow(
                [
                    ft.Container(
                        card, col={"xs": 12, "md": 6} if len(summary_cards) == 2 else 12
                    )
                    for card in summary_cards
                ],
                spacing=20,
                run_spacing=20,
            )
        )
    controls.append(
        surface(
            ft.Column(
                [
                    section_title(app.t("Hafta içi kalkışlar"), ft.Icons.SCHEDULE),
                    ft.Row(
                        [
                            ft.Container(
                                label(clock, 16, RED, True),
                                padding=14,
                                bgcolor=TINT,
                                border_radius=8,
                            )
                            for clock in route["weekdays"]
                        ],
                        wrap=True,
                        spacing=10,
                        run_spacing=10,
                    ),
                    label(
                        app.t(
                            "Saatler hattın kalkış noktasına aittir; ara durak varış saati değildir."
                        ),
                        11,
                        GRAY,
                    ),
                ],
                spacing=18,
            )
        )
    )
    controls.append(
        surface(
            ft.Column(
                [
                    section_title(app.t("Duraklar"), ft.Icons.LOCATION_ON_OUTLINED),
                    *[
                        ft.Row(
                            [
                                ft.Icon(ft.Icons.LOCATION_ON_OUTLINED, size=16, color=GRAY),
                                ft.Text(stop, size=13, expand=True),
                            ],
                            spacing=10,
                        )
                        for stop in dict.fromkeys(route["stops"])
                    ],
                ],
                spacing=14,
            )
        )
    )
    return controls
