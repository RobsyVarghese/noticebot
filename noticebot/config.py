"""Central configuration. Secrets come from environment variables or a local .env file
(never commit .env)."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env():
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


_load_env()

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")
DB_PATH = os.environ.get("DB_PATH", str(ROOT / "noticebot.db"))
# Telegram chat id that receives scraper-failure alerts (the admin's own chat id).
ADMIN_CHAT_ID = os.environ.get("ADMIN_CHAT_ID", "")
PORT = int(os.environ.get("PORT", "5000"))

SCAN_INTERVAL_MINUTES = 15        # plan: new notices detected within 15 minutes
REMINDER_OFFSETS_DAYS = (3, 1)    # remind 3 days and 1 day before a deadline
TIMEZONE = "Asia/Kolkata"

# Edit to match the programmes your college offers. "ALL" is added automatically
# for notices that apply to everyone.
PROGRAMMES = [
    "BSc Computer Science",
    "BSc Mathematics",
    "BCom",
    "BA English",
    "MSc Computer Science",
    "Microbiology",
    "MCA",
    "Library Science",
]
SEMESTERS = ["1", "2", "3", "4", "5", "6"]


def load_sources():
    """Notice pages to monitor, from sources.json (see sources.example.json)."""
    path = ROOT / "sources.json"
    if not path.exists():
        path = ROOT / "sources.example.json"
    return json.loads(path.read_text(encoding="utf-8"))
