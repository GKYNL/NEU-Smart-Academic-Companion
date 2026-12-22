"""Pure, portable academic rules; no UI, storage or network dependencies."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
import math
from .i18n import translate, ValidationError


def number(value, label, low=0, high=100):
    try:
        result = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        raise ValidationError("{label}: geçerli bir sayı girin.", label=label) from None
    if not math.isfinite(result) or not low <= result <= high:
        raise ValidationError(
            "{label}: {low}–{high} aralığında olmalı.", label=label, low=low, high=high
        )
    return result


def text(value, label, limit=160):
    result = str(value or "").strip()
    if not result or len(result) > limit:
        raise ValidationError("{label}: 1–{limit} karakter girin.", label=label, limit=limit)
    return result


def iso_date(value):
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError):
        raise ValidationError("Tarih YYYY-AA-GG biçiminde olmalı (ör. 2026-10-17).") from None


def time_value(value):
    try:
        result = datetime.strptime(str(value), "%H:%M").strftime("%H:%M")
    except (ValueError, TypeError):
        raise ValidationError("Saat SS:DD biçiminde olmalı (ör. 09:30).") from None
    return result


@dataclass(frozen=True)
class GradeResult:
    status: str
    contribution: float
    graded_weight: float
    graded_average: float | None
    required_final: float | None
    explanation: str


def grade_result(assessments, target=60, final_floor=0, language="tr"):
    """Weights are percentages; missing scores are unknown, never silently zero.

    Required final is computed only with a complete 100% plan, exactly one
    final, and all non-final scores entered. Required score rounds UP to .01.
    A user-defined final minimum is applied separately from the weighted target.
    """
    target = number(target, "Hedef")
    final_floor = number(final_floor, "Final alt sınırı")
    rows = list(assessments)
    if any(row["weight"] is None for row in rows):
        return GradeResult(
            "incomplete",
            0,
            0,
            None,
            None,
            translate(language, "Ağırlıklar açıklanmadan hesap yapılamaz."),
        )
    for row in rows:
        number(row["weight"], "Ağırlık", 0.01, 100)
        if row["score"] is not None:
            number(row["score"], "Not")
    total = sum(Decimal(str(r["weight"])) for r in rows)
    known = [r for r in rows if r["score"] is not None]
    earned = sum(Decimal(str(r["score"])) * Decimal(str(r["weight"])) / 100 for r in known)
    weight = sum(float(r["weight"]) for r in known)
    average = float(earned) / weight * 100 if weight else None

    def result(status, required, explanation, **values):
        message = translate(language, explanation, **values)
        return GradeResult(status, float(earned), weight, average, required, message)

    if abs(total - 100) > Decimal("0.000001"):
        return result(
            "invalid_weights",
            None,
            "Ağırlık toplamı %{total:g}. Hesap için %100 olmalı.",
            total=float(total),
        )
    finals = [r for r in rows if r["is_final"]]
    if len(finals) != 1:
        return result(
            "invalid_final",
            None,
            "Hesap için tam bir değerlendirmeyi final olarak işaretleyin.",
        )
    final = finals[0]
    if any(r["score"] is None for r in rows if not r["is_final"]):
        return result(
            "incomplete",
            None,
            "Final dışındaki eksik notları girin; gerekli final henüz hesaplanamaz.",
        )
    before_final = sum(
        Decimal(str(r["score"])) * Decimal(str(r["weight"])) / 100
        for r in rows
        if not r["is_final"]
    )
    required = max(
        Decimal(0),
        Decimal(str(final_floor)),
        (Decimal(str(target)) - before_final) * 100 / Decimal(str(final["weight"])),
    )
    needed = float(required.quantize(Decimal("0.01"), rounding=ROUND_CEILING))
    if final["score"] is not None:
        passed = earned >= Decimal(str(target)) and float(final["score"]) >= final_floor
        return result(
            "passed" if passed else "below_target",
            needed,
            (
                "Girilen notlarla hedef ve final alt sınırı sağlanıyor."
                if passed
                else "Girilen notlar hedefi veya final alt sınırını karşılamıyor."
            ),
        )
    if needed > 100:
        return result(
            "impossible",
            needed,
            "Bu notlarla hedef için 100 üstü final gerekiyor. Hedefi veya not planını gözden geçirin.",
        )
    return result(
        "ready",
        needed,
        "Hedef {target:g} için finalden en az {needed:.2f} gerekir. Final alt sınırı: {floor:g}.",
        target=target,
        needed=needed,
        floor=final_floor,
    )


def semester_gpa(entries):
    """Each entry is a pair of course credits and points on a 4.0 scale."""
    credits = Decimal(0)
    total = Decimal(0)
    for credit, points in entries:
        if points is None or not str(points).strip():
            continue
        weight = Decimal(str(number(credit, "Kredi", 0, 30)))
        grade = Decimal(str(number(points, "GPA", 0, 4)))
        credits += weight
        total += weight * grade
    if not credits:
        return None, 0
    return (total / credits).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), credits


def attendance_summary(records, minimum=70):
    """Cancelled meetings are excluded; excused absences count as absent.

    This conservative personal convention is explicit in the UI, not a policy.
    """
    rows = list(records)
    held = [r for r in rows if r["status"] != "cancelled"]
    present = sum(r["status"] == "present" for r in held)
    percent = present * 100 / len(held) if held else None
    return {
        "held": len(held),
        "present": present,
        "absent": len(held) - present,
        "percent": percent,
        "at_risk": percent is not None and percent < minimum,
    }
