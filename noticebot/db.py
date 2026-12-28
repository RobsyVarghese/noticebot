"""SQLite repository implementing the five tables from the project plan:
notices, deadlines, students, deliveries, admins.

Firestore is the production target; keep this class's public methods as the
interface and write a FirestoreRepository with the same methods when deploying."""
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS notices (
    notice_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    source       TEXT,
    title        TEXT,
    url          TEXT UNIQUE,
    content_hash TEXT,
    published_on TEXT,
    summary_en   TEXT,
    summary_ml   TEXT,
    programme    TEXT DEFAULT 'ALL',
    semester     TEXT DEFAULT 'ALL',
    status       TEXT DEFAULT 'pending',   -- pending | active | withdrawn
    version      INTEGER DEFAULT 1,
    created_at   TEXT
);
CREATE TABLE IF NOT EXISTS deadlines (
    deadline_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    notice_id      INTEGER NOT NULL REFERENCES notices(notice_id) ON DELETE CASCADE,
    description    TEXT,
    due_date       TEXT,                    -- ISO date
    reminders_sent TEXT DEFAULT '[]'        -- JSON list of day-offsets already sent
);
CREATE TABLE IF NOT EXISTS students (
    chat_id       INTEGER PRIMARY KEY,
    programme     TEXT,
    semester      TEXT,
    subscribed_on TEXT,
    language      TEXT DEFAULT 'both'       -- en | ml | both
);
CREATE TABLE IF NOT EXISTS feedback (
    feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
    notice_id   INTEGER NOT NULL REFERENCES notices(notice_id) ON DELETE CASCADE,
    chat_id     INTEGER NOT NULL,
    rating      INTEGER NOT NULL,           -- 1 = helpful, -1 = not helpful
    created_at  TEXT,
    UNIQUE(notice_id, chat_id)
);
CREATE TABLE IF NOT EXISTS deliveries (
    delivery_id INTEGER PRIMARY KEY AUTOINCREMENT,
    notice_id   INTEGER NOT NULL REFERENCES notices(notice_id) ON DELETE CASCADE,
    chat_id     INTEGER NOT NULL,
    version     INTEGER DEFAULT 1,
    sent_at     TEXT,
    status      TEXT                        -- sent | failed
);
CREATE TABLE IF NOT EXISTS admins (
    admin_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT UNIQUE,
    password_hash TEXT
);
"""

EDITABLE_FIELDS = {"title", "summary_en", "summary_ml", "programme", "semester", "published_on"}
_WORD = re.compile(r"\w+", re.UNICODE)
_STOP = {"the", "a", "an", "of", "for", "is", "what", "when", "last", "date", "to", "in", "on",
         "and", "or", "me", "my", "i", "are", "was", "be", "do", "does", "about", "tell", "when"}


def _now():
    return datetime.now().isoformat(timespec="seconds")


class Repository:
    def __init__(self, path):
        self.path = str(path)
        with self._c() as c:
            c.executescript(SCHEMA)
            cols = {r["name"] for r in c.execute("PRAGMA table_info(students)")}
            if "language" not in cols:      # older database: add the column in place
                c.execute("ALTER TABLE students ADD COLUMN language TEXT DEFAULT 'both'")

    @contextmanager
    def _c(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ---------- notices ----------
    def upsert_notice(self, source, title, url, content_hash, published_on=None):
        """Insert or detect an edit. Returns (notice_id, 'new' | 'edited' | 'unchanged')."""
        with self._c() as c:
            row = c.execute("SELECT * FROM notices WHERE url=?", (url,)).fetchone()
            if row is None:
                cur = c.execute(
                    "INSERT INTO notices(source,title,url,content_hash,published_on,created_at)"
                    " VALUES (?,?,?,?,?,?)",
                    (source, title, url, content_hash, published_on, _now()))
                return cur.lastrowid, "new"
            if row["content_hash"] != content_hash:
                c.execute("UPDATE notices SET title=?, content_hash=?, version=version+1,"
                          " status='pending' WHERE notice_id=?",
                          (title, content_hash, row["notice_id"]))
                return row["notice_id"], "edited"
            return row["notice_id"], "unchanged"

    def set_ai_result(self, notice_id, summary_en, summary_ml, programme, semester, deadlines):
        with self._c() as c:
            c.execute("UPDATE notices SET summary_en=?, summary_ml=?, programme=?, semester=?,"
                      " status='active' WHERE notice_id=?",
                      (summary_en, summary_ml, programme, semester, notice_id))
            self._replace_deadlines(c, notice_id, deadlines)

    @staticmethod
    def _replace_deadlines(c, notice_id, deadlines):
        c.execute("DELETE FROM deadlines WHERE notice_id=?", (notice_id,))
        for d in deadlines:
            c.execute("INSERT INTO deadlines(notice_id,description,due_date) VALUES (?,?,?)",
                      (notice_id, d["description"], d["due_date"]))

    def update_notice(self, notice_id, deadlines=None, **fields):
        fields = {k: v for k, v in fields.items() if k in EDITABLE_FIELDS}
        with self._c() as c:
            if fields:
                sets = ", ".join(f"{k}=?" for k in fields)
                c.execute(f"UPDATE notices SET {sets} WHERE notice_id=?",
                          (*fields.values(), notice_id))
            if deadlines is not None:
                self._replace_deadlines(c, notice_id, deadlines)

    def withdraw_notice(self, notice_id):
        with self._c() as c:
            c.execute("UPDATE notices SET status='withdrawn' WHERE notice_id=?", (notice_id,))

    def get_notice(self, notice_id):
        with self._c() as c:
            row = c.execute("SELECT * FROM notices WHERE notice_id=?", (notice_id,)).fetchone()
            if row is None:
                return None
            n = dict(row)
            n["deadlines"] = [dict(d) for d in c.execute(
                "SELECT deadline_id, description, due_date FROM deadlines WHERE notice_id=?"
                " ORDER BY due_date", (notice_id,))]
            return n

    def list_notices(self, limit=100, include_withdrawn=True):
        q = "SELECT * FROM notices"
        if not include_withdrawn:
            q += " WHERE status!='withdrawn'"
        q += " ORDER BY notice_id DESC LIMIT ?"
        with self._c() as c:
            return [dict(r) for r in c.execute(q, (limit,))]

    def search_notices(self, query, limit=5):
        """Simple keyword scoring over active notices (title, summary, deadline text)."""
        terms = {w.lower() for w in _WORD.findall(query)} - _STOP
        if not terms:
            return []
        scored = []
        with self._c() as c:
            for r in c.execute("SELECT * FROM notices WHERE status='active'"):
                dl = " ".join(d["description"] or "" for d in c.execute(
                    "SELECT description FROM deadlines WHERE notice_id=?", (r["notice_id"],)))
                hay = " ".join(filter(None, [r["title"], r["summary_en"], r["summary_ml"], dl])).lower()
                score = sum(1 for t in terms if t in hay)
                if score:
                    scored.append((score, r["notice_id"]))
        scored.sort(key=lambda x: (-x[0], -x[1]))
        return [self.get_notice(i) for _, i in scored[:limit]]

    # ---------- students ----------
    def upsert_student(self, chat_id, programme, semester):
        with self._c() as c:
            c.execute("INSERT INTO students(chat_id,programme,semester,subscribed_on) VALUES (?,?,?,?)"
                      " ON CONFLICT(chat_id) DO UPDATE SET programme=excluded.programme,"
                      " semester=excluded.semester", (chat_id, programme, semester, _now()))

    def all_students(self):
        with self._c() as c:
            return [dict(r) for r in c.execute("SELECT * FROM students")]

    def set_language(self, chat_id, language):
        if language not in ("en", "ml", "both"):
            raise ValueError("language must be en, ml or both")
        with self._c() as c:
            c.execute("UPDATE students SET language=? WHERE chat_id=?", (language, chat_id))

    def get_student(self, chat_id):
        with self._c() as c:
            r = c.execute("SELECT * FROM students WHERE chat_id=?", (chat_id,)).fetchone()
            return dict(r) if r else None

    def delete_student(self, chat_id):
        with self._c() as c:
            c.execute("DELETE FROM students WHERE chat_id=?", (chat_id,))

    def matching_students(self, programme, semester):
        with self._c() as c:
            return [dict(r) for r in c.execute(
                "SELECT * FROM students WHERE (?='ALL' OR programme=?) AND (?='ALL' OR semester=?)",
                (programme, programme, semester, semester))]

    # ---------- deliveries ----------
    def has_delivery(self, notice_id, chat_id, version):
        with self._c() as c:
            return c.execute("SELECT 1 FROM deliveries WHERE notice_id=? AND chat_id=? AND version=?"
                             " AND status='sent'", (notice_id, chat_id, version)).fetchone() is not None

    def record_delivery(self, notice_id, chat_id, version, status):
        with self._c() as c:
            c.execute("INSERT INTO deliveries(notice_id,chat_id,version,sent_at,status)"
                      " VALUES (?,?,?,?,?)", (notice_id, chat_id, version, _now(), status))

    # ---------- feedback ----------
    def set_feedback(self, notice_id, chat_id, rating):
        """Store a student's rating (1 helpful, -1 not helpful); one per student per notice.
        Returns False if the notice no longer exists."""
        if rating not in (1, -1):
            raise ValueError("rating must be 1 or -1")
        if self.get_notice(notice_id) is None:
            return False
        with self._c() as c:
            c.execute("INSERT INTO feedback(notice_id,chat_id,rating,created_at) VALUES (?,?,?,?)"
                      " ON CONFLICT(notice_id,chat_id) DO UPDATE SET rating=excluded.rating,"
                      " created_at=excluded.created_at", (notice_id, chat_id, rating, _now()))
        return True

    def feedback_summary(self):
        with self._c() as c:
            r = c.execute("SELECT COALESCE(SUM(rating=1),0) up, COALESCE(SUM(rating=-1),0) down"
                          " FROM feedback").fetchone()
        up, down = r["up"], r["down"]
        total = up + down
        return {"up": up, "down": down, "total": total,
                "helpful_pct": round(100 * up / total) if total else 0}

    # ---------- deadlines ----------
    def get_deadline(self, deadline_id):
        with self._c() as c:
            r = c.execute("SELECT d.deadline_id, d.description, d.due_date, n.title, n.url"
                          " FROM deadlines d JOIN notices n ON n.notice_id=d.notice_id"
                          " WHERE d.deadline_id=?", (deadline_id,)).fetchone()
            return dict(r) if r else None

    def upcoming_deadlines(self, programme, semester, today=None):
        today = (today or date.today()).isoformat()
        with self._c() as c:
            rows = c.execute(
                "SELECT d.description, d.due_date, n.title, n.url FROM deadlines d"
                " JOIN notices n ON n.notice_id=d.notice_id"
                " WHERE n.status='active' AND d.due_date>=?"
                " AND (n.programme='ALL' OR n.programme=?) AND (n.semester='ALL' OR n.semester=?)"
                " ORDER BY d.due_date", (today, programme, semester))
            return [dict(r) for r in rows]

    def pending_reminders(self, offsets, today=None):
        """Deadlines that have crossed a reminder threshold not yet sent.
        Returns list of dicts with deadline, notice fields and 'offsets_due'."""
        today = today or date.today()
        out = []
        with self._c() as c:
            rows = c.execute(
                "SELECT d.deadline_id, d.description, d.due_date, d.reminders_sent, n.notice_id,"
                " n.title, n.url, n.programme, n.semester FROM deadlines d"
                " JOIN notices n ON n.notice_id=d.notice_id WHERE n.status='active'"
                " AND d.due_date>=?", (today.isoformat(),))
            for r in rows:
                days_left = (date.fromisoformat(r["due_date"]) - today).days
                sent = json.loads(r["reminders_sent"] or "[]")
                due = [o for o in offsets if days_left <= o and o not in sent]
                if due:
                    item = dict(r)
                    item["days_left"] = days_left
                    item["offsets_due"] = due
                    item["reminders_sent"] = sent
                    out.append(item)
        return out

    def mark_reminders_sent(self, deadline_id, offsets):
        with self._c() as c:
            r = c.execute("SELECT reminders_sent FROM deadlines WHERE deadline_id=?",
                          (deadline_id,)).fetchone()
            sent = sorted(set(json.loads(r["reminders_sent"] or "[]")) | set(offsets))
            c.execute("UPDATE deadlines SET reminders_sent=? WHERE deadline_id=?",
                      (json.dumps(sent), deadline_id))

    # ---------- admins ----------
    def create_admin(self, email, password_hash):
        with self._c() as c:
            c.execute("INSERT INTO admins(email,password_hash) VALUES (?,?)", (email, password_hash))

    def get_admin(self, email):
        with self._c() as c:
            r = c.execute("SELECT * FROM admins WHERE email=?", (email,)).fetchone()
            return dict(r) if r else None

    # ---------- statistics ----------
    def stats(self):
        out = self._stats()
        out["feedback"] = self.feedback_summary()
        return out

    def _stats(self):
        with self._c() as c:
            one = lambda q: c.execute(q).fetchone()[0]
            by_status = {r["status"]: r["n"] for r in c.execute(
                "SELECT status, COUNT(*) n FROM notices GROUP BY status")}
            recent = [dict(r) for r in c.execute(
                "SELECT n.notice_id, n.title, SUM(d.status='sent') sent, SUM(d.status='failed') failed"
                " FROM notices n LEFT JOIN deliveries d ON d.notice_id=n.notice_id"
                " GROUP BY n.notice_id ORDER BY n.notice_id DESC LIMIT 10")]
            return {
                "notices": by_status,
                "students": one("SELECT COUNT(*) FROM students"),
                "deliveries_sent": one("SELECT COUNT(*) FROM deliveries WHERE status='sent'"),
                "deliveries_failed": one("SELECT COUNT(*) FROM deliveries WHERE status='failed'"),
                "recent_notices": recent,
                "feedback": None,     # filled in below
            }
