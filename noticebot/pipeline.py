"""Glue: scan sources -> extract text -> AI -> store -> broadcast."""
import logging

from . import ai, broadcast, scraper

log = logging.getLogger(__name__)


def ingest(repo, llm, send, source, title, url, text, published_on=None, do_broadcast=True):
    """Process one notice. Returns 'new' | 'edited' | 'unchanged' | 'retried'."""
    h = scraper.content_hash(text)
    notice_id, change = repo.upsert_notice(source, title, url, h, published_on)
    if change == "unchanged":
        if repo.get_notice(notice_id)["status"] != "pending":
            return "unchanged"
        change = "retried"          # earlier AI call failed; try again
    result = ai.process_notice(llm, title, text)
    repo.set_ai_result(notice_id, **result)
    if do_broadcast:
        broadcast.broadcast_notice(repo, send, notice_id)
    return change


def scan_source(repo, llm, send, source, http=scraper.fetch, alert=None):
    """Scan one source. Failures are counted and reported to the admin via `alert(text)`."""
    stats = {"new": 0, "edited": 0, "unchanged": 0, "retried": 0, "errors": 0}
    try:
        items = scraper.fetch_listing(source, http)
    except Exception as exc:
        log.exception("listing failed for %s", source["name"])
        if alert:
            alert(f"NoticeBot: could not scrape {source['name']} ({source['listing_url']}): {exc}")
        stats["errors"] += 1
        return stats
    if not items and alert:
        alert(f"NoticeBot: {source['name']} returned 0 notices - the page layout may have changed.")
    for item in items:
        try:
            text = scraper.get_notice_text(item["url"], http)
            stats[ingest(repo, llm, send, source["name"], item["title"], item["url"], text)] += 1
        except Exception as exc:
            stats["errors"] += 1
            log.exception("failed to process %s", item["url"])
            if alert:
                alert(f"NoticeBot: failed to process '{item['title']}' ({item['url']}): {exc}")
    return stats


def scan_all(repo, llm, send, sources, http=scraper.fetch, alert=None):
    return {s["name"]: scan_source(repo, llm, send, s, http, alert) for s in sources}
