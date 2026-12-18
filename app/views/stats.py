"""Numbers for the project overview and the progress bars (Phase 7 UI).

Everything here is counted from the database when a page is read. Nothing is stored,
estimated or made up: the statuses come from app/status.py like everywhere else.
The overview covers the project's active epics, the same scope as the requirement
list's default filter.
"""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from .. import status as rules
from ..db import db
from ..models import Epic, Project, Requirement, Sprint, TestCase, TestRun
from .requirements import project_requirements

RECENT_RUNS = 5


def segments(counts: list[tuple[str, int]]) -> list[dict]:
    """Bar segments for a split like [("verified", 8), ("failed", 2), ("waiting", 5)].

    Each segment gets its x offset and width in percent of the total, so the bar can
    be drawn as SVG without inline styles (the CSP allows none). Empty parts are left
    out; the widths of the parts always add up to 100 (or the list is empty).
    """
    total = sum(count for _, count in counts)
    parts, offset = [], 0.0
    for key, count in counts:
        if not count:
            continue
        width = 100 * count / total
        parts.append({"key": key, "count": count, "x": round(offset, 3), "width": round(width, 3)})
        offset += width
    return parts


def test_counts(requirements: list[Requirement]) -> dict:
    """Latest status of every test case linked to these requirements."""
    statuses = [case.status for req in requirements for case in req.test_cases]
    return {
        rules.TEST_PASSED: statuses.count(rules.TEST_PASSED),
        rules.TEST_FAILED: statuses.count(rules.TEST_FAILED),
        rules.TEST_NOT_RUN: statuses.count(rules.TEST_NOT_RUN),
        "total": len(statuses),
    }


def sprint_timing(sprint: Sprint, today: date | None = None) -> str:
    """A short, human description of where a sprint is in time."""
    today = today or date.today()

    def days(n: int) -> str:
        return f"{n} day{'' if n == 1 else 's'}"

    if sprint.state == "Closed":
        return "Closed"
    if sprint.state == "Planned":
        if sprint.start_date and sprint.start_date > today:
            return f"Starts in {days((sprint.start_date - today).days)}"
        return "Not started"
    if not sprint.end_date:  # Active without an end date
        return "Active, no end date"
    left = (sprint.end_date - today).days
    if left > 0:
        return f"{days(left)} left"
    if left == 0:
        return "Ends today"
    return f"Ended {days(-left)} ago"


def recent_runs(project: Project, limit: int = RECENT_RUNS) -> list[TestRun]:
    """The newest test runs of the project's active epics."""
    query = (
        select(TestRun)
        .join(TestRun.test_case)
        .join(TestCase.requirement)
        .join(Requirement.epic)
        .where(Epic.project_id == project.id, Epic.archived.is_(False))
        .options(
            selectinload(TestRun.results),
            selectinload(TestRun.test_case).selectinload(TestCase.requirement),
        )
        .order_by(TestRun.id.desc())
        .limit(limit)
    )
    return list(db.session.scalars(query))


def run_total(project: Project) -> int:
    query = (
        select(func.count(TestRun.id))
        .join(TestRun.test_case)
        .join(TestCase.requirement)
        .join(Requirement.epic)
        .where(Epic.project_id == project.id, Epic.archived.is_(False))
    )
    return db.session.scalar(query) or 0


def with_status():
    """Loader option chain for what a requirement's derived status needs.

    Status comes from the latest run of every linked test case, so a page that shows
    statuses needs test cases, their runs and the runs' step results. Loading them
    with selectinload costs one query per level instead of one per row (no N+1).
    """
    return selectinload(Requirement.test_cases).selectinload(TestCase.runs).selectinload(
        TestRun.results
    )


def load_projects(archived: bool) -> list[Project]:
    """Projects for the start page, with everything their cards count in a few queries."""
    query = (
        select(Project)
        .where(Project.archived == archived)
        .order_by(Project.id)
        .options(
            selectinload(Project.epics).selectinload(Epic.requirements).options(with_status()),
            selectinload(Project.sprints),
        )
    )
    return list(db.session.scalars(query))


def load_project(project_id: int) -> Project | None:
    """One project for its overview: epics, sprints and their requirements loaded at once."""
    query = (
        select(Project)
        .where(Project.id == project_id)
        .options(
            selectinload(Project.epics).selectinload(Epic.requirements),
            selectinload(Project.sprints).selectinload(Sprint.requirements),
        )
    )
    return db.session.scalar(query)


def load_sprints(project: Project) -> list[Sprint]:
    """A project's sprints with what their progress bars need, in a few queries."""
    query = (
        select(Sprint)
        .where(Sprint.project_id == project.id)
        .order_by(Sprint.id)
        .options(selectinload(Sprint.requirements).options(with_status()))
    )
    return list(db.session.scalars(query))


def project_overview(project: Project, today: date | None = None) -> dict:
    """Everything the project overview shows, counted from the database."""
    requirements = [req for req in project_requirements(project) if not req.epic.archived]
    epics = [epic for epic in project.epics if not epic.archived]
    by_epic = {epic.id: [] for epic in epics}
    for req in requirements:
        by_epic[req.epic_id].append(req)
    active = next((s for s in project.sprints if s.state == "Active"), None)
    return {
        "requirements": rules.sprint_progress([req.status for req in requirements]),
        "untested": sum(1 for req in requirements if not req.test_cases),
        "tests": test_counts(requirements),
        "active_sprint": active,
        "active_progress": active.progress if active else None,
        "active_timing": sprint_timing(active, today) if active else "",
        "map": [(epic, by_epic[epic.id]) for epic in epics],
        "recent_runs": recent_runs(project),
        "run_total": run_total(project),
    }


def project_summary(project: Project) -> dict:
    """The few numbers a project card on the start page shows."""
    requirements = [req for epic in project.epics if not epic.archived for req in epic.requirements]
    active = next((s for s in project.sprints if s.state == "Active"), None)
    return {
        "progress": rules.sprint_progress([req.status for req in requirements]),
        "epics": sum(1 for epic in project.epics if not epic.archived),
        "active_sprint": active,
    }
