"""Gemini-backed notice processing. The model is used pre-trained, via its REST API.

`Gemini` is the real client; tests pass any callable `prompt -> str` instead."""
import json
import re
import time
from datetime import date, datetime

import requests

from . import config

COMBINED_PROMPT = """You process official college notices for students.
Today's date is {today}. Return ONLY JSON with exactly these keys:
  "summary_en": 2-3 sentence English summary of what students must know or do,
  "summary_ml": the same summary in natural Malayalam,
  "programme": one of {programmes}, or "ALL" only if the notice clearly applies to students of
               every programme, or "OTHER" if it is for a programme not in that list
               (for example B.Arch, LLB, M.Ed, B.Tech),
  "semester": one of {semesters} or "ALL" if it applies to every semester,
  "deadlines": list of {{"description": short text, "due_date": "YYYY-MM-DD"}} for every
               date by which students must act (fee, registration, submission). Do NOT include exam
               dates, timetable dates, publication dates or event dates. Use [] if none.
Only use information in the notice. If a date has no year, assume the nearest upcoming one.

TITLE: {title}
NOTICE:
{text}
"""

QA_PROMPT = """Answer the student's question using ONLY the notices below. Be brief.
If the notices do not contain the answer, say so. Return ONLY JSON:
{{"answer": "...", "notice_id": <id of the notice you used, or null>}}

QUESTION: {question}

NOTICES:
{notices}
"""


class Gemini:
    def __init__(self, api_key=None, model=None):
        self.api_key = api_key or config.GEMINI_API_KEY
        self.model = model or config.GEMINI_MODEL

    def __call__(self, prompt):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        gen = {"responseMimeType": "application/json", "temperature": 0.1,
               "thinkingConfig": {"thinkingLevel": "low"}}   # low = much faster answers
        body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": gen}
        for attempt in range(4):
            resp = requests.post(url, headers={"x-goog-api-key": self.api_key},
                                 json=body, timeout=90)
            # 429/5xx are usually temporary overload: wait a little and try again
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(3 * (attempt + 1))
                continue
            break
        resp.raise_for_status()
        parts = resp.json()["candidates"][0]["content"]["parts"]
        # newer models may return extra "thought" parts; keep only the answer text
        return "".join(p["text"] for p in parts if p.get("text") and not p.get("thought"))


def parse_json(raw):
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
    return json.loads(raw)


def _iso(value):
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None


def normalise_result(data, programmes=None, semesters=None):
    """Validate model output so bad values never reach the database."""
    programmes = programmes or config.PROGRAMMES
    semesters = semesters or config.SEMESTERS
    raw = data.get("programme")
    # a programme we do not offer (e.g. B.Arch) is "OTHER": stored, searchable, never broadcast
    programme = raw if (raw in programmes or raw == "ALL") else ("OTHER" if raw else "ALL")
    semester = str(data.get("semester")) if str(data.get("semester")) in semesters else "ALL"
    deadlines = []
    for d in data.get("deadlines") or []:
        due = _iso(d.get("due_date"))
        if due and d.get("description"):
            deadlines.append({"description": str(d["description"])[:200], "due_date": due})
    return {
        "summary_en": str(data.get("summary_en", "")).strip(),
        "summary_ml": str(data.get("summary_ml", "")).strip(),
        "programme": programme,
        "semester": semester,
        "deadlines": deadlines,
    }


def process_notice(llm, title, text, today=None, programmes=None, semesters=None):
    prompt = COMBINED_PROMPT.format(
        today=(today or date.today()).isoformat(),
        programmes=json.dumps(programmes or config.PROGRAMMES),
        semesters=json.dumps(semesters or config.SEMESTERS),
        title=title, text=text[:12000])
    return normalise_result(parse_json(llm(prompt)), programmes, semesters)


def answer_question(llm, question, notices):
    blocks = "\n\n".join(
        f"[id={n['notice_id']}] {n['title']}\n{n.get('summary_en') or ''}\nDeadlines: "
        + "; ".join(f"{d['description']} by {d['due_date']}" for d in n.get("deadlines", []))
        for n in notices)
    data = parse_json(llm(QA_PROMPT.format(question=question, notices=blocks)))
    return {"answer": str(data.get("answer", "")).strip(), "notice_id": data.get("notice_id")}