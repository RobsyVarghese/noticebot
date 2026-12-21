# NoticeBot

AI-powered notice monitoring, summarisation and deadline reminders with Telegram broadcast.
St. Berchmans College (Autonomous), Dept. of Computer Science, Software Development Lab 2026-27.
Student: Robsy Varghese (12412808). Guide: Aswathy Manoharan.

## How it works

```
college / MG University pages
        |  scraper.py  (requests + BeautifulSoup, content-hash change detection)
        v
documents.py (pdfplumber, Tesseract OCR for scans)  ->  ai.py (Gemini: EN + ML summary, audience, deadlines)
        v
db.py (notices, deadlines, students, deliveries, admins)
        |--> broadcast.py  -> Telegram: only students whose programme + semester match, once per version
        |--> broadcast.send_due_reminders -> 3 days and 1 day before each deadline
        '--> api.py (Flask) <-- dashboard/ (React admin)
Telegram bot: telegram_bot.py + bot_logic.py  (/start /deadlines /search /stop, free-text questions)
```

| Plan module | Code | Plan sprint |
|---|---|---|
| 1 Scraper and change detector | `noticebot/scraper.py`, `pipeline.py` | 1, 3 |
| 2 Document reader | `noticebot/documents.py` | 2 |
| 3 AI processor | `noticebot/ai.py` | 1, 2, 3 |
| 4 Telegram bot | `telegram_bot.py`, `bot_logic.py`, `broadcast.py` | 1 to 4 |
| 5 Reminder engine | `broadcast.send_due_reminders`, `scheduler.py` | 3 |
| 6 Admin dashboard | `api.py`, `dashboard/` | 4 |
| 7 Testing and deployment | `tests/`, `eval/evaluate.py` | 5, 6 |

## Setup

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
sudo apt install tesseract-ocr tesseract-ocr-mal      # OCR (add language packs you need)
cp .env.example .env                                   # fill in the token and API key
cp sources.example.json sources.json                   # fill in the real notice-page URLs + CSS selectors
pytest                                                 # 18 tests, no network or keys needed
python run.py create-admin you@example.com
python run.py scan                                     # one scan, prints counts
python run.py serve                                    # scheduler + bot + API
```

Dashboard: `cd dashboard && npm install && npm run dev` (proxies `/api` to Flask on port 5000).

Get the bot token from @BotFather on Telegram and the Gemini key from Google AI Studio.

## Things you must fill in

1. `sources.json`: open each notice page in Chrome, right-click a notice link > Inspect, and write a CSS
   selector that matches all notice links (for example `div.notice-list a`).
2. `noticebot/config.py`: the real `PROGRAMMES` list for the college.
3. `ADMIN_CHAT_ID` in `.env`: your own Telegram chat id, so scraper failures are sent to you.
4. `data/test_set/`: 50+ real notices as `.txt` plus `labels.json` (see `eval/evaluate.py` for the format);
   mark about 20 as `"split": "tune"` and the rest `"test"`.

## Evaluation (Sprint 5)

`python eval/evaluate.py --split test` prints deadline accuracy (target 90%+), audience accuracy and
latency, and saves summaries to `eval/results.json` for the 1 to 5 reviewer ratings.

## Deployment

One always-on host running `python run.py serve` (Render, Railway, a VM). Set the `.env` values as
environment variables there. SQLite is for local development; for the cloud, implement a
`FirestoreRepository` with the same methods as `db.Repository` (the plan's Firestore collections map
one-to-one to its five tables) and swap it in `run.py`. Use `gunicorn` or keep the built-in server
for a small pilot; build the dashboard with `npm run build` and serve `dashboard/dist`.

## Security notes

Keys and the bot token live only in `.env`/environment. Only chat id, programme and semester are stored
for students, and `/stop` deletes them. Dashboard login uses hashed passwords and a signed session
cookie. Set a long random `SECRET_KEY` in production.
