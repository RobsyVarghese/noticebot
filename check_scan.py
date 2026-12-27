import time
from noticebot import config, scraper, ai
from noticebot.ai import Gemini

source = config.load_sources()[0]
items = scraper.fetch_listing(source)
llm = Gemini()
for item in items:
    print("\n==", item["title"], flush=True)
    t = time.time()
    try:
        text = scraper.get_notice_text(item["url"])
        print("page text: %d characters, %.1fs" % (len(text), time.time() - t), flush=True)
        t = time.time()
        result = ai.process_notice(llm, item["title"], text)
        print("Gemini OK in %.1fs" % (time.time() - t), flush=True)
        print("  audience:", result["programme"], result["semester"])
        print("  deadlines:", result["deadlines"])
        print("  EN:", result["summary_en"][:150])
    except Exception as e:
        print("FAILED after %.1fs:" % (time.time() - t), repr(e)[:300], flush=True)