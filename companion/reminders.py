"""Windows bildirimlerinin kısa metinleri ve ortak gönderim işlemi."""

import sys
import re

NOTICE_LABELS = {
    "cancelled": ("İptal duyurusu", "Cancellation notice"),
    "rescheduled": ("Tarih / saat değişikliği", "Schedule change"),
    "delayed": ("Gecikme duyurusu", "Delay notice"),
    "unavailable": ("Katılamama duyurusu", "Unavailability notice"),
    "possible": ("Olası değişiklik", "Possible change"),
}


def send_campus_notification(kind, count, language="tr"):
    if kind not in ("news", "dates") or type(count) is not int or count < 1:
        return False
    if language == "en":
        title = "Campus updates" if kind == "news" else "University deadlines"
        message = f"{count} important notice(s). Check Campus in the app."
    else:
        title = "Kampüsten haberler" if kind == "news" else "Üniversite başvuru tarihleri"
        message = f"{count} önemli kayıt var. Ayrıntılar uygulamanın Kampüs bölümünde."
    return _toast(title, message)


def notice_label(kind, language="tr"):
    turkish, english = NOTICE_LABELS[kind]
    return english if language == "en" else turkish


def _toast(title, message):
    if sys.platform != "win32":
        return False
    try:
        from winotify import Notification

        Notification(
            app_id="NEU Academic Companion", title=title, msg=message, duration="short"
        ).show()
        return True
    except Exception:
        return False


def send_academic_alert(code, kind, subject, language="tr"):
    if kind not in NOTICE_LABELS or subject not in ("class", "exam", "assignment", "general"):
        return False
    # winotify uses a PowerShell template; raw source text never enters it.
    code = re.sub(r"[^A-Za-z0-9._ -]", "", str(code))[:30]
    names = {
        "class": ("Ders", "Class"),
        "exam": ("Sınav", "Exam"),
        "assignment": ("Ödev", "Assignment"),
        "general": ("Duyuru", "Notice"),
    }
    turkish, english = names[subject]
    name = english if language == "en" else turkish
    detail = (
        "Check the original announcement in the app."
        if language == "en"
        else "Kaynak duyurunun ayrıntıları uygulamada."
    )
    return _toast(notice_label(kind, language), f"{code} · {name}\n{detail}")


def send_morning_summary(overview, language="tr", source_current=True):
    keys = ("class_count", "deadline_count", "exam_count", "update_count", "timetable_pending")
    counts = {key: overview.get(key, 0) for key in keys}
    if any(type(value) is not int or value < 0 for value in counts.values()):
        return False
    if language == "en":
        title = "Today" if source_current else "Today · Last saved records"
        message = (
            f"Classes: {counts['class_count']} · Exams / deadlines: {counts['deadline_count']}"
            f" · Updates: {counts['update_count']}."
        )
        if counts["timetable_pending"]:
            message += f" Timetable pending for {counts['timetable_pending']} courses."
        message += " Details in the app."
    else:
        title = "Bugün" if source_current else "Bugün · Son kayıtlardan"
        message = (
            f"Ders: {counts['class_count']} · Sınav / teslim: {counts['deadline_count']}"
            f" · Güncelleme: {counts['update_count']}."
        )
        if counts["timetable_pending"]:
            message += f" {counts['timetable_pending']} dersin programı bekleniyor."
        message += " Ayrıntılar uygulamada."
    return _toast(title, message)


def send_conflict_warning(count, language="tr"):
    if type(count) is not int or count < 1:
        return False
    title = "Timetable warning" if language == "en" else "Program uyarısı"
    message = (
        f"{count} possible time conflicts in the next 7 days. Check the calendar."
        if language == "en"
        else f"Önümüzdeki 7 günde {count} olası saat çakışması. Takvimi kontrol et."
    )
    return _toast(title, message)


def send_exam_reminder(code, day, time, language):
    # Only use a restricted course code and validated date/time in a toast.
    code = re.sub(r"[^A-Za-z0-9._ -]", "", str(code))[:30]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return False
    if time and not re.fullmatch(r"\d{2}:\d{2}", time):
        return False
    title = "Exam reminder" if language == "en" else "Sınav hatırlatması"
    return _toast(title, f"{code}   {day}  {time}".strip())


def send_windows_notification(changes, deadlines, language):
    if any(type(count) is not int or count < 0 for count in (changes, deadlines)):
        raise ValueError("Invalid count")
    if sys.platform != "win32" or not changes + deadlines:
        return False
    # winotify metni PowerShell'e gömer; kaynak başlığı ve açıklaması buraya girmez.
    if language == "en":
        parts = []
        if changes:
            parts.append(f"Academic updates: {changes}")
        if deadlines:
            parts.append(f"Due today or tomorrow: {deadlines}")
        message = ". ".join(parts) + ". Open the app for details."
    else:
        parts = []
        if changes:
            parts.append(f"Yeni veya değişen kayıt: {changes}")
        if deadlines:
            parts.append(f"Bugün veya yarın ödev/sınav: {deadlines}")
        message = ". ".join(parts) + ". Ayrıntılar uygulamada."
    return _toast("NEU Academic Companion", message)
