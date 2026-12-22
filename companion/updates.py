"""Yayın adresini kontrol eder ve kurulum dosyasını doğrulayarak indirir."""

import hashlib
from http.client import HTTPException
import ipaddress
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import __version__

MANIFEST_LIMIT = 64 * 1024
INSTALLER_LIMIT = 200 * 1024 * 1024
VERSION = re.compile(r"(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\Z")


class UpdateError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def version_parts(value):
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        raise UpdateError("invalid_manifest")
    return tuple(int(part) for part in value.split("."))


def checked_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        raise UpdateError("invalid_manifest")
    decoded = unquote(value)
    if any(ord(char) < 33 or ord(char) == 127 for char in decoded) or "\\" in decoded:
        raise UpdateError("invalid_manifest")
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        port = parsed.port if parsed.port is not None else 443
    except ValueError as error:
        raise UpdateError("invalid_manifest") from error
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or not 1 <= port <= 65535
        or "." not in host
        or host.endswith((".", ".localhost", ".local", ".internal"))
    ):
        raise UpdateError("invalid_manifest")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if not re.fullmatch(r"[a-z0-9.-]+", host) or re.fullmatch(r"[0-9.]+", host):
            raise UpdateError("invalid_manifest")
    else:
        if not address.is_global:
            raise UpdateError("invalid_manifest")
    return parsed


def url_origin(value):
    parsed = checked_url(value)
    return parsed.hostname, parsed.port or 443


class SafeRedirects(HTTPRedirectHandler):
    def __init__(self, allowed):
        self.allowed = allowed

    def redirect_request(self, request, response, code, message, headers, new_url):
        if not self.allowed(new_url):
            raise UpdateError("invalid_manifest")
        return super().redirect_request(request, response, code, message, headers, new_url)


class UpdateService:
    def __init__(self, repo, channel=None, current_version=None, opener=None):
        self.folder = Path(repo.path).parent / "updates"
        self.current_version = current_version or __version__
        self.opener = opener
        if channel is None:
            root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
            try:
                channel = json.loads(
                    (root / "assets" / "update-channel.json").read_text("utf-8")
                )
            except (OSError, ValueError):
                channel = None
        self.channel = channel

    def _channel(self):
        if not isinstance(self.channel, dict):
            raise UpdateError("invalid_channel")
        manifest = self.channel.get("manifest_url", "")
        hosts = self.channel.get("download_hosts", [])
        if not isinstance(manifest, str) or not isinstance(hosts, list):
            raise UpdateError("invalid_channel")
        try:
            for host in hosts:
                if not isinstance(host, str) or checked_url("https://" + host).netloc != host:
                    raise UpdateError("invalid_channel")
            if manifest:
                checked_url(manifest)
        except UpdateError as error:
            raise UpdateError("invalid_channel") from error
        return manifest, hosts

    def _allowed(self, url, downloading=False):
        manifest, hosts = self._channel()
        parsed = checked_url(url)
        if not manifest:
            return False
        if url_origin(url) == url_origin(manifest):
            return True
        return downloading and parsed.hostname in hosts and (parsed.port or 443) == 443

    def _open(self, url, downloading=False):
        if not self._allowed(url, downloading):
            raise UpdateError("invalid_manifest")
        request = Request(
            url,
            headers={
                "User-Agent": "NEUCompanion/" + self.current_version,
                "Accept": "application/octet-stream" if downloading else "application/json",
                "Accept-Encoding": "identity",
            },
        )
        open_url = (
            self.opener
            or build_opener(
                SafeRedirects(lambda value: self._allowed(value, downloading))
            ).open
        )
        response = open_url(request, timeout=20)
        try:
            if not self._allowed(response.geturl(), downloading):
                raise UpdateError("invalid_manifest")
        except UpdateError:
            response.close()
            raise
        return response

    def _release(self, data):
        if not isinstance(data, dict):
            raise UpdateError("invalid_manifest")
        version_parts(data.get("version"))
        url = data.get("url")
        checksum = data.get("sha256")
        size = data.get("size")
        if (
            not self._allowed(url, downloading=True)
            or not isinstance(checksum, str)
            or not re.fullmatch(r"[a-fA-F0-9]{64}", checksum)
            or type(size) is not int
            or not 2 <= size <= INSTALLER_LIMIT
        ):
            raise UpdateError("invalid_manifest")
        notes = data.get("notes", "")
        if not isinstance(notes, str):
            raise UpdateError("invalid_manifest")
        notes = "".join(char for char in notes if char in "\n\t" or ord(char) >= 32)
        return {
            "version": data["version"],
            "url": url,
            "sha256": checksum.lower(),
            "size": size,
            "notes": notes[:2000],
        }

    def check(self):
        try:
            manifest, _ = self._channel()
            if not manifest:
                return {"state": "unconfigured"}
            with self._open(manifest) as response:
                payload = response.read(MANIFEST_LIMIT + 1)
            if len(payload) > MANIFEST_LIMIT:
                raise UpdateError("invalid_manifest")
            release = self._release(json.loads(payload.decode("utf-8")))
            available = version_parts(release["version"]) > version_parts(self.current_version)
            return {"state": "available" if available else "current", **release}
        except UpdateError as error:
            return {"state": "error", "error": error.code}
        except (ValueError, UnicodeError):
            return {"state": "error", "error": "invalid_manifest"}
        except (HTTPError, URLError, HTTPException, TimeoutError, OSError):
            return {"state": "offline", "error": "network"}

    def download(self, release):
        release = self._release(release)
        if version_parts(release["version"]) <= version_parts(self.current_version):
            raise UpdateError("not_newer")
        target = self.folder / ("NEUCompanion-Setup-" + release["version"] + ".exe")
        temporary = None
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            if self._verified(target, release):
                return target
            with tempfile.NamedTemporaryFile(
                dir=self.folder, suffix=".part", delete=False
            ) as output:
                temporary = Path(output.name)
                size = 0
                digest = hashlib.sha256()
                with self._open(release["url"], downloading=True) as response:
                    while chunk := response.read(64 * 1024):
                        size += len(chunk)
                        if size > release["size"]:
                            raise UpdateError("size_mismatch")
                        output.write(chunk)
                        digest.update(chunk)
                if size != release["size"]:
                    raise UpdateError("size_mismatch")
                if digest.hexdigest() != release["sha256"]:
                    raise UpdateError("hash_mismatch")
            if not self._verified(temporary, release):
                raise UpdateError("invalid_installer")
            os.replace(temporary, target)
            return target
        except (HTTPError, URLError, HTTPException, TimeoutError) as error:
            raise UpdateError("network") from error
        except OSError as error:
            raise UpdateError("file_error") from error
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    @staticmethod
    def _verified(path, release):
        if not path.is_file() or path.stat().st_size != release["size"]:
            return False
        with path.open("rb") as stream:
            if stream.read(2) != b"MZ":
                return False
            stream.seek(0)
            return hashlib.file_digest(stream, "sha256").hexdigest() == release["sha256"]
