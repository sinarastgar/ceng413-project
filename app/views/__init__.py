"""HTTP routes, split by feature block."""

from datetime import UTC, datetime

from flask import Flask, render_template
from markupsafe import Markup

from ..status import LABELS


def icon(name: str) -> Markup:
    """A symbol from the SVG sprite in base.html (decorative: the text says the same)."""
    return Markup(
        '<svg class="ico" aria-hidden="true" focusable="false"><use href="#i-{0}"></use></svg>'
    ).format(name)


def register_views(app: Flask) -> None:
    from .board import bp as board_bp
    from .projects import bp as projects_bp
    from .requirements import bp as requirements_bp
    from .runs import bp as runs_bp
    from .sprints import bp as sprints_bp
    from .stats import segments, sprint_timing
    from .testcases import bp as testcases_bp

    app.register_blueprint(projects_bp)
    app.register_blueprint(requirements_bp)
    app.register_blueprint(testcases_bp)
    app.register_blueprint(sprints_bp)
    app.register_blueprint(runs_bp)
    app.register_blueprint(board_bp)

    @app.template_global()
    def status_badge(value: str | None) -> Markup:
        """One badge style for every status and step result on every page."""
        css = value or "not_run"
        return Markup('<span class="status status-{0}">{1}</span>').format(
            css, LABELS.get(value, value)
        )

    app.add_template_global(icon)
    app.add_template_global(segments)
    app.add_template_global(sprint_timing)

    @app.template_global()
    def status_label(value: str | None) -> str:
        return LABELS.get(value, value)

    @app.template_filter("when")
    def when(moment: datetime | None) -> str:
        """Times are stored in UTC; SQLite gives them back without a time zone."""
        if moment is None:
            return "—"
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")

    @app.template_filter("day")
    def day(value) -> str:
        """A date as "14 Dec 2026"."""
        return f"{value.day} {value:%b %Y}" if value else "—"

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(409)
    def http_error(error):
        return render_template("error.html", error=error), error.code
