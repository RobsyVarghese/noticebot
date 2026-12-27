import sqlite3

c = sqlite3.connect("noticebot.db")
c.execute("PRAGMA foreign_keys=ON")
c.execute("DELETE FROM notices WHERE title LIKE '%BERCHMANS AWARD%'")
c.commit()
print("deleted, now run: python run.py scan")