from datetime import date
from types import SimpleNamespace

from werkzeug.security import generate_password_hash

from noticebot import ai, bot_logic, broadcast, pipeline, scraper
from noticebot.api import create_app
from noticebot.db import Repository

LISTING = '<ul><li><a class="n" href="/notice/1">Exam fee notice</a></li>' \
          '<li><a class="n" href="/files/2.pdf">Timetable</a></li><a href="/x">skip</a></ul>'
BODY_V1 = "<html><body><nav>menu</nav><p>Pay exam fee by 10 January 2099.</p></body></html>"


def fake_http(pages):
    def http(url):
        body = pages[url]
        return SimpleNamespace(text=body, content=body.encode(), headers={"content-type": "text/html"})
    return http


SOURCE = {"name": "College", "listing_url": "https://c.edu/notices", "item_selector": "a.n"}


def test_parse_listing_resolves_links():
    items = scraper.parse_listing(LISTING, "https://c.edu/notices", "a.n")
    assert [i["url"] for i in items] == ["https://c.edu/notice/1", "https://c.edu/files/2.pdf"]


def test_html_to_text_drops_nav():
    assert "menu" not in scraper.html_to_text(BODY_V1)


def test_upsert_detects_new_edited_unchanged(repo):
    nid, ch = repo.upsert_notice("s", "t", "u", "h1")
    assert ch == "new"
    assert repo.upsert_notice("s", "t", "u", "h1") == (nid, "unchanged")
    assert repo.upsert_notice("s", "t", "u", "h2") == (nid, "edited")
    assert repo.get_notice(nid)["version"] == 2


def test_ai_normalise_rejects_bad_values():
    r = ai.normalise_result({"programme": "Made Up", "semester": "99", "summary_en": "x",
                             "deadlines": [{"description": "ok", "due_date": "2026-01-05"},
                                           {"description": "bad", "due_date": "soon"}]})
    assert r["programme"] == "OTHER" and r["semester"] == "ALL"
    assert r["deadlines"] == [{"description": "ok", "due_date": "2026-01-05"}]


def test_ai_parse_json_strips_code_fence():
    assert ai.parse_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_scan_broadcasts_only_to_matching_students_once(repo, llm, send):
    repo.upsert_student(1, "BSc Computer Science", "3")
    repo.upsert_student(2, "BCom", "3")
    repo.upsert_student(3, "BSc Computer Science", "5")
    pages = {SOURCE["listing_url"]: LISTING.replace('<li><a class="n" href="/files/2.pdf">Timetable</a></li>', ""),
             "https://c.edu/notice/1": BODY_V1}
    http = fake_http(pages)
    stats = pipeline.scan_source(repo, llm, send, SOURCE, http)
    assert stats["new"] == 1 and stats["errors"] == 0
    assert [c for c, _ in send.sent] == [1]
    assert "https://c.edu/notice/1" in send.sent[0][1]
    # second scan: nothing changed -> no duplicate alert
    pipeline.scan_source(repo, llm, send, SOURCE, http)
    assert len(send.sent) == 1


def test_edited_notice_is_resent_with_updated_label(repo, llm, send):
    repo.upsert_student(1, "BSc Computer Science", "3")
    url = "https://c.edu/notice/1"
    pipeline.ingest(repo, llm, send, "College", "Fee", url, "text v1")
    pipeline.ingest(repo, llm, send, "College", "Fee", url, "text v2 changed")
    assert len(send.sent) == 2 and send.sent[1][1].startswith("Updated notice")


def test_scrape_failure_alerts_admin(repo, llm, send):
    alerts = []
    def boom(url):
        raise RuntimeError("site down")
    stats = pipeline.scan_source(repo, llm, send, SOURCE, boom, alert=alerts.append)
    assert stats["errors"] == 1 and "site down" in alerts[0]


def test_ai_failure_leaves_notice_pending_then_retries(repo, send):
    calls = {"n": 0}
    good = '{"summary_en":"s","summary_ml":"m","programme":"ALL","semester":"ALL","deadlines":[]}'
    def flaky(prompt):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("quota")
        return good
    try:
        pipeline.ingest(repo, flaky, send, "S", "T", "u1", "body")
    except RuntimeError:
        pass
    assert repo.list_notices()[0]["status"] == "pending"
    assert pipeline.ingest(repo, flaky, send, "S", "T", "u1", "body") == "retried"
    assert repo.list_notices()[0]["status"] == "active"


def test_failed_delivery_is_retried_not_duplicated(repo, llm):
    repo.upsert_student(1, "ALL", "ALL")
    nid, _ = repo.upsert_notice("s", "t", "u", "h")
    repo.set_ai_result(nid, "en", "ml", "ALL", "ALL", [])
    fail, ok = [], []
    broadcast.broadcast_notice(repo, lambda c, t, buttons=None: False, nid)
    assert broadcast.broadcast_notice(repo, lambda c, t, buttons=None: True, nid) == (1, 0)
    assert broadcast.broadcast_notice(repo, lambda c, t, buttons=None: True, nid) == (0, 0)


def test_reminders_fire_once_per_threshold(repo, send):
    repo.upsert_student(1, "ALL", "ALL")
    nid, _ = repo.upsert_notice("s", "Fee", "u", "h")
    repo.set_ai_result(nid, "en", "ml", "ALL", "ALL",
                       [{"description": "Pay fee", "due_date": "2026-01-10"}])
    offsets = (3, 1)
    assert broadcast.send_due_reminders(repo, send, offsets, date(2026, 1, 5)) == 0   # 5 days left
    assert broadcast.send_due_reminders(repo, send, offsets, date(2026, 1, 7)) == 1   # 3 days left
    assert broadcast.send_due_reminders(repo, send, offsets, date(2026, 1, 8)) == 0   # already sent
    assert broadcast.send_due_reminders(repo, send, offsets, date(2026, 1, 9)) == 1   # 1 day left
    assert broadcast.send_due_reminders(repo, send, offsets, date(2026, 1, 11)) == 0  # past due


def test_withdrawn_notice_not_searched_or_reminded(repo, send):
    nid, _ = repo.upsert_notice("s", "Exam fee", "u", "h")
    repo.set_ai_result(nid, "pay exam fee", "", "ALL", "ALL", [{"description": "d", "due_date": "2099-01-01"}])
    assert repo.search_notices("exam fee")
    repo.withdraw_notice(nid)
    assert repo.search_notices("exam fee") == []
    assert repo.upcoming_deadlines("ALL", "ALL") == []


def test_deadlines_command_and_registration(repo):
    assert "register" in bot_logic.deadlines_text(repo, 5).lower()
    msg = bot_logic.register_from_callback(repo, 5, "sem:0:3")
    assert "semester 3" in msg and repo.get_student(5)["semester"] == "3"
    nid, _ = repo.upsert_notice("s", "Fee", "u", "h")
    repo.set_ai_result(nid, "en", "", "ALL", "ALL", [{"description": "Pay fee", "due_date": "2099-01-10"}])
    assert "10 Jan 2099" in bot_logic.deadlines_text(repo, 5)


def test_question_answering_returns_original_link(repo, llm):
    nid, _ = repo.upsert_notice("s", "Exam fee notice", "https://c.edu/notice/1", "h")
    repo.set_ai_result(nid, "Pay the exam fee", "", "ALL", "ALL",
                       [{"description": "Last date for exam fee", "due_date": "2099-01-10"}])
    class QA:
        def __call__(self, prompt):
            return f'{{"answer": "Last date is 10 Jan 2099.", "notice_id": {nid}}}'
    reply = bot_logic.question_text(repo, QA(), "Last date for exam fee?")
    assert "10 Jan 2099" in reply and "https://c.edu/notice/1" in reply
    assert "could not find" in bot_logic.question_text(repo, QA(), "hostel mess menu").lower()


def test_api_requires_login_and_full_flow(repo, llm, send):
    repo.create_admin("a@x.com", generate_password_hash("pw"))
    repo.upsert_student(1, "BSc Computer Science", "3")
    c = create_app(repo, llm, send, secret_key="t").test_client()
    assert c.get("/api/notices").status_code == 401
    assert c.post("/api/login", json={"email": "a@x.com", "password": "bad"}).status_code == 401
    assert c.post("/api/login", json={"email": "a@x.com", "password": "pw"}).status_code == 200

    r = c.post("/api/notices", json={"title": "Fee", "text": "Pay fee by 10 Jan 2099"})
    assert r.status_code == 201
    nid = r.get_json()["notice_id"]
    assert len(send.sent) == 1

    r = c.patch(f"/api/notices/{nid}", json={"summary_en": "Fixed",
                                              "deadlines": [{"description": "x", "due_date": "2099-02-02"}]})
    assert r.get_json()["summary_en"] == "Fixed" and r.get_json()["deadlines"][0]["due_date"] == "2099-02-02"
    assert c.get("/api/stats").get_json()["deliveries_sent"] == 1
    c.post(f"/api/notices/{nid}/withdraw")
    assert c.get(f"/api/notices/{nid}").get_json()["status"] == "withdrawn"
    assert c.post("/api/notices", json={"title": "", "text": ""}).status_code == 400


def test_menu_has_back_buttons_and_example_questions(repo):
    assert any(d == "menu:home" for _, d in bot_logic.programme_keyboard(with_back=True))
    assert not any(d == "menu:home" for _, d in bot_logic.programme_keyboard())
    assert any(d == "menu:change" for _, d in bot_logic.semester_keyboard("0"))   # back to programmes
    assert len(bot_logic.EXAMPLE_QUESTIONS) >= 4
    assert len(bot_logic.questions_keyboard()) == len(bot_logic.EXAMPLE_QUESTIONS) + 1
    assert all(len(d) < 64 for _, d in bot_logic.main_menu_keyboard() + bot_logic.questions_keyboard())


def test_latest_notices_filtered_by_student(repo):
    assert "register" in bot_logic.latest_text(repo, 9).lower()
    bot_logic.register_from_callback(repo, 9, "sem:0:3")          # first configured programme, sem 3
    prog = repo.get_student(9)["programme"]
    a, _ = repo.upsert_notice("s", "For me", "ua", "ha")
    b, _ = repo.upsert_notice("s", "Not for me", "ub", "hb")
    repo.set_ai_result(a, "Mine", "", prog, "ALL", [])
    repo.set_ai_result(b, "Other", "", "OTHER", "ALL", [])
    text = bot_logic.latest_text(repo, 9)
    assert "For me" in text and "Not for me" not in text


# ---------- feedback, language, digest, calendar ----------
def _notice_with_deadline(repo, programme="ALL", due="2099-01-10"):
    nid, _ = repo.upsert_notice("s", "Exam fee", "u" + due, "h" + due)
    repo.set_ai_result(nid, "Pay the exam fee.", "ഫീസ് അടയ്ക്കണം.", programme, "ALL",
                       [{"description": "Last date for fee", "due_date": due}])
    return nid


def test_feedback_one_vote_per_student_and_summary(repo):
    nid = _notice_with_deadline(repo)
    assert repo.set_feedback(nid, 1, 1) and repo.set_feedback(nid, 2, -1)
    assert repo.set_feedback(nid, 2, 1)                 # changing a vote replaces it
    assert repo.feedback_summary() == {"up": 2, "down": 0, "total": 2, "helpful_pct": 100}
    assert repo.set_feedback(9999, 1, 1) is False       # unknown notice
    assert repo.stats()["feedback"]["up"] == 2


def test_language_choice_controls_broadcast_text(repo, send):
    for chat, lang in ((1, "en"), (2, "ml"), (3, "both")):
        repo.upsert_student(chat, "BSc Computer Science", "3")
        repo.set_language(chat, lang)
    nid = _notice_with_deadline(repo)
    broadcast.broadcast_notice(repo, send, nid)
    text = dict(send.sent)
    assert "Pay the exam fee." in text[1] and "ഫീസ്" not in text[1]
    assert "ഫീസ്" in text[2] and "Pay the exam fee." not in text[2]
    assert "Pay the exam fee." in text[3] and "ഫീസ്" in text[3]


def test_old_database_gets_language_column(tmp_path):
    import sqlite3
    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE students (chat_id INTEGER PRIMARY KEY, programme TEXT, semester TEXT,"
                 " subscribed_on TEXT)")
    conn.execute("INSERT INTO students VALUES (7,'BCom','1','2026-01-01')")
    conn.commit(); conn.close()
    r = Repository(db)                                  # migrates in place
    assert r.get_student(7)["language"] == "both"
    r.set_language(7, "ml")
    assert r.get_student(7)["language"] == "ml"


def test_notice_buttons_have_feedback_and_calendar(repo, send):
    repo.upsert_student(1, "BSc Computer Science", "3")
    nid = _notice_with_deadline(repo)
    broadcast.broadcast_notice(repo, send, nid)
    rows = send.buttons[0]
    data = [d for row in rows for _, d in row]
    assert f"fb:1:{nid}" in data and f"fb:-1:{nid}" in data
    assert any(d.startswith("cal:") for d in data)
    assert all(len(d) < 64 for d in data)


def test_calendar_file_for_a_deadline(repo):
    nid = _notice_with_deadline(repo, due="2099-01-10")
    dl = repo.get_notice(nid)["deadlines"][0]
    row = repo.get_deadline(dl["deadline_id"])
    ics = bot_logic.deadline_ics(row)
    assert ics.startswith("BEGIN:VCALENDAR") and ics.rstrip().endswith("END:VCALENDAR")
    assert "DTSTART;VALUE=DATE:20990110" in ics and "DTEND;VALUE=DATE:20990111" in ics
    assert "SUMMARY:Last date for fee" in ics and "\r\n" in ics


def test_daily_digest_only_for_deadlines_this_week(repo, send):
    repo.upsert_student(1, "BSc Computer Science", "3")
    repo.upsert_student(2, "BCom", "1")
    _notice_with_deadline(repo, programme="BSc Computer Science", due="2099-01-10")
    soon = date(2099, 1, 5)          # deadline is 5 days away
    assert broadcast.send_digests(repo, send, today=soon) == 1     # only the BSc CS student
    assert send.sent[0][0] == 1 and "10 Jan 2099" in send.sent[0][1]
    send.sent.clear()
    assert broadcast.send_digests(repo, send, today=date(2098, 12, 1)) == 0   # too early
