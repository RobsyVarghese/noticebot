from noticebot import config
from noticebot.db import Repository

repo = Repository(config.DB_PATH)
with repo._c() as c:
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("DELETE FROM notices WHERE source IN ('MG University','manual')")
print("MG notices removed")