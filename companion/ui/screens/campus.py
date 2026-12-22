"""Resmî tarihler, haberler, fırsatlar ve kısa işlem rehberi."""

from datetime import date, datetime
import flet as ft

from ...campus_sources import CALENDAR_URL, official_url
from ..common import RED, GRAY, TINT, BORDER, label, heading, surface, section_title, icon_tile
from ..presentation import short_date

AUDIENCE_NAMES = {
    "general": "Genel",
    "international": "Uluslararası öğrenciler",
    "postgraduate": "Lisansüstü",
    "prep": "Hazırlık",
    "medicine": "Tıp",
    "all": "Tüm gruplar",
}
CATEGORY_NAMES = {
    "all": "Tümü",
    "academic": "Akademik",
    "services": "Kampüs hizmetleri",
    "events": "Etkinlikler",
    "news": "Haberler",
    "opportunities": "Fırsatlar",
}


def open_source(app, url):
    address = official_url(url)
    if address:
        app.page.launch_url(address)


def source_status(app, source):
    states = [
        app.campus.state(name)
        for name in (("dates",) if source == "dates" else ("announcements", "news"))
    ]
    state = min(states, key=lambda row: row["checked_at"]).copy()
    for status in ("snapshot", "offline", "blocked"):
        if any(row["status"] == status for row in states):
            state["status"] = status
    checked = datetime.fromisoformat(state["checked_at"])
    names = {
        "snapshot": "Kayıtlı içerik",
        "current": "Güncel",
        "offline": "Çevrimdışı",
        "blocked": "Otomatik erişim engelli",
    }
    text = f"{app.t(names[state['status']])} · {app.t('Son kontrol')}: {checked:%Y-%m-%d}"
    if any(not app.campus.fresh(row["source"]) for row in states):
        text += " · " + app.t("Güncelliği kaynaktan doğrula")
    return label(text, 11, GRAY)


def news_row(app, row, compact=False):
    published = datetime.fromisoformat(row["published_at"]).date()
    controls = [
        label(app.t(CATEGORY_NAMES[row["category"]]), 10, RED, True),
        ft.Text(
            row["title"],
            size=13 if compact else 15,
            weight=ft.FontWeight.W_500,
            max_lines=2,
            overflow=ft.TextOverflow.ELLIPSIS,
        ),
        label(f"{short_date(published, app.language)} · neu.edu.tr", 11, GRAY),
    ]
    if row["audience"] != "general":
        controls.append(label(app.t(AUDIENCE_NAMES[row["audience"]]), 11, GRAY))
    if not compact and row["category"] == "opportunities":
        controls.append(label(row["summary"], 12, GRAY))
        deadline = row.get("deadline")
        status = app.t("Son tarih belirtilmemiş")
        if deadline:
            status = (
                app.t("Başvuru süresi doldu")
                if deadline < str(date.today())
                else app.t(
                    "Son başvuru: {day}",
                    day=short_date(date.fromisoformat(deadline), app.language),
                )
            )
        controls.append(label(status, 11, RED))
    return ft.Container(
        ft.Row(
            [
                ft.Container(ft.Column(controls, spacing=7), expand=True),
                ft.Icon(ft.Icons.OPEN_IN_NEW, size=16, color=GRAY),
            ],
            spacing=12,
        ),
        padding=ft.padding.symmetric(vertical=16),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
        on_click=lambda event: open_source(app, row["url"]),
    )


def dashboard_card(app):
    rows = [row for row in app.campus.news(audience="general") if row["category"] != "news"][
        :3
    ]
    if not rows:
        return None
    return surface(
        ft.Column(
            [
                section_title(
                    app.t("Kampüsten"),
                    ft.Icons.NEWSPAPER_OUTLINED,
                    ft.TextButton(app.t("Tümü"), on_click=lambda event: app.go("campus")),
                ),
                source_status(app, "announcements"),
                *[news_row(app, row, compact=True) for row in rows],
            ],
            spacing=3,
        )
    )


def date_row(app, row):
    start, end = date.fromisoformat(row["start"]), date.fromisoformat(row["end"])
    when = f"{short_date(start, app.language)} {start.year}"
    if end != start:
        when += " – " + short_date(end, app.language)
        if end.year != start.year:
            when += f" {end.year}"
    return ft.Container(
        ft.Row(
            [
                icon_tile(ft.Icons.EVENT_OUTLINED, size=34),
                ft.Container(
                    ft.Column(
                        [
                        label(app.t(row["title"]), 13, bold=True),
                            label(
                                f"{when} · {app.t(AUDIENCE_NAMES[row['audience']])}", 11, GRAY
                            ),
                        ],
                        spacing=6,
                    ),
                    expand=True,
                ),
                ft.Icon(ft.Icons.OPEN_IN_NEW, size=16, color=GRAY),
            ],
            spacing=12,
        ),
        padding=ft.padding.symmetric(vertical=15),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
        on_click=lambda event: open_source(app, row["url"]),
    )


def directory_card(app, row):
    suffix = "_en" if app.language == "en" else ""
    return surface(
        ft.Column(
            [
                icon_tile(ft.Icons.SUPPORT_AGENT_OUTLINED),
                label(row["title" + suffix], 16, bold=True),
                label(row["unit" + suffix], 12, RED),
                label(row["description" + suffix], 12, GRAY),
                ft.TextButton(
                    app.t("Resmî sayfa"),
                    icon=ft.Icons.OPEN_IN_NEW,
                    on_click=lambda event: open_source(app, row["url"]),
                ),
            ],
            spacing=12,
        )
    )


def build(app):
    def change_tab(key):
        app.campus_tab = key
        app.render()

    def filter_category(event):
        app.campus_category = event.control.value
        app.render()

    def filter_audience(event):
        app.campus_audience = event.control.value
        app.render()

    controls = [
        heading(
            app.t("Kampüs"),
            app.t("Resmî NEU kaynakları"),
            ft.TextButton(
                app.t("Yenileniyor…") if app.campus_busy else app.t("Yenile"),
                icon=ft.Icons.REFRESH,
                disabled=app.campus_busy,
                on_click=lambda event: app.page.run_task(app.refresh_campus),
            ),
        ),
        ft.Row(
            [
                ft.TextButton(
                    app.t(title),
                    on_click=lambda event, key=key: change_tab(key),
                    style=ft.ButtonStyle(
                        color=RED if app.campus_tab == key else GRAY,
                        bgcolor=TINT if app.campus_tab == key else None,
                    ),
                )
                for key, title in (
                    ("news", "Haberler"),
                    ("dates", "Tarihler"),
                    ("opportunities", "Fırsatlar"),
                    ("directory", "İşlem rehberi"),
                )
            ],
            wrap=True,
            spacing=8,
        ),
    ]
    if app.campus_tab == "directory":
        controls.append(
            ft.ResponsiveRow(
                [
                    ft.Container(directory_card(app, row), col={"xs": 12, "md": 6, "xl": 4})
                    for row in app.campus.directory
                ],
                spacing=18,
                run_spacing=18,
            )
        )
        return controls
    if app.campus_tab == "dates":
        selector = ft.Dropdown(
            label=app.t("Kapsam"),
            value=app.campus_audience,
            width=250,
            dense=True,
            options=[
                ft.dropdown.Option(key, app.t(title)) for key, title in AUDIENCE_NAMES.items()
            ],
            on_change=filter_audience,
        )
        controls += [
            ft.Row(
                [
                    selector,
                    ft.TextButton(
                        app.t("Akademik takvim"),
                        icon=ft.Icons.OPEN_IN_NEW,
                        on_click=lambda event: open_source(app, CALENDAR_URL),
                    ),
                ],
                wrap=True,
            ),
            source_status(app, "dates"),
            label(
                app.t("Genel takvim · Derslerinin kesin sınav saatleri ders takvimindedir."),
                11,
                GRAY,
            ),
        ]
        rows = app.campus.dates(first=date.today(), audience=app.campus_audience)
        controls.append(
            surface(
                ft.Column(
                    [date_row(app, row) for row in rows]
                    or [label(app.t("Açıklanmış tarih yok."), 13, GRAY)],
                    spacing=0,
                )
            )
        )
        return controls
    category = "opportunities" if app.campus_tab == "opportunities" else app.campus_category
    if app.campus_tab == "news":
        controls.append(
            ft.Dropdown(
                label=app.t("Kategori"),
                value=app.campus_category,
                width=250,
                dense=True,
                options=[
                    ft.dropdown.Option(key, app.t(title))
                    for key, title in CATEGORY_NAMES.items()
                ],
                on_change=filter_category,
            )
        )
    controls += [
        source_status(app, "announcements"),
        label(app.t("Başlıklar kaynak dilindedir · Tarihler yayımlanma tarihidir."), 11, GRAY),
    ]
    rows = app.campus.news(category=category)
    controls.append(
        surface(
            ft.Column(
                [news_row(app, row) for row in rows]
                or [label(app.t("Bu kategoride kayıt yok."), 13, GRAY)],
                spacing=0,
            )
        )
    )
    if app.campus_tab == "opportunities":
        controls.append(
            ft.ResponsiveRow(
                [
                    ft.Container(directory_card(app, row), col={"xs": 12, "md": 6})
                    for row in app.campus.directory
                    if row["id"] in ("career", "scholarships")
                ],
                spacing=18,
                run_spacing=18,
            )
        )
    return controls
