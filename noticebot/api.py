"""Flask API for the admin dashboard (login, upload, correct, withdraw, statistics)."""
from functools import wraps

from flask import Flask, jsonify, request, session
from werkzeug.security import check_password_hash

from . import broadcast, config, documents, pipeline, scraper


def create_app(repo, llm, send, secret_key=None):
    app = Flask(__name__)
    app.secret_key = secret_key or config.SECRET_KEY
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

    def admin_only(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if not session.get("admin"):
                return jsonify(error="login required"), 401
            return fn(*a, **kw)
        return wrapper

    @app.get("/api/health")
    def health():
        return jsonify(ok=True)

    @app.post("/api/login")
    def login():
        body = request.get_json(silent=True) or {}
        admin = repo.get_admin(body.get("email", ""))
        if not admin or not check_password_hash(admin["password_hash"], body.get("password", "")):
            return jsonify(error="invalid credentials"), 401
        session["admin"] = admin["email"]
        return jsonify(email=admin["email"])

    @app.post("/api/logout")
    def logout():
        session.clear()
        return jsonify(ok=True)

    @app.get("/api/me")
    @admin_only
    def me():
        return jsonify(email=session["admin"])

    @app.get("/api/notices")
    @admin_only
    def notices():
        return jsonify(repo.list_notices())

    @app.get("/api/notices/<int:nid>")
    @admin_only
    def notice(nid):
        n = repo.get_notice(nid)
        return (jsonify(n), 200) if n else (jsonify(error="not found"), 404)

    @app.post("/api/notices")
    @admin_only
    def upload():
        """Manual upload: JSON {title, text} or multipart with title + file (PDF/txt)."""
        title = (request.form.get("title") or (request.get_json(silent=True) or {}).get("title") or "").strip()
        if request.files.get("file"):
            data = request.files["file"].read()
            name = request.files["file"].filename.lower()
            text = documents.extract_pdf_text(data) if name.endswith(".pdf") else data.decode("utf-8", "ignore")
        else:
            text = ((request.get_json(silent=True) or {}).get("text") or "").strip()
        if not title or not text:
            return jsonify(error="title and text (or file) are required"), 400
        url = "manual:" + scraper.content_hash(title + text)[:16]
        try:
            result = pipeline.ingest(repo, llm, send, "manual", title, url, text)
        except Exception as exc:
            return jsonify(error=f"AI processing failed: {exc}"), 502
        notice_id, _ = repo.upsert_notice("manual", title, url, scraper.content_hash(text))
        return jsonify(notice_id=notice_id, result=result), 201

    @app.patch("/api/notices/<int:nid>")
    @admin_only
    def correct(nid):
        if not repo.get_notice(nid):
            return jsonify(error="not found"), 404
        body = request.get_json(silent=True) or {}
        deadlines = body.pop("deadlines", None)
        repo.update_notice(nid, deadlines=deadlines, **body)
        return jsonify(repo.get_notice(nid))

    @app.post("/api/notices/<int:nid>/withdraw")
    @admin_only
    def withdraw(nid):
        repo.withdraw_notice(nid)
        return jsonify(ok=True)

    @app.post("/api/notices/<int:nid>/broadcast")
    @admin_only
    def rebroadcast(nid):
        sent, failed = broadcast.broadcast_notice(repo, send, nid)
        return jsonify(sent=sent, failed=failed)

    @app.get("/api/stats")
    @admin_only
    def stats():
        return jsonify(repo.stats())

    return app
