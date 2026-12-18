"""Block B · Functional requirements (FR-05 – FR-08).

A requirement belongs to an epic, so its project is `requirement.epic.project`.
Its status is never stored: it is computed from the latest run of each linked
test case (app/status.py), so the list filter by status works on computed values.

Codes are unique inside a project. Creating and editing lock the project row before
checking the code (SELECT ... FOR UPDATE in PostgreSQL), so two requests at the same
moment cannot both find the same code free.
"""

import re
from dataclasses import dataclass

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .. import status as rules
from ..db import db
from ..models import PRIORITIES, Epic, Project, Requirement, TestCase, TestRun
from .forms import FormErrors, text_field

bp = Blueprint("requirements", __name__)

REQUIREMENT_STATUSES = (rules.REQ_WAITING, rules.REQ_FAILED, rules.REQ_VERIFIED)
CODE_FORMAT = re.compile(r"[A-Z0-9][A-Z0-9._-]*")
NUMBERED_CODE = re.compile(r"FR-(\d+)")
NO_SPRINT = "none"


# --- Queries -------------------------------------------------------------------------


def project_requirements(project: Project) -> list[Requirement]:
    """All requirements of a project, with what the status needs loaded in a few queries."""
    query = (
        select(Requirement)
        .join(Requirement.epic)
        .where(Epic.project_id == project.id)
        .options(
            selectinload(Requirement.epic),
            selectinload(Requirement.sprints),
            selectinload(Requirement.test_cases)
            .selectinload(TestCase.runs)
            .selectinload(TestRun.results),
        )
        .order_by(Requirement.id)
    )
    return list(db.session.scalars(query))


def lock_project(project_id: int) -> Project:
    """Lock a project's row until the transaction ends (no-op in SQLite).

    Take this lock before checking that a name or code is free, and before any sprint
    lock: every request locks in the order project, then sprint, so none can deadlock."""
    return db.session.get(Project, project_id, with_for_update=True)


def code_taken(project: Project, code: str, exclude: Requirement | None = None) -> bool:
    """Requirement codes are unique inside a project (FR-05, FR-06)."""
    query = (
        select(Requirement.id)
        .join(Requirement.epic)
        .where(Epic.project_id == project.id, Requirement.code == code)
    )
    if exclude is not None:
        query = query.where(Requirement.id != exclude.id)
    return db.session.scalar(query) is not None


def next_code(project: Project) -> str:
    """Suggest the next free FR number in the project: FR-01, FR-02, ..."""
    numbers = [
        int(match.group(1))
        for code in db.session.scalars(
            select(Requirement.code).join(Requirement.epic).where(Epic.project_id == project.id)
        )
        if (match := NUMBERED_CODE.fullmatch(code))
    ]
    return f"FR-{max(numbers, default=0) + 1:02d}"


# --- FR-07 filter (pure: works on loaded objects, easy to unit test) ---------------------


@dataclass(frozen=True)
class RequirementFilter:
    epic_id: int | None = None
    priority: str = ""
    status: str = ""
    sprint: int | str | None = None  # a sprint id, NO_SPRINT, or None for "any"

    @property
    def active(self) -> bool:
        return any((self.epic_id, self.priority, self.status, self.sprint))


def apply_filter(requirements: list[Requirement], wanted: RequirementFilter) -> list[Requirement]:
    """Keep the requirements that match every chosen filter.

    Requirements of archived epics are hidden, unless that epic is picked explicitly.
    """
    kept = []
    for req in requirements:
        if wanted.epic_id is not None:
            if req.epic_id != wanted.epic_id:
                continue
        elif req.epic.archived:
            continue
        if wanted.priority and req.epic.priority != wanted.priority:
            continue
        if wanted.sprint == NO_SPRINT and req.sprints:
            continue
        if isinstance(wanted.sprint, int) and wanted.sprint not in {s.id for s in req.sprints}:
            continue
        if wanted.status and req.status != wanted.status:
            continue
        kept.append(req)
    return kept


def _int_arg(name: str) -> int | None:
    raw = request.args.get(name, "").strip()
    if not raw:
        return None
    if not raw.isdigit():
        abort(400, description=f"Filter '{name}' must be a number.")
    return int(raw)


def read_filter(project: Project) -> RequirementFilter:
    """Read and check the filter from the query string. A wrong value is a 400, not a guess."""
    epic_id = _int_arg("epic")
    if epic_id is not None and epic_id not in {epic.id for epic in project.epics}:
        abort(400, description="That epic is not in this project.")

    priority = request.args.get("priority", "").strip()
    if priority and priority not in PRIORITIES:
        abort(400, description="Priority must be one of: " + ", ".join(PRIORITIES))

    status = request.args.get("status", "").strip()
    if status and status not in REQUIREMENT_STATUSES:
        abort(400, description="Status must be one of: " + ", ".join(REQUIREMENT_STATUSES))

    sprint: int | str | None = None
    if request.args.get("sprint", "").strip() == NO_SPRINT:
        sprint = NO_SPRINT
    else:
        sprint = _int_arg("sprint")
        if sprint is not None and sprint not in {s.id for s in project.sprints}:
            abort(400, description="That sprint is not in this project.")

    return RequirementFilter(epic_id=epic_id, priority=priority, status=status, sprint=sprint)


# --- Form ----------------------------------------------------------------------------


def _epic_field(project: Project, errors: FormErrors, current: Epic | None) -> Epic | None:
    """The chosen epic: one of the project's active epics (or the one it already has)."""
    raw = request.form.get("epic_id", "").strip()
    epic = db.session.get(Epic, int(raw)) if raw.isdigit() else None
    if epic is None or epic.project_id != project.id:
        errors["epic_id"] = "Pick an epic of this project."
        return None
    if epic.archived and epic != current:
        errors["epic_id"] = "This epic is archived. Restore it first, or pick another epic."
        return None
    return epic


def _read_requirement(
    project: Project, errors: FormErrors, requirement: Requirement | None
) -> dict:
    code = text_field("code", errors, required=True, max_len=20).upper()
    if code and "code" not in errors:
        if not CODE_FORMAT.fullmatch(code):
            errors["code"] = "Use letters, digits, '-', '_' or '.', for example FR-05."
        elif code_taken(project, code, exclude=requirement):
            errors["code"] = f"{code} is already used in this project."
    return {
        "code": code,
        "title": text_field("title", errors, required=True, max_len=200),
        "description": text_field("description", errors, max_len=5000),
        "acceptance_criteria": text_field(
            "acceptance_criteria", errors, required=True, max_len=5000
        ),
        "epic": _epic_field(project, errors, current=requirement.epic if requirement else None),
    }


def _render_form(project: Project, requirement: Requirement | None, errors: FormErrors, form):
    epics = [e for e in project.epics if not e.archived or (requirement and e == requirement.epic)]
    return render_template(
        "requirements/form.html",
        project=project,
        requirement=requirement,
        epics=epics,
        errors=errors,
        form=form,
    ), (400 if errors else 200)


# --- Routes --------------------------------------------------------------------------


@bp.get("/projects/<int:project_id>/requirements")
def index(project_id: int):
    """FR-07: list a project's requirements, filtered by epic, priority, status and sprint."""
    project = db.get_or_404(Project, project_id)
    wanted = read_filter(project)
    requirements = apply_filter(project_requirements(project), wanted)
    return render_template(
        "requirements/list.html",
        project=project,
        requirements=requirements,
        wanted=wanted,
        priorities=PRIORITIES,
        statuses=REQUIREMENT_STATUSES,
        no_sprint=NO_SPRINT,
    )


@bp.route("/projects/<int:project_id>/requirements/new", methods=["GET", "POST"])
def create(project_id: int):
    """FR-05: create a functional requirement under an epic."""
    project = db.get_or_404(Project, project_id)
    errors = FormErrors()
    if request.method == "POST":
        lock_project(project.id)
        fields = _read_requirement(project, errors, None)
        if not errors:
            requirement = Requirement(**fields)
            db.session.add(requirement)
            db.session.commit()
            flash(f"Requirement {requirement.code} created.")
            return redirect(url_for("requirements.detail", requirement_id=requirement.id))
        return _render_form(project, None, errors, request.form)
    defaults = {"code": next_code(project), "epic_id": request.args.get("epic", "")}
    return _render_form(project, None, errors, defaults)


@bp.get("/requirements/<int:requirement_id>")
def detail(requirement_id: int):
    """FR-08: a requirement with its acceptance criteria and the tests linked to it."""
    query = (
        select(Requirement)
        .where(Requirement.id == requirement_id)
        .options(
            selectinload(Requirement.sprints),
            selectinload(Requirement.test_cases).selectinload(TestCase.steps),
            selectinload(Requirement.test_cases)
            .selectinload(TestCase.runs)
            .selectinload(TestRun.results),
        )
    )
    requirement = db.session.scalar(query) or abort(404)
    return render_template(
        "requirements/detail.html", requirement=requirement, project=requirement.epic.project
    )


@bp.route("/requirements/<int:requirement_id>/edit", methods=["GET", "POST"])
def edit(requirement_id: int):
    """FR-06: edit a requirement and its acceptance criteria (and move it to another epic)."""
    requirement = db.get_or_404(Requirement, requirement_id)
    project = requirement.epic.project
    errors = FormErrors()
    if request.method == "POST":
        lock_project(project.id)
        fields = _read_requirement(project, errors, requirement)
        if not errors:
            for key, value in fields.items():
                setattr(requirement, key, value)
            db.session.commit()
            flash(f"Requirement {requirement.code} saved.")
            return redirect(url_for("requirements.detail", requirement_id=requirement.id))
        return _render_form(project, requirement, errors, request.form)
    defaults = {
        "code": requirement.code,
        "title": requirement.title,
        "description": requirement.description,
        "acceptance_criteria": requirement.acceptance_criteria,
        "epic_id": str(requirement.epic_id),
    }
    return _render_form(project, requirement, errors, defaults)

