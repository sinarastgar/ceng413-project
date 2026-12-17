"""Block E · Live status (FR-20 – FR-23) and traceability.

Nothing here is stored: every status is computed from the latest run of each test
when the page is read (app/status.py). The board page asks the server for a fresh
copy of its columns every few seconds (app/static/app.js), so when QA saves a run
the requirement moves to its new column without a manual reload.
"""

from flask import Blueprint, make_response, redirect, render_template, request, url_for
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .. import status as rules
from ..db import db
from ..models import Epic, Project, Requirement, Sprint, TestCase, TestRun
from .requirements import project_requirements

bp = Blueprint("board", __name__)

REFRESH_SECONDS = 5
# FR-23: board columns, in the order work moves through them.
COLUMNS = (rules.REQ_WAITING, rules.REQ_FAILED, rules.REQ_VERIFIED)


def sprint_requirements(sprint: Sprint) -> list[Requirement]:
    """The sprint's requirements with tests, runs and results loaded in a few queries."""
    query = (
        select(Requirement)
        .where(Requirement.sprints.contains(sprint))
        .options(
            selectinload(Requirement.epic),
            selectinload(Requirement.test_cases)
            .selectinload(TestCase.runs)
            .selectinload(TestRun.results),
        )
        .order_by(Requirement.id)
    )
    return list(db.session.scalars(query))


def test_counts(requirement: Requirement) -> dict:
    """How many tests of a requirement passed, failed or have not run (latest run)."""
    statuses = [case.status for case in requirement.test_cases]
    return {
        rules.TEST_PASSED: statuses.count(rules.TEST_PASSED),
        rules.TEST_FAILED: statuses.count(rules.TEST_FAILED),
        rules.TEST_NOT_RUN: statuses.count(rules.TEST_NOT_RUN),
    }


def last_run(requirement: Requirement) -> TestRun | None:
    runs = [case.latest_run for case in requirement.test_cases if case.latest_run]
    return max(runs, key=lambda run: run.id, default=None)


def board_columns(requirements: list[Requirement]) -> dict[str, list[dict]]:
    """Pure grouping: requirement cards by derived status, in COLUMNS order."""
    columns: dict[str, list[dict]] = {status: [] for status in COLUMNS}
    for req in requirements:
        columns[req.status].append(
            {"req": req, "tests": test_counts(req), "last_run": last_run(req)}
        )
    return columns


def _board_context(sprint: Sprint) -> dict:
    requirements = sprint_requirements(sprint)
    return {
        "sprint": sprint,
        "project": sprint.project,
        "columns": board_columns(requirements),
        "progress": rules.sprint_progress([req.status for req in requirements]),
        "refresh_seconds": REFRESH_SECONDS,
    }


# --- FR-22 / FR-23 sprint progress and live board -----------------------------------


@bp.get("/sprints/<int:sprint_id>/board")
def sprint_board(sprint_id: int):
    sprint = db.get_or_404(Sprint, sprint_id)
    context = _board_context(sprint)
    if request.args.get("fragment") == "1":
        # Only the columns, for the page's own refresh. Never cached, always fresh.
        response = make_response(render_template("board/_columns.html", **context))
        response.headers["Cache-Control"] = "no-store"
        return response
    return render_template("board/sprint.html", **context)


@bp.get("/projects/<int:project_id>/board")
def project_board(project_id: int):
    """The board of the project's active sprint (or its newest sprint)."""
    project = db.get_or_404(Project, project_id)
    active = [s for s in project.sprints if s.state == "Active"]
    sprint = (active or project.sprints[::-1] or [None])[0]
    if sprint is None:
        return render_template("board/none.html", project=project)
    return redirect(url_for("board.sprint_board", sprint_id=sprint.id))


# --- Traceability: epic -> requirement -> test case -> step results -------------------


@bp.get("/projects/<int:project_id>/traceability")
def traceability(project_id: int):
    project = db.get_or_404(Project, project_id)
    requirements = project_requirements(project)
    epics = db.session.scalars(
        select(Epic).where(Epic.project_id == project.id).order_by(Epic.archived, Epic.id)
    ).all()
    by_epic = {epic.id: [r for r in requirements if r.epic_id == epic.id] for epic in epics}
    return render_template(
        "board/traceability.html",
        project=project,
        epics=epics,
        by_epic=by_epic,
        totals=rules.sprint_progress([req.status for req in requirements]),
    )
