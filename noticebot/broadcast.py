"""Targeted broadcast of notices, deadline reminders and the daily digest."""
from datetime import date

from . import bot_logic


def format_notice(n, lang="both"):
    """lang: 'en' English only, 'ml' Malayalam only, 'both' (default)."""
    head = "Updated notice" if n.get("version", 1) > 1 else "New notice"
    en, ml = n.get("summary_en") or "", n.get("summary_ml") or ""
    if lang == "en":
        body = [en]
    elif lang == "ml":
        body = [ml or en]            # fall back to English if there is no Malayalam text
    else:
        body = [en, "", ml]
    lines = [f"{head}: {n['title']}", ""] + body
    if n.get("deadlines"):
        lines += ["", "Deadlines:"] + [f"- {d['description']}: {d['due_date']}" for d in n["deadlines"]]
    if n.get("url") and not n["url"].startswith("manual:"):
        lines += ["", f"Original notice: {n['url']}"]
    return "\n".join(lines).strip()


def notice_buttons(n):
    """Feedback row plus an 'add to calendar' button for each of the first three deadlines."""
    rows = [[("\U0001F44D Helpful", f"fb:1:{n['notice_id']}"),
             ("\U0001F44E Not helpful", f"fb:-1:{n['notice_id']}")]]
    for d in (n.get("deadlines") or [])[:3]:
        label = f"\U0001F4C5 Add to calendar: {d['due_date']}"
        rows.append([(label, f"cal:{d['deadline_id']}")])
    return rows


def broadcast_notice(repo, send, notice_id):
    """Send a notice to matching students once per version. Returns (sent, failed)."""
    n = repo.get_notice(notice_id)
    if not n or n["status"] != "active":
        return 0, 0
    buttons = notice_buttons(n)
    sent = failed = 0
    for s in repo.matching_students(n["programme"], n["semester"]):
        if repo.has_delivery(notice_id, s["chat_id"], n["version"]):
            continue
        ok = send(s["chat_id"], format_notice(n, s.get("language") or "both"), buttons=buttons)
        repo.record_delivery(notice_id, s["chat_id"], n["version"], "sent" if ok else "failed")
        sent += ok
        failed += (not ok)
    return sent, failed


def send_due_reminders(repo, send, offsets, today=None):
    """Send reminders for deadlines that crossed a threshold. Returns number of messages sent."""
    today = today or date.today()
    count = 0
    for r in repo.pending_reminders(offsets, today):
        when = "today" if r["days_left"] == 0 else f"in {r['days_left']} day(s) ({r['due_date']})"
        text = (f"Reminder: {r['description']} is due {when}.\n"
                f"Notice: {r['title']}\n{r['url'] if not r['url'].startswith('manual:') else ''}").strip()
        buttons = [[("\U0001F4C5 Add to calendar", f"cal:{r['deadline_id']}")]]
        for s in repo.matching_students(r["programme"], r["semester"]):
            count += bool(send(s["chat_id"], text, buttons=buttons))
        repo.mark_reminders_sent(r["deadline_id"], r["offsets_due"])
    return count


def send_digests(repo, send, today=None, days=7):
    """Morning message to each student listing deadlines in the next `days` days.
    Students with nothing coming up get no message. Returns number sent."""
    today = today or date.today()
    count = 0
    for s in repo.all_students():
        text = bot_logic.digest_text(repo, s, today, days)
        if text:
            count += bool(send(s["chat_id"], text))
    return count
