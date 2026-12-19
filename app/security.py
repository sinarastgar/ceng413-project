"""Small security helpers: CSRF protection for every form and safe response headers."""

import hmac
import secrets

from flask import Flask, abort, redirect, request, session

CSRF_FIELD = "csrf_token"


def csrf_token() -> str:
    """Return this session's CSRF token, creating it on first use."""
    if CSRF_FIELD not in session:
        session[CSRF_FIELD] = secrets.token_urlsafe(32)
    return session[CSRF_FIELD]


def init_security(app: Flask) -> None:
    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def use_https():
        """Cloudflare, in front of the live app, also answers on http:// and says in CF-Visitor
        what the visitor used. Other headers describe only the hops behind it, and trusting
        those could redirect for ever. Off for local runs over plain HTTP."""
        visitor = request.headers.get("CF-Visitor", "").replace(" ", "")
        if app.config["SESSION_COOKIE_SECURE"] and '"scheme":"http"' in visitor:
            return redirect(f"https://{request.host}{request.full_path.rstrip('?')}", 301)
        return None

    @app.before_request
    def check_csrf():
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return
        if app.config.get("CSRF_DISABLED"):
            return
        sent = request.form.get(CSRF_FIELD) or request.headers.get("X-CSRF-Token", "")
        expected = session.get(CSRF_FIELD, "")
        if not expected or not hmac.compare_digest(sent, expected):
            abort(400, description="Missing or wrong CSRF token. Reload the page and try again.")

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'"
        )
        if app.config["SESSION_COOKIE_SECURE"]:  # from now on, only HTTPS for this host
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response
