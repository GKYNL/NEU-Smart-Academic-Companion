"""Kişisel hedefleri ve yayımlanan kayıtları kullanan basit akademik hesaplar."""

from datetime import date, datetime, time, timedelta
import json
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .domain import attendance_summary, grade_result, number, semester_gpa
from .i18n import ValidationError, translate
from .sources import academic_record


def preference(repo, key, default, low=0, high=100):
    try:
        return number(repo.setting(key, str(default)), key, low, high)
    except ValidationError:
        return default


def course_analysis(repo, course, language="tr"):
    course_id = course["id"]
    target = preference(repo, f"grade_target_{course_id}", course["target"])
    floor = preference(repo, f"grade_final_floor_{course_id}", course["final_floor"])
    result = grade_result(repo.assessments(course_id), target, floor, language)
    default_minimum = preference(repo, "attendance_minimum", 70)
    minimum = preference(repo, f"attendance_min_{course_id}", default_minimum)
    attendance = attendance_summary(repo.attendance(course_id), minimum)
    reasons = []

    def add(kind, severity, message, **values):
        reasons.append(
            {
                "kind": kind,
                "course_id": course_id,
                "title": course["code"],
                "reason": translate(language, message, **values),
                "severity": severity,
            }
        )

    if result.status == "impossible":
        add("grades", 3, "Kişisel hedef için gereken final puanı 100'ü aşıyor.")
    elif result.status == "below_target":
        if result.contribution >= target:
            add("grades", 3, "Kişisel final alt sınırı sağlanmadı.")
        else:
            add("grades", 3, "Açıklanan sonuç kişisel hedefinin altında.")
    elif result.status == "ready" and result.required_final >= 80:
        add(
            "grades",
            2,
            "Hedefin için finalden en az {score:.1f} gerekiyor.",
            score=result.required_final,
        )
    elif result.graded_average is not None and result.graded_average < target:
        add("grades", 1, "Açıklanan notların ortalaması kişisel hedefinin altında.")
    if attendance["at_risk"]:
        add(
            "attendance",
            2,
            "Kişisel kaydında devam %{percent:.0f}; seçtiğin eşik %{minimum:g}.",
            percent=attendance["percent"],
            minimum=minimum,
        )
    return {
        "result": result,
        "target": target,
        "final_floor": floor,
        "attendance": attendance,
        "reasons": reasons,
    }


def _timezone(name, fallback):
    if name:
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            pass
    return fallback


def study_zone(repo):
    names = [repo.setting("study_timezone")]
    for entity, rows in (("schedule", repo.schedule()), ("tasks", repo.tasks())):
        names.extend(repo.details(entity, row["id"]).get("timezone") for row in rows)
    for name in names:
        zone = _timezone(name, None)
        if zone is not None:
            return zone
    return datetime.now().astimezone().tzinfo


def task_deadline(repo, task, zone):
    details = repo.details("tasks", task["id"])
    source_zone = _timezone(details.get("timezone"), zone)
    clock = time.fromisoformat(details.get("time", "23:59"))
    return datetime.combine(
        date.fromisoformat(task["due_date"]), clock, source_zone
    ).astimezone(zone)


def task_priorities(repo, tasks, now, language):
    items = []
    for task in tasks:
        deadline = task_deadline(repo, task, now.tzinfo)
        if deadline < now:
            continue
        days = (deadline.date() - now.date()).days
        if days > 14 or (days > 7 and task["kind"] != "Sınav"):
            continue
        if days == 0:
            reason = translate(language, "Bugün")
        else:
            reason = translate(language, "{days} gün kaldı", days=days)
        if days == 0:
            severity = 3
        elif days <= 2 or task["kind"] == "Sınav":
            severity = 2
        else:
            severity = 1
        items.append(
            {
                "kind": "tasks",
                "course_id": task["course_id"],
                "task_id": task["id"],
                "title": task["title"],
                "reason": reason,
                "severity": severity,
                "due_date": deadline.date().isoformat(),
                "deadline": deadline,
            }
        )
    return items


def class_intervals(repo, day, zone):
    """Kaynağın saat dilimindeki haftalık dersleri planın saatine çevir."""
    blocked = []
    for row in repo.schedule():
        name = repo.details("schedule", row["id"]).get("timezone")
        source_zone = _timezone(name, zone)
        # Farklı saat dilimlerinde bir ders komşu takvim gününe taşınabilir.
        for offset in (-1, 0, 1):
            source_day = day + timedelta(days=offset)
            if source_day.weekday() != row["weekday"]:
                continue
            start = datetime.combine(
                source_day, time.fromisoformat(row["start_time"]), source_zone
            )
            end = datetime.combine(
                source_day, time.fromisoformat(row["end_time"]), source_zone
            )
            start, end = start.astimezone(zone), end.astimezone(zone)
            if start.date() == day or end.date() == day:
                blocked.append((start, end))
    return sorted(blocked)


def study_jobs(repo, courses, analyses, priorities, now, language):
    by_id = {course["id"]: course for course in courses}
    tasks = {task["id"]: task for task in repo.tasks()}
    jobs = []
    for item in priorities:
        if item["kind"] != "tasks":
            continue
        task = tasks[item["task_id"]]
        days = (item["deadline"].date() - now.date()).days
        minutes = {"Sınav": 120, "Proje": 90, "Ödev": 60}.get(task["kind"], 30)
        if days == 0:
            urgency = 100
        elif days <= 2:
            urgency = 80
        elif days <= 7:
            urgency = 50
        else:
            urgency = 20
        grade_risk = any(
            reason["kind"] == "grades" for reason in analyses[task["course_id"]]["reasons"]
        )
        jobs.append(
            {
                **item,
                "code": by_id[task["course_id"]]["code"],
                "minutes": minutes,
                "rank": urgency
                + (15 if task["kind"] == "Sınav" else 0)
                + (10 if grade_risk else 0),
            }
        )
    occupied_courses = {job["course_id"] for job in jobs}
    for course in courses:
        reasons = [
            reason
            for reason in analyses[course["id"]]["reasons"]
            if reason["kind"] == "grades"
        ]
        if (
            not reasons
            or course["id"] in occupied_courses
            or analyses[course["id"]]["result"].graded_weight >= 100
        ):
            continue
        jobs.append(
            {
                "kind": "grades",
                "course_id": course["id"],
                "code": course["code"],
                "title": translate(language, "{code} · Konu tekrarı", code=course["code"]),
                "reason": reasons[0]["reason"],
                "minutes": 60,
                "rank": 55,
                "deadline": datetime.combine(
                    now.date() + timedelta(days=7), time.min, now.tzinfo
                ),
            }
        )
    return sorted(
        jobs, key=lambda job: (-job["rank"], job["deadline"], job["course_id"], job["title"])
    )


def free_slot(day, now, blocked, deadline, minutes):
    start = max(datetime.combine(day, time(8), now.tzinfo), now)
    # Saatleri beş dakikalık sınırlara yuvarla; geçmişe oturum yerleştirme.
    rounded = start.replace(second=0, microsecond=0)
    if rounded < start:
        rounded += timedelta(minutes=1)
    start = rounded + timedelta(minutes=(-rounded.minute) % 5)
    limit = min(datetime.combine(day, time(22), now.tzinfo), deadline)
    for busy_start, busy_end in sorted(blocked):
        if busy_end <= start:
            continue
        available = int((min(busy_start, limit) - start).total_seconds() // 60)
        duration = min(minutes, available)
        duration -= duration % 15
        if duration >= 15:
            return start, start + timedelta(minutes=duration)
        start = max(start, busy_end)
        if start >= limit:
            return None
    duration = min(minutes, int((limit - start).total_seconds() // 60))
    duration -= duration % 15
    if duration < 15:
        return None
    return start, start + timedelta(minutes=duration)


def study_plan(repo, courses, analyses, priorities, now, language):
    daily_limit = int(preference(repo, "study_daily_minutes", 90, 30, 120))
    plan = [
        {"date": (now.date() + timedelta(days=offset)).isoformat(), "sessions": []}
        for offset in range(7)
    ]
    blocked = {
        day["date"]: class_intervals(repo, date.fromisoformat(day["date"]), now.tzinfo)
        for day in plan
    }
    unallocated = []
    for job in study_jobs(repo, courses, analyses, priorities, now, language):
        remaining = job["minutes"]
        for day in plan:
            day_date = date.fromisoformat(day["date"])
            if day_date > job["deadline"].date():
                break
            while remaining and len(day["sessions"]) < 3:
                budget = daily_limit - sum(session["duration"] for session in day["sessions"])
                requested = min(45, remaining, budget)
                if requested < 15:
                    break
                slot = free_slot(
                    day_date, now, blocked[day["date"]], job["deadline"], requested
                )
                if not slot:
                    break
                start, end = slot
                duration = int((end - start).total_seconds() // 60)
                session = {
                    "course_id": job["course_id"],
                    "code": job["code"],
                    "title": job["title"],
                    "reason": job["reason"],
                    "duration": duration,
                    "start": start.strftime("%H:%M"),
                    "end": end.strftime("%H:%M"),
                }
                if "task_id" in job:
                    session["task_id"] = job["task_id"]
                day["sessions"].append(session)
                blocked[day["date"]].append((start, end + timedelta(minutes=10)))
                remaining -= duration
        if remaining:
            unallocated.append(
                {
                    "course_id": job["course_id"],
                    "code": job["code"],
                    "title": job["title"],
                    "minutes": remaining,
                    "reason": translate(
                        language,
                        "Uygun zaman kalmadı; {minutes} dk yerleştirilemedi.",
                        minutes=remaining,
                    ),
                }
            )
    for day in plan:
        day["sessions"].sort(key=lambda session: session["start"])
    return plan, unallocated, daily_limit


def semester_results(repo, courses):
    rows = []
    for course in courses:
        points = repo.details("courses", course["id"]).get("grade_points")
        rows.append({"code": course["code"], "credits": course["credits"], "points": points})
    gpa, credits = semester_gpa((row["credits"], row["points"]) for row in rows)
    return {"gpa": gpa, "credits": credits, "courses": rows}


def academic_overview(repo, language="tr", today=None, now=None):
    zone = study_zone(repo)
    if now is None:
        now = datetime.combine(today, time(8), zone) if today else datetime.now(zone)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=zone)
    else:
        now = now.astimezone(zone)
    courses = repo.courses()
    analyses = {course["id"]: course_analysis(repo, course, language) for course in courses}
    priorities = task_priorities(repo, repo.tasks(), now, language)
    for analysis in analyses.values():
        priorities.extend(analysis["reasons"])
    priorities.sort(
        key=lambda item: (-item["severity"], item.get("due_date", "9999"), item["title"])
    )
    score_points = []
    for course in courses:
        for row in repo.assessments(course["id"]):
            if row["score"] is None:
                continue
            details = repo.details("assessments", row["id"])
            score_points.append(
                {
                    "course_id": course["id"],
                    "code": course["code"],
                    "title": row["title"],
                    "score": row["score"],
                    "date": details.get("published_at"),
                }
            )
    try:
        record = academic_record(json.loads(repo.setting("academic_record", "null")))
    except (ValueError, TypeError, ValidationError):
        record = None
    plan, unallocated, daily_limit = study_plan(
        repo, courses, analyses, priorities, now, language
    )
    return {
        "academic_record": record,
        "semester": semester_results(repo, courses),
        "score_points": score_points,
        "priorities": priorities,
        "plan": plan,
        "unallocated": unallocated,
        "daily_minutes": daily_limit,
        "timezone": str(zone),
    }
