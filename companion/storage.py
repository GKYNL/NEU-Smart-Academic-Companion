"""SQLite repository. Connections are short-lived and safe across Flet threads."""

from contextlib import contextmanager
from datetime import date, timedelta, datetime
import json
import os
from pathlib import Path
import sqlite3

from .domain import iso_date, number, text
from .i18n import ValidationError, translate

SCHEMA_VERSION = 5


def default_data_dir():
    override = os.environ.get("NEU_COMPANION_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    flet_dir = os.environ.get("FLET_APP_STORAGE_DATA")
    if flet_dir:
        return Path(flet_dir) / "neu_companion"
    if os.name == "nt":
        return (
            Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
            / "NEUCompanion"
        )
    return (
        Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        / "neu_companion"
    )


class Repository:
    def __init__(self, path=None, seed=True):
        self.path = Path(path) if path else default_data_dir() / "academic.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError("Veritabanı daha yeni bir uygulama sürümüyle oluşturulmuş.")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS courses(
                    id INTEGER PRIMARY KEY, code TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    title TEXT NOT NULL, instructor TEXT NOT NULL DEFAULT '',
                    credits REAL NOT NULL CHECK(credits BETWEEN 0 AND 30),
                    target REAL NOT NULL CHECK(target BETWEEN 0 AND 100),
                    final_floor REAL NOT NULL CHECK(final_floor BETWEEN 0 AND 100),
                    attendance_min REAL NOT NULL CHECK(attendance_min BETWEEN 0 AND 100));
                CREATE TABLE IF NOT EXISTS assessments(
                    id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
                    title TEXT NOT NULL, weight REAL CHECK(weight>0 AND weight<=100),
                    score REAL CHECK(score BETWEEN 0 AND 100),
                    is_final INTEGER NOT NULL CHECK(is_final IN (0,1)));
                CREATE TABLE IF NOT EXISTS tasks(
                    id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
                    title TEXT NOT NULL, due_date TEXT NOT NULL, kind TEXT NOT NULL,
                    priority TEXT NOT NULL CHECK(priority IN ('normal','high')),
                    done INTEGER NOT NULL DEFAULT 0 CHECK(done IN (0,1)), notes TEXT NOT NULL DEFAULT '');
                CREATE TABLE IF NOT EXISTS attendance(
                    id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
                    day TEXT NOT NULL, session TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('present','absent','excused','cancelled')),
                    UNIQUE(course_id, day, session));
                CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(due_date);
                CREATE INDEX IF NOT EXISTS idx_assessments_course ON assessments(course_id);
                CREATE INDEX IF NOT EXISTS idx_attendance_course ON attendance(course_id);
            """)
            weight_column = next(
                row
                for row in db.execute("PRAGMA table_info(assessments)")
                if row[1] == "weight"
            )
            if weight_column[3]:
                db.executescript("""
                    ALTER TABLE assessments RENAME TO old_assessments;
                    CREATE TABLE assessments(
                        id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
                        title TEXT NOT NULL, weight REAL CHECK(weight>0 AND weight<=100),
                        score REAL CHECK(score BETWEEN 0 AND 100),
                        is_final INTEGER NOT NULL CHECK(is_final IN (0,1)));
                    INSERT INTO assessments SELECT * FROM old_assessments;
                    DROP TABLE old_assessments;
                    CREATE INDEX idx_assessments_course ON assessments(course_id);
                """)
            db.executescript("""
                CREATE TABLE IF NOT EXISTS schedule(
                    id INTEGER PRIMARY KEY,
                    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
                    weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6),
                    start_time TEXT NOT NULL, end_time TEXT NOT NULL,
                    room TEXT NOT NULL DEFAULT '');
                CREATE TABLE IF NOT EXISTS imported_records(
                    source_id TEXT NOT NULL, entity TEXT NOT NULL,
                    external_id TEXT NOT NULL, local_id INTEGER NOT NULL,
                    last_values TEXT NOT NULL,
                    PRIMARY KEY(source_id,entity,external_id),
                    UNIQUE(entity,local_id));
                CREATE TABLE IF NOT EXISTS import_runs(
                    id INTEGER PRIMARY KEY, source_id TEXT NOT NULL,
                    imported_at TEXT NOT NULL, created INTEGER NOT NULL,
                    updated INTEGER NOT NULL, skipped INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS idx_schedule_day ON schedule(weekday,start_time);
                CREATE TABLE IF NOT EXISTS announcements(
                    id INTEGER PRIMARY KEY,
                    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
                    title TEXT NOT NULL, body TEXT NOT NULL, published_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS record_details(
                    entity TEXT NOT NULL, local_id INTEGER NOT NULL,
                    details TEXT NOT NULL,
                    PRIMARY KEY(entity,local_id));
                CREATE TABLE IF NOT EXISTS record_changes(
                    id INTEGER PRIMARY KEY,
                    entity TEXT NOT NULL, local_id INTEGER NOT NULL,
                    external_id TEXT NOT NULL, source_id TEXT NOT NULL,
                    kind TEXT NOT NULL, old_values TEXT NOT NULL, new_values TEXT NOT NULL,
                    changed_at TEXT NOT NULL,
                    seen INTEGER NOT NULL DEFAULT 0,
                    notified INTEGER NOT NULL DEFAULT 0);
                CREATE INDEX IF NOT EXISTS idx_changes_record
                    ON record_changes(entity,local_id,seen,id);
                CREATE TABLE IF NOT EXISTS attendance_questions(
                    key TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL, external_id TEXT NOT NULL,
                    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
                    schedule_id INTEGER REFERENCES schedule(id) ON DELETE SET NULL,
                    day TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL,
                    timezone TEXT NOT NULL DEFAULT '',
                    code TEXT NOT NULL, title TEXT NOT NULL,
                    status TEXT CHECK(status IN ('present','absent','cancelled')),
                    created_at TEXT NOT NULL, answered_at TEXT,
                    token TEXT, token_expires TEXT,
                    notified INTEGER NOT NULL DEFAULT 0 CHECK(notified IN (0,1)));
                CREATE INDEX IF NOT EXISTS idx_attendance_questions_pending
                    ON attendance_questions(status,day,course_id);
            """)
            # Bu tablolar birden fazla kayıt türüne ait olduğu için silme bağlantısı burada.
            for entity in ("courses", "assessments", "tasks", "schedule", "announcements"):
                db.executescript(f"""
                    CREATE TRIGGER IF NOT EXISTS cleanup_{entity}_details
                    AFTER DELETE ON {entity}
                    BEGIN
                        DELETE FROM record_details WHERE entity='{entity}' AND local_id=OLD.id;
                        DELETE FROM record_changes WHERE entity='{entity}' AND local_id=OLD.id;
                        DELETE FROM imported_records WHERE entity='{entity}' AND local_id=OLD.id;
                    END;
                """)
            db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            if not db.execute("SELECT 1 FROM settings WHERE key='initialized'").fetchone():
                if seed:
                    self._seed(db)
                db.execute("INSERT INTO settings VALUES('initialized', '1')")
                db.execute(
                    "INSERT OR REPLACE INTO settings VALUES('sample_notice', ?)",
                    ("1" if seed else "0",),
                )

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def query(self, sql, args=()):
        with self.connection() as db:
            return [dict(row) for row in db.execute(sql, args)]

    def courses(self):
        return self.query("SELECT * FROM courses ORDER BY code")

    def tasks(self):
        return self.query(
            "SELECT t.*, c.code FROM tasks t JOIN courses c ON c.id=t.course_id ORDER BY done, due_date, t.id"
        )

    def assessments(self, course_id):
        return self.query(
            "SELECT * FROM assessments WHERE course_id=? ORDER BY is_final, id", (course_id,)
        )

    def announcements(self, course_id=None):
        sql = "SELECT a.*,c.code FROM announcements a JOIN courses c ON c.id=a.course_id"
        args = ()
        if course_id is not None:
            sql += " WHERE a.course_id=?"
            args = (course_id,)
        return self.query(sql + " ORDER BY published_at DESC,a.id DESC", args)

    def details(self, entity, local_id):
        rows = self.query(
            "SELECT details FROM record_details WHERE entity=? AND local_id=?",
            (entity, local_id),
        )
        return json.loads(rows[0]["details"]) if rows else {}

    @staticmethod
    def _change_value(row):
        result = dict(row)
        result["old"] = json.loads(result.pop("old_values"))
        result["new"] = json.loads(result.pop("new_values"))
        return result

    def change(self, entity, local_id):
        rows = self.query(
            "SELECT * FROM record_changes WHERE entity=? AND local_id=? AND seen=0 ORDER BY id DESC LIMIT 1",
            (entity, local_id),
        )
        return self._change_value(rows[0]) if rows else None

    def mark_seen(self, entity, local_id):
        with self.connection() as db:
            db.execute(
                "UPDATE record_changes SET seen=1 WHERE entity=? AND local_id=?",
                (entity, local_id),
            )

    def pending_changes(self):
        rows = self.query(
            "SELECT * FROM record_changes WHERE seen=0 AND notified=0 ORDER BY id"
        )
        return [self._change_value(row) for row in rows]

    def mark_notified(self, ids):
        with self.connection() as db:
            db.executemany(
                "UPDATE record_changes SET notified=1 WHERE id=?",
                [(row_id,) for row_id in ids],
            )

    def attendance(self, course_id):
        return self.query(
            "SELECT * FROM attendance WHERE course_id=? ORDER BY day DESC, session",
            (course_id,),
        )

    def setting(self, key, default=""):
        rows = self.query("SELECT value FROM settings WHERE key=?", (key,))
        return rows[0]["value"] if rows else default

    def set_language(self, language):
        if language not in ("tr", "en"):
            raise ValidationError("Unsupported language")
        with self.connection() as db:
            db.execute(
                "INSERT OR REPLACE INTO settings(key,value) VALUES('language',?)", (language,)
            )

    def set_setting(self, key, value):
        with self.connection() as db:
            db.execute(
                "INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, str(value))
            )

    def schedule(self):
        return self.query(
            "SELECT s.*,c.code,c.title FROM schedule s JOIN courses c ON c.id=s.course_id ORDER BY weekday,start_time,s.id"
        )

    def save_schedule(self, values, row_id=None):
        from .domain import time_value

        start = time_value(values.get("start_time"))
        end = time_value(values.get("end_time"))
        if start >= end:
            raise ValidationError("Bitiş saati başlangıçtan sonra olmalı.")
        weekday_number = number(values.get("weekday"), "Gün", 0, 6)
        if not weekday_number.is_integer():
            raise ValidationError("Gün tam sayı olmalı.")
        weekday = int(weekday_number)
        course_id = int(values["course_id"])
        args = (course_id, weekday, start, end, str(values.get("room", ""))[:80])
        with self.connection() as db:
            overlap = db.execute(
                "SELECT id FROM schedule WHERE weekday=? AND start_time<? AND end_time>? AND id!=?",
                (weekday, end, start, row_id or -1),
            ).fetchone()
            if overlap:
                raise ValidationError(
                    "Bu saatlerde başka bir ders var. Saatleri kontrol edin."
                )
            if row_id is None:
                return db.execute(
                    "INSERT INTO schedule(course_id,weekday,start_time,end_time,room) VALUES(?,?,?,?,?)",
                    args,
                ).lastrowid
            db.execute(
                "UPDATE schedule SET course_id=?,weekday=?,start_time=?,end_time=?,room=? WHERE id=?",
                (*args, row_id),
            )
        return row_id

    def save_course(self, values, row_id=None, language="tr"):
        code = text(values.get("code"), "Ders kodu", 30).upper()
        title = text(values.get("title"), "Ders adı", 120)
        instructor = str(values.get("instructor", "")).strip()[:100]
        args = (
            code,
            title,
            instructor,
            number(values.get("credits", 3), "Kredi", 0, 30),
            number(values.get("target", 60), "Hedef"),
            number(values.get("final_floor", 0), "Final alt sınırı"),
            number(values.get("attendance_min", 70), "Devam eşiği"),
        )
        try:
            with self.connection() as db:
                if row_id is None:
                    row_id = db.execute(
                        "INSERT INTO courses(code,title,instructor,credits,target,final_floor,attendance_min) VALUES(?,?,?,?,?,?,?)",
                        args,
                    ).lastrowid
                    db.executemany(
                        "INSERT INTO assessments(course_id,title,weight,score,is_final) VALUES(?,?,?,?,?)",
                        [
                            (row_id, translate(language, "Vize"), 40, None, 0),
                            (row_id, translate(language, "Final"), 60, None, 1),
                        ],
                    )
                else:
                    db.execute(
                        "UPDATE courses SET code=?,title=?,instructor=?,credits=?,target=?,final_floor=?,attendance_min=? WHERE id=?",
                        (*args, row_id),
                    )
            return row_id
        except sqlite3.IntegrityError:
            raise ValidationError("Bu ders kodu zaten var. Farklı bir kod girin.") from None

    def save_task(self, values, row_id=None):
        if values.get("kind", "Ödev") not in ("Ödev", "Sınav", "Proje", "Diğer"):
            raise ValidationError("Geçerli bir görev türü seçin.")
        if values.get("priority", "normal") not in ("normal", "high"):
            raise ValidationError("Geçerli bir öncelik seçin.")
        args = (
            int(values["course_id"]),
            text(values.get("title"), "Başlık"),
            iso_date(values.get("due_date")),
            values.get("kind", "Ödev"),
            values.get("priority", "normal"),
            int(bool(values.get("done", False))),
            str(values.get("notes", ""))[:2000],
        )
        with self.connection() as db:
            if row_id is None:
                return db.execute(
                    "INSERT INTO tasks(course_id,title,due_date,kind,priority,done,notes) VALUES(?,?,?,?,?,?,?)",
                    args,
                ).lastrowid
            db.execute(
                "UPDATE tasks SET course_id=?,title=?,due_date=?,kind=?,priority=?,done=?,notes=? WHERE id=?",
                (*args, row_id),
            )
        return row_id

    def toggle_task(self, row_id, done):
        with self.connection() as db:
            db.execute("UPDATE tasks SET done=? WHERE id=?", (int(bool(done)), row_id))

    def save_assessment(self, course_id, values, row_id=None):
        args = (
            text(values.get("title"), "Değerlendirme adı", 80),
            number(values.get("weight"), "Ağırlık", 0.01, 100),
            None if values.get("score") in (None, "") else number(values["score"], "Not"),
            int(bool(values.get("is_final", False))),
        )
        with self.connection() as db:
            if args[3]:
                other = db.execute(
                    "SELECT id FROM assessments WHERE course_id=? AND is_final=1 AND id!=?",
                    (course_id, row_id or -1),
                ).fetchone()
                if other:
                    raise ValidationError(
                        "Bir final zaten var. Önce mevcut finalin işaretini kaldırın."
                    )
            if row_id is None:
                return db.execute(
                    "INSERT INTO assessments(title,weight,score,is_final,course_id) VALUES(?,?,?,?,?)",
                    (*args, course_id),
                ).lastrowid
            db.execute(
                "UPDATE assessments SET title=?,weight=?,score=?,is_final=? WHERE id=? AND course_id=?",
                (*args, row_id, course_id),
            )
        return row_id

    def save_attendance(self, course_id, values, row_id=None):
        if values.get("status") not in ("present", "absent", "excused", "cancelled"):
            raise ValidationError("Geçerli bir devam durumu seçin.")
        args = (
            iso_date(values.get("day")),
            text(values.get("session"), "Oturum", 60),
            values["status"],
        )
        try:
            with self.connection() as db:
                if row_id is None:
                    return db.execute(
                        "INSERT INTO attendance(day,session,status,course_id) VALUES(?,?,?,?)",
                        (*args, course_id),
                    ).lastrowid
                db.execute(
                    "UPDATE attendance SET day=?,session=?,status=? WHERE id=? AND course_id=?",
                    (*args, row_id, course_id),
                )
            return row_id
        except sqlite3.IntegrityError:
            raise ValidationError(
                "Bu ders, tarih ve oturum için zaten kayıt var. Mevcut kaydı düzenleyin."
            ) from None

    def delete(self, table, row_id):
        if table not in {"courses", "tasks", "assessments", "attendance", "schedule"}:
            raise ValidationError("Geçersiz kayıt türü.")
        with self.connection() as db:
            if table == "courses":
                for child in ("tasks", "assessments", "schedule"):
                    db.execute(
                        f"DELETE FROM imported_records WHERE entity=? AND local_id IN (SELECT id FROM {child} WHERE course_id=?)",
                        (child, row_id),
                    )
            db.execute(
                "DELETE FROM imported_records WHERE entity=? AND local_id=?", (table, row_id)
            )
            db.execute(f"DELETE FROM {table} WHERE id=?", (row_id,))

    def clear(self):
        """Keep initialization marker so a deliberately empty app stays empty."""
        with self.connection() as db:
            db.execute("DELETE FROM imported_records")
            db.execute("DELETE FROM import_runs")
            db.execute("DELETE FROM courses")
            db.execute("UPDATE settings SET value='0' WHERE key='sample_notice'")
            db.execute("DELETE FROM settings WHERE key='reminder_day'")
            db.execute("DELETE FROM settings WHERE key LIKE 'feed_%'")

    def backup(self):
        target = (
            self.path.parent
            / "backups"
            / f"academic-{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite3"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as source:
            dest = sqlite3.connect(target)
            try:
                source.backup(dest)
            finally:
                dest.close()
        return target

    def backups(self):
        folder = self.path.parent / "backups"
        return sorted(folder.glob("*.sqlite3"), reverse=True) if folder.exists() else []

    def restore(self, path):
        """Önce doğrulanmış yedeği belleğe alır, mevcut veriyi yedekler, sonra değiştirir."""
        source_path = Path(path).resolve()
        allowed = {p.resolve() for p in self.backups()}
        if source_path not in allowed or source_path == self.path.resolve():
            raise ValidationError("Geçerli bir uygulama yedeği seçin.")
        source = sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)
        staged = sqlite3.connect(":memory:")
        try:
            if source.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValidationError("Yedek dosyası bozuk.")
            version = source.execute("PRAGMA user_version").fetchone()[0]
            tables = {
                row[0]
                for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if not 1 <= version <= SCHEMA_VERSION or not {
                "courses",
                "tasks",
                "assessments",
                "attendance",
                "settings",
            }.issubset(tables):
                raise ValidationError("Bu dosya desteklenen bir uygulama yedeği değil.")
            if source.execute("PRAGMA foreign_key_check").fetchone():
                raise ValidationError("Yedekte geçersiz ders bağlantıları var.")
            source.backup(staged)
            safety_copy = self.backup()
            destination = sqlite3.connect(self.path)
            try:
                staged.backup(destination)
            finally:
                destination.close()
        finally:
            source.close()
            staged.close()
        Repository(self.path, seed=False)
        return safety_copy

    @staticmethod
    def _seed(db):
        today = date.today()
        courses = [
            (
                "DEMO-CS101",
                "Python ile Programlama",
                "Kurgusal Öğretim Üyesi A",
                4,
                65,
                40,
                70,
            ),
            ("DEMO-MAT102", "Ayrık Matematik", "Kurgusal Öğretim Üyesi B", 3, 60, 0, 70),
            ("DEMO-CS203", "Veritabanı Sistemleri", "Kurgusal Öğretim Üyesi C", 3, 70, 40, 75),
            ("DEMO-ENG101", "Akademik İngilizce", "Kurgusal Öğretim Üyesi D", 2, 60, 0, 70),
        ]
        for i, course in enumerate(courses, 1):
            db.execute(
                "INSERT INTO courses(id,code,title,instructor,credits,target,final_floor,attendance_min) VALUES(?,?,?,?,?,?,?,?)",
                (i, *course),
            )
            db.executemany(
                "INSERT INTO assessments(course_id,title,weight,score,is_final) VALUES(?,?,?,?,?)",
                [(i, "Vize", 40, [72, 35, 58, None][i - 1], 0), (i, "Final", 60, None, 1)],
            )
            for offset in range(1, 6):
                status = "absent" if (i == 2 and offset <= 2) else "present"
                db.execute(
                    "INSERT INTO attendance(course_id,day,session,status) VALUES(?,?,?,?)",
                    (i, (today - timedelta(days=offset * 7)).isoformat(), "Ders 1", status),
                )
        tasks = [
            (
                1,
                "Python mini proje",
                2,
                "Proje",
                "high",
                0,
                "Kurgusal örnek: kişisel harcama takipçisi.",
            ),
            (
                2,
                "Mantık çalışma soruları",
                -1,
                "Ödev",
                "high",
                0,
                "Kurgusal örnek teslim tarihi.",
            ),
            (
                3,
                "ER diyagramı taslağı",
                5,
                "Proje",
                "normal",
                0,
                "Kurgusal kütüphane veritabanı.",
            ),
            (4, "Kısa sunum hazırlığı", 9, "Ödev", "normal", 0, "Kurgusal örnek."),
            (
                1,
                "Fonksiyon alıştırmaları",
                -3,
                "Ödev",
                "normal",
                1,
                "Tamamlanmış örnek görev.",
            ),
            (2, "Deneme sınavı", 14, "Sınav", "normal", 0, "Resmî sınav değildir."),
        ]
        db.executemany(
            "INSERT INTO tasks(course_id,title,due_date,kind,priority,done,notes) VALUES(?,?,?,?,?,?,?)",
            [
                (c, t, (today + timedelta(days=d)).isoformat(), k, p, done, n)
                for c, t, d, k, p, done, n in tasks
            ],
        )
        db.executemany(
            "INSERT INTO schedule(course_id,weekday,start_time,end_time,room) VALUES(?,?,?,?,?)",
            [
                (1, 0, "09:00", "10:30", "Örnek A101"),
                (2, 1, "10:00", "11:30", "Örnek B102"),
                (3, 2, "13:00", "14:30", "Örnek C103"),
                (4, 4, "11:00", "12:00", "Örnek D104"),
            ],
        )
