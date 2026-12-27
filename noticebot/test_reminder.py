"""Adds a fake notice with a deadline in 2 days, then sends the reminder to you."""
from datetime import date, timedelta

from noticebot import broadcast, config
from noticebot.db import Repository
from noticebot.telegram_api import make_sender

repo = Repository(config.DB_PATH)
send = make_sender()

due = (date.today() + timedelta(days=2)).isoformat()
nid, _ = repo.upsert_notice("manual", "TEST: Exam fee last date", "manual:test1", "hash-test1")
repo.set_ai_result(nid, "Pay the exam fee before the last date.",
                   "പരീക്ഷാ ഫീസ് അവസാന തീയതിക്കു മുമ്പ് അടയ്ക്കുക.",
                   "ALL", "ALL", [{"description": "Last date for exam fee", "due_date": due}])
print("test notice saved, deadline", due)

broadcast.broadcast_notice(repo, send, nid)
count = broadcast.send_due_reminders(repo, send, config.REMINDER_OFFSETS_DAYS)
print("reminders sent:", count)