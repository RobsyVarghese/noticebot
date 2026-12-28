"""Telegram command logic, independent of the telegram library so it is unit-testable."""
from datetime import date

from . import ai, config

WELCOME = ("Welcome to NoticeBot! I send you college notices that apply to you, "
           "with English and Malayalam summaries, and remind you before deadlines.\n\n"
           "First choose your programme.")


def _when(due_iso):
    d = date.fromisoformat(due_iso)
    n = (d - date.today()).days
    label = "today" if n == 0 else "tomorrow" if n == 1 else f"in {n} days"
    return f"{d.day} {d.strftime('%b %Y')} ({label})"


def deadlines_text(repo, chat_id):
    s = repo.get_student(chat_id)
    if not s:
        return "Please register first with /start."
    rows = repo.upcoming_deadlines(s["programme"], s["semester"])
    if not rows:
        return "No upcoming deadlines for you right now."
    blocks = [f"\U0001F4C5 {_when(r['due_date'])}\n{r['description']}\nNotice: {r['title']}"
              for r in rows[:15]]
    return "Upcoming deadlines (soonest first):\n\n" + "\n\n".join(blocks)


def search_text(repo, query):
    if not query.strip():
        return "Usage: /search <words>, for example /search exam timetable"
    hits = repo.search_notices(query, limit=5)
    if not hits:
        return "No earlier notices matched that."
    return "\n\n".join(f"{n['title']}\n{(n['summary_en'] or '')[:200]}\n{n['url']}" for n in hits)


def question_text(repo, llm, question):
    """Answer a free-text question from stored notices, with the original notice link."""
    hits = repo.search_notices(question, limit=5)
    if not hits:
        return "I could not find a notice about that. Try /search with other words."
    res = ai.answer_question(llm, question, hits)
    used = next((n for n in hits if n["notice_id"] == res["notice_id"]), hits[0] if not res["answer"] else None)
    reply = res["answer"] or "I could not find the answer in the notices."
    if used and not used["url"].startswith("manual:"):
        reply += f"\n\nOriginal notice: {used['url']}"
    return reply


def programme_keyboard():
    return [(p, f"prog:{i}") for i, p in enumerate(config.PROGRAMMES)]


def semester_keyboard(prog_index):
    return [(f"Semester {s}", f"sem:{prog_index}:{s}") for s in config.SEMESTERS]


def register_from_callback(repo, chat_id, data):
    """Handle 'sem:<prog_index>:<semester>'. Returns confirmation text."""
    _, idx, sem = data.split(":")
    programme = config.PROGRAMMES[int(idx)]
    repo.upsert_student(chat_id, programme, sem)
    return f"Registered: {programme}, semester {sem}. You will receive matching notices here."