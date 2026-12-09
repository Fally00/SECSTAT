# Main backend application entry point; initializes the web server, registers API routes, and configures middleware.

import importlib
import logging
import math
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask.json.provider import DefaultJSONProvider
from werkzeug.exceptions import HTTPException

from backend.config import get_config

API_PREFIX = "/api"
ROUTE_MODULES = ("simulation", "datasets", "analysis", "prediction", "reports")

log = logging.getLogger("secstat")


# --------------------------------------------------------------------------
# Response helpers (shared with routes)
# --------------------------------------------------------------------------

class ApiError(Exception):
    """An expected, client-visible failure, rendered as the contract's error body."""

    def __init__(self, code, message, status=400, details=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details


def ok(data, status=200, meta=None):
    """Success response: {"data": ..., "meta": ...}. Use status=204 for no body."""
    if status == 204:
        return "", 204
    body = {"data": data}
    if meta is not None:
        body["meta"] = meta
    return jsonify(body), status


def _error_response(code, message, status, details=None):
    body = {"error": {"code": code, "message": message}}
    if details:
        body["error"]["details"] = details
    return jsonify(body), status


# --------------------------------------------------------------------------
# JSON: NaN / Infinity from R are not valid JSON, so send them as null
# --------------------------------------------------------------------------

def _finite_or_none(value):
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: _finite_or_none(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite_or_none(v) for v in value]
    return value


class SafeJSONProvider(DefaultJSONProvider):
    sort_keys = False

    def dumps(self, obj, **kwargs):
        return super().dumps(_finite_or_none(obj), **kwargs)


# --------------------------------------------------------------------------
# Application factory
# --------------------------------------------------------------------------

def create_app(config=None, overrides=None):
    """Build the Flask app.

    config:    None (use SECSTAT_ENV), a name ("development", "testing",
               "production"), or a config object.
    overrides: optional dict applied on top, handy in tests.
    """
    cfg = config if config is not None and not isinstance(config, str) else get_config(config)

    # The frontend is served from the same origin, so no CORS is needed by default.
    app = Flask(__name__, static_folder=str(cfg.FRONTEND_DIR), static_url_path="")
    app.config.from_object(cfg)
    if overrides:
        app.config.update(overrides)
    app.json = SafeJSONProvider(app)

    _configure_logging(app)
    _ensure_directories(app)
    _register_error_handlers(app)
    _register_hooks(app)
    _register_core_routes(app)

    database_ready = _init_database(app)
    route_status = _register_blueprints(app)
    app.extensions["secstat"] = {"routes": route_status, "database": database_ready}
    return app


def _configure_logging(app):
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=getattr(logging, str(app.config["LOG_LEVEL"]), logging.INFO),
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )


def _ensure_directories(app):
    for key in app.config["MANAGED_DIRECTORIES"]:
        Path(app.config[key]).mkdir(parents=True, exist_ok=True)


def _init_database(app):
    module = importlib.import_module("backend.database")
    init = getattr(module, "init_app", None)
    if init is None:
        log.warning("backend.database has no init_app(app) yet; database not initialised")
        return False
    init(app)
    return True


def _register_blueprints(app):
    status = {}
    for name in ROUTE_MODULES:
        # Real import errors inside a route module are NOT swallowed; only a
        # missing `bp` (an unimplemented stub) is tolerated.
        module = importlib.import_module(f"backend.routes.{name}")
        blueprint = getattr(module, "bp", None)
        if blueprint is None:
            log.warning("backend.routes.%s has no blueprint `bp` yet; route skipped", name)
            status[name] = "pending"
            continue
        app.register_blueprint(
            blueprint, url_prefix=f"{API_PREFIX}/{name}", name=name
        )
        status[name] = "registered"
    return status


# --------------------------------------------------------------------------
# Errors: every failure leaves as the contract's JSON error body
# --------------------------------------------------------------------------

_HTTP_CODES = {
    400: "bad_request",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
}


def _register_error_handlers(app):
    @app.errorhandler(ApiError)
    def handle_api_error(err):
        return _error_response(err.code, err.message, err.status, err.details)

    @app.errorhandler(HTTPException)
    def handle_http_error(err):
        status = err.code or 500
        if status >= 500:
            return _error_response("internal_error", "Internal server error.", status)
        code = _HTTP_CODES.get(status, "bad_request")
        response, status = _error_response(code, err.description or err.name, status)
        for name, value in err.get_headers():  # keep `Allow` on 405
            if name.lower() == "allow":
                response.headers[name] = value
        return response, status

    @app.errorhandler(Exception)
    def handle_unexpected(err):
        # Full traceback goes to the log only; the client gets nothing internal.
        log.exception("Unhandled error on %s %s", request.method, request.path)
        return _error_response("internal_error", "Internal server error.", 500)


# --------------------------------------------------------------------------
# Headers: security, no-store for the API, opt-in CORS
# --------------------------------------------------------------------------

def _register_hooks(app):
    @app.after_request
    def add_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.path.startswith(API_PREFIX + "/"):
            response.headers["Cache-Control"] = "no-store"

        allowed = app.config["CORS_ORIGINS"]
        if allowed:
            response.headers.add("Vary", "Origin")
            origin = request.headers.get("Origin")
            if origin in allowed:  # exact match only, never "*"
                response.headers["Access-Control-Allow-Origin"] = origin
                response.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
                response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response


# --------------------------------------------------------------------------
# Core routes: health and the static frontend
# --------------------------------------------------------------------------

def _register_core_routes(app):
    @app.get(API_PREFIX + "/health")
    def health():
        info = app.extensions["secstat"]
        return ok({
            "status": "ok",
            "env": app.config["ENV"],
            "routes": info["routes"],
        })

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")


if __name__ == "__main__":
    # Import through the package so route modules share this module's ApiError.
    from backend.app import create_app as _create_app

    _app = _create_app()
    _app.run(host=_app.config["HOST"], port=_app.config["PORT"], debug=_app.config["DEBUG"])
