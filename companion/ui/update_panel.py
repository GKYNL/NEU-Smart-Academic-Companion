"""Ayarlar ekranındaki sürüm kontrolü ve kullanıcı onaylı kurulum."""

import asyncio
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import subprocess
import sys

import flet as ft

from .. import __version__
from ..updates import UpdateError, UpdateService
from .common import GRAY, RED, icon_tile, label


def launch_installer(path):
    path = Path(path).resolve()
    if sys.platform != "win32" or not path.is_file() or path.suffix.lower() != ".exe":
        raise OSError("Installer unavailable")
    environment = os.environ.copy()
    environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen(
        [str(path), "/NORESTART"],
        env=environment,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


class UpdatePanel:
    def __init__(self, app):
        self.app = app
        self.service = UpdateService(app.repo)
        self.result = None
        self.busy = False
        self.phase = ""
        self.downloaded = False

    def _refresh(self):
        if not self.app.closed and self.app.route == "settings":
            self.app.render()

    async def check(self, automatic=False):
        if self.busy:
            return
        now = datetime.now(timezone.utc)
        if automatic and self.result:
            if self.result["state"] == "unconfigured":
                return
            saved = self.app.repo.setting("update_last_check")
            try:
                previous = datetime.fromisoformat(saved)
                if timedelta(0) <= now - previous < timedelta(days=1):
                    return
            except (ValueError, TypeError):
                pass
        self.busy = True
        self.phase = "Kontrol ediliyor…"
        self._refresh()
        try:
            self.result = await asyncio.to_thread(self.service.check)
            self.downloaded = False
            if self.result["state"] != "unconfigured":
                self.app.repo.set_setting("update_last_check", now.isoformat())
            if (
                automatic
                and self.result["state"] == "available"
                and not self.app.closed
                and self.app.repo.setting("update_notified_version") != self.result["version"]
            ):
                self.app.repo.set_setting("update_notified_version", self.result["version"])
                self.app.notify(
                    self.app.t("Yeni sürüm hazır: {version}", version=self.result["version"])
                )
        finally:
            self.busy = False
            self.phase = ""
            self._refresh()

    async def download(self):
        if self.busy or not self.result or self.result["state"] != "available":
            return
        self.busy = True
        self.phase = "İndiriliyor…"
        self._refresh()
        try:
            await asyncio.to_thread(self.service.download, self.result)
            self.downloaded = True
        except (UpdateError, OSError):
            self.app.notify(self.app.t("Güncelleme indirilemedi veya doğrulanamadı."))
        finally:
            self.busy = False
            self.phase = ""
            self._refresh()

    async def install(self):
        if self.busy or not self.downloaded:
            return
        self.busy = True
        self.phase = "Kurulum açılıyor…"
        self._refresh()
        try:
            # İndirme ile yükleme arasında dosya değişmişse tekrar doğrulanır.
            path = await asyncio.to_thread(self.service.download, self.result)
            launch_installer(path)
        except (UpdateError, OSError):
            self.busy = False
            self.phase = ""
            self.app.notify(self.app.t("Kurulum başlatılamadı."))
            self._refresh()
            return
        self.app.closed = True
        self.app.page.window.destroy()

    def build(self):
        app = self.app
        state = self.result["state"] if self.result else "idle"
        messages = {
            "idle": "Güncellemeler otomatik kontrol edilir.",
            "unconfigured": "Güncelleme hizmeti henüz etkin değil.",
            "current": "En son sürüm yüklü.",
            "offline": "Şu an güncellemeler kontrol edilemiyor.",
            "error": "Güncelleme bilgisi doğrulanamadı.",
        }
        if self.busy:
            status = app.t(self.phase)
        elif state == "available":
            status = app.t("Yeni sürüm hazır: {version}", version=self.result["version"])
        else:
            status = app.t(messages[state])
        controls = [
            label(app.t("Uygulama güncellemeleri"), 15),
            label(f"NEU Companion {__version__}", 12, GRAY),
            label(status, 12, GRAY),
        ]
        actions = [
            ft.TextButton(
                app.t("Güncellemeleri kontrol et"),
                disabled=self.busy,
                on_click=lambda event: app.page.run_task(self.check),
            )
        ]
        if state == "available" and sys.platform == "win32":
            if self.downloaded:
                controls.append(
                    label(
                        app.t("Kurulum sırasında uygulama kapanır; kayıtların korunur."),
                        11,
                        GRAY,
                    )
                )
                text, action = "Yükle ve yeniden aç", self.install
            else:
                text, action = "Güncellemeyi indir", self.download
            actions.append(
                ft.FilledButton(
                    app.t(text),
                    disabled=self.busy,
                    on_click=lambda event, action=action: app.page.run_task(action),
                    style=ft.ButtonStyle(bgcolor=RED, color="white"),
                )
            )
        controls.append(ft.Row(actions, wrap=True, spacing=8))
        return ft.Container(
            ft.Row(
                [
                    icon_tile(ft.Icons.SYSTEM_UPDATE_ALT, size=36),
                    ft.Column(controls, spacing=10, expand=True),
                ],
                spacing=14,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            padding=ft.padding.symmetric(vertical=26),
        )
