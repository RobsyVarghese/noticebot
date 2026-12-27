from noticebot import config
from noticebot.db import Repository

repo = Repository(config.DB_PATH)
for n in repo.list_notices():
    if n["url"] == "manual:test1":
        repo.withdraw_notice(n["notice_id"])
        print("withdrawn:", n["title"])