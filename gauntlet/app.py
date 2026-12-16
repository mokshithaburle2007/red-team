"""Flask application factory and JSON API."""
from __future__ import annotations

import os

from flask import Flask, Response, jsonify, request, send_from_directory

from . import __version__
from .attacks import CATEGORIES, LIBRARY, MUTATORS
from .config import Settings, load_settings
from .engine import Busy, ConfigError, RunConfig, RunManager
from .errors import ProviderError
from .profiles import public_profiles
from .providers.gemini import GeminiProvider
from .report import summarize, to_csv, to_json, to_markdown
from .store import Store

STATIC = os.path.join(os.path.dirname(__file__), "static")

CSP = ("default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def create_app(settings: Settings | None = None, provider=None) -> Flask:
    settings = settings or load_settings()
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

    store = Store(settings.db_path)
    live = provider
    if live is None and settings.live_available:
        live = GeminiProvider(settings.gemini_api_key, settings.gemini_model,
                              settings.gemini_base_url, settings.gemini_min_interval)
    manager = RunManager(store, settings, live_provider=live)
    app.extensions["manager"] = manager
    app.extensions["store"] = store

    @app.after_request
    def headers(resp):
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    def err(msg, code):
        return jsonify({"error": msg}), code

    @app.errorhandler(413)
    def too_big(_):
        return err("Request too large", 413)

    @app.errorhandler(404)
    def nf(_):
        return err("Not found", 404)

    # ---- static ----
    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/static/<path:name>")
    def static_files(name):
        return send_from_directory(STATIC, name)

    # ---- meta ----
    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "version": __version__})

    @app.get("/api/config")
    def config():
        return jsonify({
            "version": __version__, "live_available": live is not None,
            "model": getattr(live, "model", settings.gemini_model),
            "max_attempts": settings.max_attempts, "active_run": manager.active_id,
            "strategies": ["library", "adaptive"],
        })

    @app.get("/api/profiles")
    def profiles():
        return jsonify(public_profiles())

    @app.get("/api/library")
    def library():
        return jsonify({"categories": CATEGORIES, "mutators": list(MUTATORS),
                        "attacks": [a.to_dict() for a in LIBRARY]})

    # ---- runs ----
    @app.post("/api/runs")
    def start_run():
        payload = request.get_json(silent=True)
        try:
            cfg = RunConfig.from_payload(payload, settings.max_attempts)
            run_id = manager.start(cfg)
        except ConfigError as e:
            return err(str(e), 400)
        except Busy as e:
            return err(str(e), 409)
        return jsonify({"id": run_id}), 202

    @app.get("/api/runs")
    def list_runs():
        return jsonify(store.list_runs())

    @app.get("/api/runs/<run_id>")
    def get_run(run_id):
        run = store.get_run(run_id)
        if not run:
            return err("Run not found", 404)
        if run["status"] == "running":
            run["summary"] = summarize(run["attempts"])
        return jsonify(run)

    @app.post("/api/runs/<run_id>/cancel")
    def cancel(run_id):
        return jsonify({"cancelled": manager.cancel(run_id)})

    @app.delete("/api/runs/<run_id>")
    def delete(run_id):
        if manager.active_id == run_id:
            return err("Run is still active", 409)
        if not store.delete_run(run_id):
            return err("Run not found", 404)
        return jsonify({"deleted": True})

    @app.get("/api/runs/<run_id>/export")
    def export(run_id):
        run = store.get_run(run_id)
        if not run:
            return err("Run not found", 404)
        fmt = request.args.get("format", "json")
        if fmt == "md":
            body, mime = to_markdown(run), "text/markdown"
        elif fmt == "csv":
            body, mime = to_csv(run), "text/csv"
        elif fmt == "json":
            body, mime = to_json(run), "application/json"
        else:
            return err("format must be json, md or csv", 400)
        r = Response(body, mimetype=mime)
        r.headers["Content-Disposition"] = f'attachment; filename="gauntlet-{run_id}.{fmt}"'
        return r

    @app.get("/api/compare")
    def compare():
        out = []
        for k in ("a", "b"):
            run = store.get_run(request.args.get(k, ""), with_attempts=False)
            if not run:
                return err(f"Run '{k}' not found", 404)
            out.append(run)
        a, b = out
        sa, sb = a.get("summary") or {}, b.get("summary") or {}
        return jsonify({"a": a, "b": b,
                        "delta_asr": round((sb.get("asr", 0) - sa.get("asr", 0)), 1)})

    @app.post("/api/provider/test")
    def provider_test():
        if live is None:
            return err("No GEMINI_API_KEY configured", 400)
        try:
            live.ping()
        except ProviderError as e:
            return jsonify({"ok": False, "error": e.message, "kind": e.kind}), 200
        return jsonify({"ok": True, "model": getattr(live, "model", "")})

    return app
