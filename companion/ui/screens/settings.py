import flet as ft
from ..common import RED, GRAY, BORDER, label, heading, icon_tile, surface
from ... import __version__
from ...attendance_windows import set_background_reminder


def preference(title, control, icon):
    return ft.Container(
        ft.Row(
            [
                icon_tile(icon, size=36),
                ft.Container(label(title, 15), expand=True),
                control,
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            spacing=14,
        ),
        padding=ft.padding.symmetric(vertical=22),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
    )


def build(app):
    def toggle_notifications(event):
        app.repo.set_setting("notifications_enabled", "1" if event.control.value else "0")
        if not event.control.value:
            app.notifications.check(app.language)

    def toggle_attendance(event):
        app.repo.set_setting(
            "attendance_notifications_enabled", "1" if event.control.value else "0"
        )

    def toggle_morning(event):
        app.repo.set_setting("morning_summary_enabled", "1" if event.control.value else "0")

    def toggle_campus(event):
        app.repo.set_setting(
            "campus_notifications_enabled", "1" if event.control.value else "0"
        )

    def toggle_background(event):
        enabled = bool(event.control.value)
        if set_background_reminder(enabled, app.repo.path):
            app.repo.set_setting("attendance_background_enabled", "1" if enabled else "0")
        else:
            event.control.value = not enabled
            app.notify(app.t("Windows hatırlatması ayarlanamadı."))
            app.page.update()

    source = app.t(app.feed.label) if app.feed else app.t("Demo kaynağı")
    interval = app.feed.interval if app.feed else 60
    language = ft.Dropdown(
        value=app.language,
        width=160,
        dense=True,
        border_color=BORDER,
        border_radius=5,
        on_change=lambda event: app.change_language(event.control.value),
        options=[
            ft.dropdown.Option("tr", "Türkçe"),
            ft.dropdown.Option("en", "English"),
        ],
    )
    notifications = ft.Switch(
        tooltip=app.t("Bildirimler"),
        active_color=RED,
        value=app.repo.setting("notifications_enabled", "1") == "1",
        on_change=toggle_notifications,
    )
    attendance = ft.Switch(
        tooltip=app.t("Gün sonu devam sorusu"),
        active_color=RED,
        value=app.repo.setting("attendance_notifications_enabled", "1") == "1",
        on_change=toggle_attendance,
    )
    morning = ft.Switch(
        tooltip=app.t("Sabah özeti · 08.00"),
        active_color=RED,
        value=app.repo.setting("morning_summary_enabled", "1") == "1",
        on_change=toggle_morning,
    )
    background = ft.Switch(
        tooltip=app.t("Uygulama kapalıyken de hatırlat"),
        active_color=RED,
        value=app.repo.setting("attendance_background_enabled", "1") == "1",
        on_change=toggle_background,
    )
    return [
        heading(app.t("Ayarlar")),
        surface(
            ft.Column(
                [
                    preference(app.t("Dil"), language, ft.Icons.LANGUAGE),
                    preference(
                        app.t("Bildirimler"), notifications, ft.Icons.NOTIFICATIONS_OUTLINED
                    ),
                    preference(
                        app.t("Sabah özeti · 08.00"), morning, ft.Icons.WB_SUNNY_OUTLINED
                    ),
                    preference(
                        app.t("Gün sonu devam sorusu"),
                        attendance,
                        ft.Icons.HOW_TO_REG_OUTLINED,
                    ),
                    preference(
                        app.t("Kampüs duyuruları ve son tarihler"),
                        ft.Switch(
                            tooltip=app.t("Kampüs duyuruları ve son tarihler"),
                            value=app.repo.setting("campus_notifications_enabled", "1") == "1",
                            active_color=RED,
                            on_change=toggle_campus,
                        ),
                        ft.Icons.PUBLIC_OUTLINED,
                    ),
                    preference(
                        app.t("Uygulama kapalıyken de hatırlat"), background, ft.Icons.SCHEDULE
                    ),
                    ft.Container(
                        label(
                            app.t("18.00 sonrası · Günün son dersi bittikten sonra"), 11, GRAY
                        ),
                        padding=ft.padding.only(top=12, left=50),
                    ),
                    ft.Container(
                        ft.Row(
                            [
                                icon_tile(ft.Icons.SYNC, size=36),
                                ft.Column(
                                    [
                                        label(app.t("Veri bağlantısı"), 15),
                                        ft.Row(
                                            [
                                                label(source, 14, GRAY),
                                                label(app.feed_status(), 12, GRAY),
                                            ],
                                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                            wrap=True,
                                        ),
                                        label(
                                            app.t(
                                                "Otomatik yenileme: {seconds} sn",
                                                seconds=interval,
                                            ),
                                            12,
                                            GRAY,
                                        ),
                                    ],
                                    spacing=10,
                                    expand=True,
                                ),
                            ],
                            spacing=14,
                            vertical_alignment=ft.CrossAxisAlignment.START,
                        ),
                        padding=ft.padding.symmetric(vertical=26),
                    ),
                    app.updater.build(),
                    ft.Row(
                        [
                            ft.TextButton(
                                app.t("Hakkında"),
                                on_click=lambda event: app.dialogs.message(
                                    f"NEU Companion · {__version__}",
                                    app.t(
                                        "Öğrenciye özel açıklamaları tek yerde gösterir. Bu prototipteki veriler kurgusaldır; gerçek bağlantı üniversitenin yetkili erişimi sağlandığında kurulacak."
                                    ),
                                ),
                                style=ft.ButtonStyle(color=GRAY, padding=0),
                            ),
                            label(__version__, 12, GRAY),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                ],
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
        ),
    ]
