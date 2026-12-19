"""View Mode and Edit Mode.

Everybody can read every page. Changing anything needs the edit password, which unlocks one
browser session for a few hours. There are no user accounts. The password comes only from the
EDIT_PASSWORD environment variable; if it is missing or too short, nobody can edit.
"""

import hashlib
import hmac
import logging
import time

from flask import (
    Blueprint,
    Flask,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

log = logging.getLogger(__name__)

MIN_LENGTH = 12  # a shorter password counts as missing
SESSION_HOURS = 4
WINDOW = 15 * 60  # wrong passwords are counted for this many seconds
MAX_PER_CLIENT = 5
MAX_ALL = 100  # for all clients together: holds even if the client address is forged

EDIT_PROOF = "edit_proof"
EDIT_UNTIL = "edit_until"

bp = Blueprint("access", __name__)


class FailureLimit:
    """Wrong passwords of the last 15 minutes. Kept in memory, so each gunicorn worker counts
    for itself. At MAX_ALL nobody can try, so the list never gets longer than that."""

    def __init__(self) -> None:
        self.failures: list[tuple[float, str]] = []

    def wait_time(self, client: str) -> int:
        """Seconds until this client may try again; 0 = now."""
        now = time.time()
        self.failures = [item for item in self.failures if item[0] > now - WINDOW]
        own = [moment for moment, name in self.failures if name == client]
        if len(own) >= MAX_PER_CLIENT:
            return int(own[0] + WINDOW - now) + 1
        if len(self.failures) >= MAX_ALL:
            return int(self.failures[0][0] + WINDOW - now) + 1
        return 0

    def add(self, client: str) -> None:
        self.failures.append((time.time(), client))

    def clear(self, client: str) -> None:
        self.failures = [item for item in self.failures if item[1] != client]


def client_address() -> str:
    """The address our own proxy saw. A visitor can invent the first entries of
    X-Forwarded-For, but the last one is added by the proxy in front of the app."""
    forwarded = request.headers.get("X-Forwarded-For", "")
    return forwarded.rsplit(",", 1)[-1].strip() or request.remote_addr or "unknown"


def editing_available() -> bool:
    return len(current_app.config["EDIT_PASSWORD"]) >= MIN_LENGTH


def password_proof() -> str:
    """What an unlocked session holds instead of the password. It changes with the password,
    so a new password ends every open session."""
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, current_app.config["EDIT_PASSWORD"].encode(), hashlib.sha256).hexdigest()


def can_edit() -> bool:
    return (
        editing_available()
        and session.get(EDIT_UNTIL, 0) > time.time()
        and hmac.compare_digest(session.get(EDIT_PROOF, ""), password_proof())
    )


def safe_next(target: str) -> str:
    """Only a path of this site, so the form cannot send people to another one."""
    ok = target.startswith("/") and not target.startswith("//")
    return target if ok and "\\" not in target and target.isprintable() else "/"


@bp.route("/unlock", methods=["GET", "POST"])
def unlock():
    target = safe_next(request.values.get("next", "/"))
    if can_edit():
        return redirect(target)
    error, code = None, 200
    if request.method == "POST" and editing_available():
        limit: FailureLimit = current_app.extensions["unlock_limit"]
        client = client_address()
        wait = limit.wait_time(client)
        sent = request.form.get("password", "").encode()
        if wait:
            minutes = (wait + 59) // 60
            error, code = f"Too many wrong passwords. Try again in {minutes} min.", 429
        elif hmac.compare_digest(sent, current_app.config["EDIT_PASSWORD"].encode()):
            limit.clear(client)
            session.clear()  # a fresh session, with a new CSRF token
            session[EDIT_PROOF] = password_proof()
            session[EDIT_UNTIL] = int(time.time()) + SESSION_HOURS * 3600
            log.warning("Edit Mode unlocked.")
            flash(f"Edit Mode is on in this browser for {SESSION_HOURS} hours.")
            return redirect(target)
        else:
            limit.add(client)
            log.warning("Unlock refused: wrong password.")
            error, code = "Wrong password. You are still in View Mode.", 403
    page = render_template(
        "unlock.html", error=error, target=target, available=editing_available()
    )
    return page, code


@bp.post("/lock")
def lock():
    session.clear()
    flash("Edit Mode is off. You can still view everything.")
    return redirect(url_for("projects.index"))


def init_access(app: Flask) -> None:
    """Call this after all routes are registered."""
    app.extensions["unlock_limit"] = FailureLimit()
    app.register_blueprint(bp)
    app.add_template_global(can_edit)
    own_paths = {"/unlock", "/lock"}
    # A path that accepts POST changes data, so its GET page is the form or the confirmation.
    edit_paths = {rule.rule for rule in app.url_map.iter_rules() if "POST" in rule.methods}

    @app.before_request
    def guard_changes():
        """Refuse every change in View Mode, whatever the route: new routes are covered too."""
        rule = request.url_rule.rule if request.url_rule else None
        if rule in own_paths or can_edit():
            return None
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            abort(403, description="You are in View Mode. Nothing was changed.")
        if rule in edit_paths:
            return redirect(url_for("access.unlock", next=request.full_path.rstrip("?")))
        return None

    if len(app.config["EDIT_PASSWORD"]) < MIN_LENGTH:
        log.warning("EDIT_PASSWORD is missing or too short: View Mode only, nobody can edit.")
    else:
        log.warning("EDIT_PASSWORD is set: View Mode for visitors, Edit Mode with the password.")
