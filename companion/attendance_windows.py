"""Windows bildirim düğmeleri ve arka plan hatırlatması."""

from datetime import date, datetime
from html import escape
from pathlib import Path
import atexit
import csv
import io
import ntpath
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

PROTOCOL = "neucompanion-attendance"
TASK_NAME = "NEUCompanion-PersonalAttendance"
_GUI_MUTEX = None


def hold_app_mutex():
    """Let the installer detect an open app without restricting extra app windows."""
    global _GUI_MUTEX
    if sys.platform != "win32" or _GUI_MUTEX is not None:
        return True
    try:
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        kernel.CreateMutexW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        handle = kernel.CreateMutexW(None, False, "NEUCompanion.GUI")
        if not handle:
            return False
        _GUI_MUTEX = handle

        def close():
            global _GUI_MUTEX
            if _GUI_MUTEX is not None:
                kernel.CloseHandle(_GUI_MUTEX)
                _GUI_MUTEX = None

        atexit.register(close)
        return True
    except (OSError, AttributeError):
        return False


def command_prefix():
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).resolve())]
    python = Path(sys.executable).resolve()
    quiet = python.with_name("pythonw.exe")
    if quiet.is_file():
        python = quiet
    return [str(python), str(Path(__file__).resolve().parents[1] / "main.py")]


def background_command(database_path=None, prefix=None):
    args = list(prefix or command_prefix())
    if database_path is not None:
        args += ["--attendance-db", str(Path(database_path).resolve())]
    return args + ["--background-check"]


def protocol_command(database_path=None, prefix=None):
    args = background_command(database_path, prefix)[:-1]
    return subprocess.list2cmdline(args + ["--attendance-action"]) + ' "%1"'


def install_protocol(database_path=None):
    """Yalnızca bu Windows kullanıcısı için bildirim yanıt bağlantısını kaydeder."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        path = "Software\\Classes\\" + PROTOCOL
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "URL:NEU personal attendance")
            winreg.SetValueEx(key, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(
            winreg.HKEY_CURRENT_USER, path + "\\shell\\open\\command"
        ) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, protocol_command(database_path))
        return True
    except OSError:
        return False


def task_xml(database_path=None, prefix=None, start=None):
    """Windows hatırlatıcısının görev tanımını üretir."""
    args = background_command(database_path, prefix)
    start = start or datetime.combine(date.today(), datetime.min.time()).replace(hour=8)
    root = ET.Element(
        "Task",
        {"version": "1.2", "xmlns": "http://schemas.microsoft.com/windows/2004/02/mit/task"},
    )
    registration = ET.SubElement(root, "RegistrationInfo")
    ET.SubElement(registration, "Description").text = (
        "NEU Companion academic updates and personal attendance reminders"
    )
    triggers = ET.SubElement(root, "Triggers")
    trigger = ET.SubElement(triggers, "CalendarTrigger")
    repetition = ET.SubElement(trigger, "Repetition")
    ET.SubElement(repetition, "Interval").text = "PT5M"
    ET.SubElement(repetition, "Duration").text = "P1D"
    ET.SubElement(repetition, "StopAtDurationEnd").text = "false"
    ET.SubElement(trigger, "StartBoundary").text = start.isoformat(timespec="seconds")
    ET.SubElement(trigger, "Enabled").text = "true"
    daily = ET.SubElement(trigger, "ScheduleByDay")
    ET.SubElement(daily, "DaysInterval").text = "1"
    logon = ET.SubElement(triggers, "LogonTrigger")
    ET.SubElement(logon, "Enabled").text = "true"
    principals = ET.SubElement(root, "Principals")
    principal = ET.SubElement(principals, "Principal", {"id": "Author"})
    ET.SubElement(principal, "LogonType").text = "InteractiveToken"
    ET.SubElement(principal, "RunLevel").text = "LeastPrivilege"
    settings = ET.SubElement(root, "Settings")
    for name, value in (
        ("MultipleInstancesPolicy", "IgnoreNew"),
        ("DisallowStartIfOnBatteries", "false"),
        ("StopIfGoingOnBatteries", "false"),
        ("StartWhenAvailable", "true"),
        ("RunOnlyIfNetworkAvailable", "false"),
        ("AllowStartOnDemand", "true"),
        ("Enabled", "true"),
        ("Hidden", "true"),
        ("ExecutionTimeLimit", "PT2M"),
    ):
        ET.SubElement(settings, name).text = value
    actions = ET.SubElement(root, "Actions", {"Context": "Author"})
    execute = ET.SubElement(actions, "Exec")
    ET.SubElement(execute, "Command").text = args[0]
    ET.SubElement(execute, "Arguments").text = subprocess.list2cmdline(args[1:])
    ET.SubElement(execute, "WorkingDirectory").text = str(Path(args[0]).parent)
    return '<?xml version="1.0" encoding="UTF-16"?>\n' + ET.tostring(root, encoding="unicode")


def _run(args):
    return (
        subprocess.run(
            args,
            capture_output=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).returncode
        == 0
    )


def set_background_reminder(enabled, database_path=None):
    """Hatırlatıcıyı açar veya kapatır. Yönetici yetkisi veya parola istemez."""
    if sys.platform != "win32":
        return False
    path = None
    try:
        if not enabled:
            if not background_reminder_installed():
                return True
            return _run(["schtasks.exe", "/Delete", "/TN", TASK_NAME, "/F"])
        if not install_protocol(database_path):
            return False
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".xml", encoding="utf-16", delete=False
        ) as handle:
            path = handle.name
            handle.write(task_xml(database_path))
        return _run(["schtasks.exe", "/Create", "/TN", TASK_NAME, "/XML", path, "/F"])
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        if path is not None:
            Path(path).unlink(missing_ok=True)


def background_reminder_installed():
    if sys.platform != "win32":
        return False
    try:
        return _run(["schtasks.exe", "/Query", "/TN", TASK_NAME])
    except (OSError, subprocess.SubprocessError):
        return False


def _same_executable(value, expected):
    value = value.strip().removeprefix('"').removesuffix('"')
    return (
        bool(value)
        and ntpath.isabs(value)
        and (
            ntpath.normcase(ntpath.normpath(value))
            == ntpath.normcase(ntpath.normpath(expected))
        )
    )


def _remove_owned_task(expected):
    options = {
        "capture_output": True,
        "timeout": 20,
        "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0),
    }
    result = subprocess.run(["schtasks.exe", "/Query", "/TN", TASK_NAME, "/XML"], **options)
    if result.returncode:
        # Schtasks gives the same exit code for a missing task and a query error.
        listing = subprocess.run(["schtasks.exe", "/Query", "/FO", "CSV", "/NH"], **options)
        if listing.returncode:
            return False
        rows = csv.reader(io.StringIO(listing.stdout.decode("utf-8", errors="replace")))
        return not any(
            row and row[0].lstrip("\\").casefold() == TASK_NAME.casefold() for row in rows
        )
    raw = result.stdout
    plain_xml = raw.replace(b"\x00", b"").upper()
    if len(raw) > 1_000_000 or b"<!DOCTYPE" in plain_xml or b"<!ENTITY" in plain_xml:
        return False
    task = ET.fromstring(raw)
    actions = task.find("{*}Actions")
    commands = task.findall("{*}Actions/{*}Exec/{*}Command")
    if actions is None or len(actions) != 1 or len(commands) != 1:
        return False
    if not _same_executable(commands[0].text or "", expected):
        return True
    return _run(["schtasks.exe", "/Delete", "/TN", TASK_NAME, "/F"])


def _remove_owned_protocol(expected):
    import winreg

    path = "Software\\Classes\\" + PROTOCOL
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path + "\\shell\\open\\command") as key:
            command, _ = winreg.QueryValueEx(key, "")
    except FileNotFoundError:
        return True
    # Read only the first argument; never execute the registered command.
    match = re.match(r'^\s*(?:"([^"\r\n]+)"|([^\s"]+))(?:\s|$)', command)
    if not match or not _same_executable(match.group(1) or match.group(2), expected):
        return True
    for suffix in ("\\shell\\open\\command", "\\shell\\open", "\\shell", ""):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path + suffix)
        except FileNotFoundError:
            pass
    return True


def remove_windows_integration(executable=None):
    """Remove only the task and URL handler owned by this installation; keep user data."""
    if sys.platform != "win32":
        return False
    expected = str(executable or sys.executable)
    success = True
    for remove in (_remove_owned_task, _remove_owned_protocol):
        try:
            success = remove(expected) and success
        except (OSError, subprocess.SubprocessError, ET.ParseError, ValueError, TypeError):
            success = False
    return success


def send_attendance_notification(
    question, present_uri, absent_uri, language="tr", database_path=None
):
    if sys.platform != "win32":
        return False
    pattern = (
        r"neucompanion-attendance://answer/?\?key=([a-f0-9]{64})&token=([a-f0-9]{64})&status="
    )
    present = re.fullmatch(pattern + "present", present_uri)
    absent = re.fullmatch(pattern + "absent", absent_uri)
    if (
        not present
        or not absent
        or present.groups() != absent.groups()
        or question["key"] != present.group(1)
    ):
        return False
    day = date.fromisoformat(question["day"]).isoformat()
    times = [question["start_time"], question["end_time"]]
    if not all(re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value) for value in times):
        return False
    if database_path is not None and not install_protocol(database_path):
        return False
    # Winotify uses a PowerShell template: course titles and other external text stay out.
    code = re.sub(r"[^A-Za-z0-9._ -]", "", question["code"])[:30]
    is_en = language == "en"
    title = "Personal attendance (unofficial)" if is_en else "Kişisel devam (resmî değil)"
    prompt = "Did you attend?" if is_en else "Derse gittin mi?"
    try:
        from winotify import Notification

        toast = Notification(
            app_id="NEU Academic Companion",
            title=title,
            msg=f"{code} | {day} | {times[0]}-{times[1]}\n{prompt}",
            duration="long",
        )
        toast.tag = question["key"][:16]
        toast.add_actions("Attended" if is_en else "Gittim", escape(present_uri, quote=True))
        toast.add_actions("Absent" if is_en else "Gitmedim", escape(absent_uri, quote=True))
        toast.show()
        return True
    except Exception:
        return False
