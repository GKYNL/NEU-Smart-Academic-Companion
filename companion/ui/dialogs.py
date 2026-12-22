from datetime import datetime
import flet as ft
from ..sources import safe_web_url
from .common import RED, GRAY, BORDER, label
from .presentation import short_date


class Dialogs:
    def __init__(self, app):
        self.app = app
        self.page = app.page

    def record(self, entity, record):
        details = self.app.repo.details(entity, record["id"])
        change = self.app.repo.change(entity, record["id"])
        course = next(
            (row for row in self.app.repo.courses() if row["id"] == record.get("course_id")),
            {},
        )
        controls = [label(record.get("code") or course.get("code", ""), 12, GRAY)]

        def line(icon, text):
            return ft.Row(
                [ft.Icon(icon, size=18, color=GRAY), ft.Text(text, size=14, expand=True)],
                spacing=12,
            )

        if entity == "tasks":
            text = short_date(record["due_date"], self.app.language, year=True)
            if details.get("time"):
                text += " · " + details["time"]
            controls.append(line(ft.Icons.EVENT_OUTLINED, text))
        elif entity == "assessments":
            score = record.get("score")
            controls.append(
                label(
                    (
                        f"{score:g}"
                        if score is not None
                        else self.app.t("Henüz not açıklanmadı.")
                    ),
                    34 if score is not None else 14,
                    RED,
                )
            )
            if record.get("weight") is not None:
                controls.append(
                    label(
                        self.app.t("Ağırlık: %{weight:g}", weight=record["weight"]), 12, GRAY
                    )
                )
        if details.get("room"):
            controls.append(line(ft.Icons.LOCATION_ON_OUTLINED, details["room"]))
        if change and change["kind"] == "changed":
            old, new = change["old"], change["new"]
            if entity == "tasks" and old.get("due_date") and new.get("due_date"):
                old_time = old.get("details", {}).get("time", "")
                new_time = new.get("details", {}).get("time", "")
                if old["due_date"] != new["due_date"] or old_time != new_time:
                    before = short_date(old["due_date"], self.app.language, year=True)
                    after = short_date(new["due_date"], self.app.language, year=True)
                    controls.append(
                        line(
                            ft.Icons.UPDATE,
                            f"{before} {old_time} → {after} {new_time}".strip(),
                        )
                    )
            elif (
                entity == "assessments"
                and old.get("score") is not None
                and old.get("score") != new.get("score")
            ):
                controls.append(line(ft.Icons.UPDATE, f"{old['score']:g} → {new['score']:g}"))
        description = details.get("description") or record.get("body")
        if description:
            controls.extend(
                [ft.Divider(color=BORDER), ft.Text(description, size=14, selectable=True)]
            )

        source_text = details.get("source_name", "")
        published = details.get("published_at") or record.get("published_at")
        if published:
            try:
                stamp = datetime.fromisoformat(published.replace("Z", "+00:00")).astimezone()
                date_text = short_date(
                    stamp.date().isoformat(), self.app.language
                ) + stamp.strftime(" · %H:%M")
                source_text = " · ".join(part for part in (source_text, date_text) if part)
            except ValueError:
                pass
        if source_text:
            controls.append(label(source_text, 12, GRAY))
        source_url = safe_web_url(details.get("source_url"))
        if source_url:
            controls.append(
                ft.TextButton(
                    self.app.t("Kaynağı aç"),
                    icon=ft.Icons.OPEN_IN_NEW,
                    on_click=lambda event: self.page.launch_url(source_url),
                )
            )
        for attachment in details.get("attachments", []):
            url = safe_web_url(attachment.get("url"))
            if url:
                controls.append(
                    ft.TextButton(
                        attachment.get("name") or self.app.t("Dosyayı aç"),
                        icon=ft.Icons.ATTACH_FILE,
                        on_click=lambda event, url=url: self.page.launch_url(url),
                    )
                )
        if change:
            self.app.repo.mark_seen(entity, record["id"])
            self.app.render()
        self._show(
            record["title"],
            ft.Column(
                controls,
                tight=True,
                spacing=16,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            width=480,
            title_size=21,
        )

    def message(self, title, description):
        self._show(title, ft.Text(description, size=14, selectable=True), width=440)

    def _show(self, title, content, width, title_size=20):
        dialog = ft.AlertDialog(
            title=label(title, title_size, bold=True),
            content=ft.Container(content, width=width),
            bgcolor="white",
            surface_tint_color="white",
            shape=ft.RoundedRectangleBorder(radius=10),
        )
        dialog.actions = [
            ft.TextButton(self.app.t("Tamam"), on_click=lambda event: self.page.close(dialog))
        ]
        self.page.open(dialog)
