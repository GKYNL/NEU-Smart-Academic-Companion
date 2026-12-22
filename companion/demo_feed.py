"""Gerçek sisteme bağlanmadan yeni açıklamaları canlandıran kurgusal kaynak."""

from copy import deepcopy
from datetime import datetime, timezone, date, timedelta
from time import monotonic
from .sources import demo_snapshot


class DemoProvider:
    def __init__(self, timeline=False, clock=monotonic, start_date=None):
        self.timeline = timeline
        self.clock = clock
        self.started = clock()
        self.snapshot = demo_snapshot(start_date)
        if start_date is not None and not timeline:
            self.snapshot["courses"].extend([
                {"external_id": "c103", "code": "DEMO-IMP103",
                 "title": "Örnek Teknik İngilizce", "credits": 3, "grade_points": 3.5},
                {"external_id": "c104", "code": "DEMO-IMP104",
                 "title": "Örnek Programlama", "credits": 4, "grade_points": 3.0},
            ])
            self.snapshot["assessments"].extend([
                {"external_id": "a5", "course_external_id": "c103", "title": "Final",
                 "weight": 100, "score": 88, "is_final": True},
                {"external_id": "a6", "course_external_id": "c104", "title": "Final",
                 "weight": 100, "score": 81, "is_final": True},
            ])
            self.snapshot["tasks"].append({
                "external_id": "sample-exam",
                "course_external_id": "c102",
                "title": "Örnek Veri Analizi sınavı",
                "kind": "Sınav",
                "due_date": (start_date + timedelta(days=1)).isoformat(),
            })
        self.snapshot["source_id"] = "DEMO-STUDENT-001-2026-FALL"
        self.snapshot["complete"] = True
        self.snapshot["academic_record"] = {
            "gpa": 2.87,
            "gpa_scale": 4,
            "term": "2026–2027 Güz · Örnek",
            "source_name": "Örnek öğrenci işleri",
        }
        self.snapshot["assessments"][2]["score"] = None
        published = datetime.now(timezone.utc).isoformat()
        for entity in ("courses", "assessments", "tasks", "schedule"):
            for row in self.snapshot[entity]:
                row["details"] = {
                    "source_name": "Örnek kampüs sistemi",
                    "source_url": f"https://example.invalid/{entity}/{row['external_id']}",
                    "published_at": published,
                }
                if entity == "schedule":
                    row["details"]["timezone"] = "Asia/Nicosia"
                if row["external_id"] == "sample-exam":
                    row["details"].update(time="10:00", room="B102", timezone="Asia/Nicosia")
        self.snapshot["tasks"][0]["details"].update(
            description="Bir kütüphane uygulaması için sınıfları ve ilişkileri gösteren kısa bir tasarım hazırlayın.",
            time="23:59",
            timezone="Europe/Istanbul",
            attachments=[
                {
                    "name": "Ödev yönergesi.pdf",
                    "url": "https://example.invalid/files/design-assignment.pdf",
                }
            ],
        )
        self.snapshot["tasks"][1]["details"].update(
            description="Paylaşılan örnek veri üzerinde temel analizleri tamamlayın.",
            time="17:00",
            timezone="Europe/Istanbul",
        )
        for row in self.snapshot["assessments"]:
            row["details"]["source_name"] = "Örnek öğrenci işleri"
        self.snapshot["announcements"] = [
            {
                "external_id": "news1",
                "course_external_id": "c101",
                "title": "Proje grupları açıklandı",
                "body": "Kurgusal duyuru: proje grupları ders sayfasında paylaşıldı.",
                "published_at": published,
                "details": {
                    "source_name": "Örnek kampüs sistemi",
                    "source_url": "https://example.invalid/announcements/news1",
                    "published_at": published,
                },
            }
        ]

    def fetch_snapshot(self):
        snapshot = deepcopy(self.snapshot)
        elapsed = self.clock() - self.started if self.timeline else 0
        today = date.today()
        if elapsed >= 20:
            snapshot["tasks"].append(
                {
                    "external_id": "new-assignment",
                    "course_external_id": "c101",
                    "title": "Sınıf diyagramı ödevi",
                    "kind": "Ödev",
                    "due_date": (today + timedelta(days=4)).isoformat(),
                    "details": {
                        "description": "Verilen senaryo için bir sınıf diyagramı hazırlayıp ders sayfasına yükleyin.",
                        "time": "23:59",
                        "timezone": "Europe/Istanbul",
                        "source_name": "Örnek kampüs sistemi",
                        "source_url": "https://example.invalid/assignments/new-assignment",
                        "published_at": self._published_at(20),
                        "attachments": [
                            {
                                "name": "Senaryo.pdf",
                                "url": "https://example.invalid/files/scenario.pdf",
                            }
                        ],
                    },
                }
            )
        if elapsed >= 40:
            snapshot["tasks"].append(
                {
                    "external_id": "new-exam",
                    "course_external_id": "c102",
                    "title": "Veri Analizi vize sınavı",
                    "kind": "Sınav",
                    "due_date": (today + timedelta(days=6)).isoformat(),
                    "details": {
                        "description": "İlk dört haftanın konuları sınav kapsamındadır.",
                        "time": "10:00",
                        "room": "Örnek B102",
                        "timezone": "Europe/Istanbul",
                        "source_name": "Örnek kampüs sistemi",
                        "source_url": "https://example.invalid/exams/new-exam",
                        "published_at": self._published_at(40),
                    },
                }
            )
        if elapsed >= 60:
            snapshot["assessments"][2]["score"] = 82
            snapshot["assessments"][2]["details"]["published_at"] = self._published_at(60)
        if elapsed >= 80:
            snapshot["tasks"][-1]["due_date"] = (today + timedelta(days=8)).isoformat()
            snapshot["tasks"][-1]["details"]["time"] = "13:00"
            snapshot["announcements"].append(
                {
                    "external_id": "news2",
                    "course_external_id": "c102",
                    "title": "Sınav tarihi güncellendi",
                    "body": "Kurgusal duyuru: vize sınavı iki gün ileri alındı. Takvim güncellendi.",
                    "published_at": self._published_at(80),
                    "details": {
                        "source_name": "Örnek kampüs sistemi",
                        "source_url": "https://example.invalid/announcements/news2",
                        "published_at": self._published_at(80),
                    },
                }
            )
        snapshot["generated_at"] = datetime.now(timezone.utc).isoformat()
        return snapshot

    def _published_at(self, seconds):
        initial = datetime.fromisoformat(self.snapshot["announcements"][0]["published_at"])
        return (initial + timedelta(seconds=seconds)).isoformat()
