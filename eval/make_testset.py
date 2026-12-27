"""Build the labelled test set for the accuracy evaluation.

  python eval/make_testset.py collect     download notice texts + make DRAFT labels with Gemini
  python eval/make_testset.py review      check every draft yourself (Enter = correct)
  python eval/make_testset.py stats       how many are checked

Labels in labels.json are only trusted after YOU have checked them in `review`.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from noticebot import ai, config, scraper  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data" / "test_set"
LABELS = DATA / "labels.json"
# extra listing pages (older notices) so that we reach 50+ notices
EXTRA_PAGES = ["https://www.mgu.ac.in/exam-category/exam-notifications/list/%d/" % n for n in (2, 3)]


def load():
    if not LABELS.exists():
        return []
    items = json.loads(LABELS.read_text(encoding="utf-8"))
    return [i for i in items if not i["title"].startswith("EXAMPLE")]


def save(items):
    LABELS.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


def collect(target=60, http=scraper.fetch, llm=None):
    llm = llm or ai.Gemini()
    items = load()
    known = {i.get("url") for i in items}
    sources = list(config.load_sources())
    mg = next((s for s in sources if "mgu.ac.in" in s["listing_url"]), None)
    if mg:
        sources += [dict(mg, name="MG University extra", listing_url=u) for u in EXTRA_PAGES]
    for src in sources:
        try:
            found = scraper.fetch_listing(src, http)
        except Exception as exc:
            print("  skipped", src["listing_url"], "-", exc)
            continue
        print(f"{src['name']}: {len(found)} notices on {src['listing_url']}")
        for it in found:
            if len(items) >= target:
                break
            if it["url"] in known:
                continue
            try:
                text = scraper.get_notice_text(it["url"], http)
                if len(text) < 40:
                    print("  too little text, skipped:", it["title"][:50])
                    continue
                pred = ai.process_notice(llm, it["title"], text)
            except Exception as exc:
                print("  failed:", it["title"][:50], "-", exc)
                continue
            nid = f"n{len(items) + 1:02d}"
            (DATA / f"{nid}.txt").write_text(text, encoding="utf-8")
            items.append({"id": nid, "title": it["title"], "url": it["url"], "text_file": f"{nid}.txt",
                          "split": "tune" if len(items) % 5 < 2 else "test",
                          "deadlines": sorted(d["due_date"] for d in pred["deadlines"]),
                          "programme": pred["programme"], "semester": pred["semester"],
                          "checked": False})
            known.add(it["url"])
            save(items)
            print(f"  saved {nid}: {it['title'][:60]}")
    print(f"done: {len(items)} notices in labels.json. Next: python eval/make_testset.py review")


def ask(prompt, current):
    raw = input(f"{prompt} [{current}] (Enter = keep): ").strip()
    return raw or current


def review():
    items = load()
    todo = [i for i in items if not i.get("checked")]
    print(f"{len(todo)} notices to check. Type q at any prompt to stop (progress is saved).")
    valid_prog = config.PROGRAMMES + ["ALL", "OTHER"]
    valid_sem = config.SEMESTERS + ["ALL"]
    for n, item in enumerate(todo, 1):
        text = (DATA / item["text_file"]).read_text(encoding="utf-8")
        print("\n" + "=" * 70)
        print(f"[{n}/{len(todo)}] {item['id']}  {item['title']}\n{item.get('url', '')}\n")
        print(text[:1200])
        print("-" * 70)
        print("Gemini's draft ->  deadlines:", item["deadlines"] or "none",
              "| programme:", item["programme"], "| semester:", item["semester"])
        answer = input("Is the draft CORRECT? Enter = yes, n = fix it, q = stop: ").strip().lower()
        if answer == "q":
            break
        if answer == "n":
            d = ask("Deadlines as YYYY-MM-DD separated by commas, or none",
                    ",".join(item["deadlines"]) or "none")
            item["deadlines"] = [] if d.lower() == "none" else sorted(x.strip() for x in d.split(","))
            item["programme"] = _choice("Programme", item["programme"], valid_prog)
            item["semester"] = _choice("Semester", item["semester"], valid_sem)
        item["checked"] = True
        save(items)
    print("\nSaved.", sum(1 for i in items if i.get("checked")), "of", len(items), "checked.")


def _choice(label, current, valid):
    while True:
        v = ask(f"{label} (one of {valid})", current)
        if v in valid:
            return v
        print("  not valid, try again")


def stats():
    items = load()
    checked = [i for i in items if i.get("checked")]
    print(f"{len(items)} notices, {len(checked)} checked "
          f"(tune {sum(i['split']=='tune' for i in checked)}, test {sum(i['split']=='test' for i in checked)})")


def uncheck():
    items = load()
    for i in items:
        i["checked"] = False
    save(items)
    print("all", len(items), "notices set back to unchecked")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"collect": collect, "review": review, "stats": stats, "uncheck": uncheck}.get(cmd, lambda: print(__doc__))()