"""Entry point.

  python run.py serve                 scheduler + Telegram bot + API (production)
  python run.py api                   API only (dashboard development)
  python run.py scan                  run one scan now and print the result
  python run.py create-admin EMAIL    create a dashboard login (prompts for password)
"""
import getpass
import logging
import sys
import threading

from werkzeug.security import generate_password_hash

from noticebot import config, pipeline
from noticebot.ai import Gemini
from noticebot.api import create_app
from noticebot.db import Repository
from noticebot.telegram_api import make_sender

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "serve"
    repo = Repository(config.DB_PATH)
    llm, send = Gemini(), make_sender()

    if cmd == "create-admin":
        email = argv[2]
        repo.create_admin(email, generate_password_hash(getpass.getpass("Password: ")))
        print("Admin created:", email)
    elif cmd == "scan":
        print(pipeline.scan_all(repo, llm, send, config.load_sources(),
                                alert=lambda t: print("ALERT:", t)))
    elif cmd == "api":
        create_app(repo, llm, send).run(port=config.PORT, debug=True)
    elif cmd == "serve":
        from noticebot.scheduler import start_scheduler
        from noticebot.telegram_bot import build_application
        start_scheduler(repo, llm, send)
        api = create_app(repo, llm, send)
        threading.Thread(target=lambda: api.run(host="0.0.0.0", port=config.PORT),
                         daemon=True).start()
        build_application(repo, llm).run_polling()   # blocks; needs the main thread
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
