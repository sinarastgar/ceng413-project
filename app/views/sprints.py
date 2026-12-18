"""Block D · Sprints (FR-14 – FR-17).

A sprint belongs to one project and holds requirements of that project only
(many-to-many: a requirement left open in a closed sprint can go into the next one).

States move forward only, one step at a time:

    Planned ──start──▶ Active ──close──▶ Closed

- A sprint can be started only when it has at least one requirement and no other
  sprint of the project is active (one active sprint per project, as in Scrum).
- A closed sprint is read-only: it keeps the requirements it ended with.
- Adding or removing requirements never touches test cases or run history.

Concurrency (SELECT ... FOR UPDATE in PostgreSQL): creating, editing and starting or
closing a sprint lock the project row, so two requests at the same moment cannot use
one name twice or start two sprints. Changes to a sprint's requirements lock the
sprint row, so the same requirement cannot be linked twice. A request that needs both
locks takes the project first.
"""

from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from sqlalchemy import func, select

from ..db import db
from ..models import Project, Requirement, Sprint
from .forms import FormErrors, text_field
from .requirements import lock_project, project_requirements
from .stats import load_sprints

bp = Blueprint("sprints", __name__)

PLANNED, ACTIVE, CLOSED = "Planned", "Active", "Closed"
# FR-17: the only allowed moves, and the word used for each on the page.
TRANSITIONS = {(PLANNED, ACTIVE): "Start", (ACTIVE, CLOSED): "Close"}


# --- rules (pure functions: easy to unit test) -------------------------------------------


def next_state(state: str) -> str | None:
    """The state a sprint can move to next, or None when it is closed."""
    return next((to for (frm, to) in TRANSITIONS if frm == state), None)


def transition_error(sprint: Sprint, target: str, active_sprint: Sprint | None) -> str | None:
    """Why the sprint cannot move to `target` now, or None when it can."""
    if (sprint.state, target) not in TRANSITIONS:
        return f"A {sprint.state.lower()} sprint cannot become {target.lower()}."
    if target == ACTIVE:
        if not sprint.requirements:
            return "Add at least one requirement before starting the sprint."
        if active_sprint is not None and active_sprint.id != sprint.id:
            return f'Close the active sprint "{active_sprint.name}" first.'
    return None


def check_dates(start: date | None, end: date | None, errors: FormErrors) -> None:
    if start and end and end < start:
        errors["end_date"] = "The end date must be on or after the start date."


# --- helpers -------------------------------------------------------------------------


def active_sprint_of(project: Project) -> Sprint | None:
    return db.session.scalar(
        select(Sprint).where(Sprint.project_id == project.id, Sprint.state == ACTIVE)
    )


def name_taken(project: Project, name: str, exclude: Sprint | None) -> bool:
    """Sprint names are unique inside a project (case does not matter)."""
    query = select(Sprint.id).where(
        Sprint.project_id == project.id, func.lower(Sprint.name) == name.lower()
    )
    if exclude is not None:
        query = query.where(Sprint.id != exclude.id)
    return db.session.scalar(query) is not None


def date_field(name: str, errors: FormErrors) -> date | None:
    raw = request.form.get(name, "").strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        errors[name] = "Use a date like 2026-12-21."
        return None


def addable_requirements(sprint: Sprint) -> list[Requirement]:
    """Requirements of the sprint's project that can go into it: not in it yet and
    not under an archived epic."""
    inside = {req.id for req in sprint.requirements}
    return [
        req
        for req in project_requirements(sprint.project)
        if req.id not in inside and not req.epic.archived
    ]


def lock_sprint(sprint_id: int) -> Sprint:
    """Load a sprint and lock its row until the transaction ends (no-op in SQLite).
    A sprint loaded before the wait is read again, so its state is the current one."""
    sprint = db.session.get(Sprint, sprint_id, with_for_update=True, populate_existing=True)
    if sprint is None:
        abort(404)
    return sprint


def _require_open(sprint: Sprint) -> None:
    if sprint.state == CLOSED:
        abort(400, description="This sprint is closed, so it can no longer be changed.")


def _read_sprint(project: Project, current: Sprint | None, errors: FormErrors) -> dict:
    name = text_field("name", errors, required=True, max_len=120)
    if name and "name" not in errors and name_taken(project, name, current):
        errors["name"] = "Another sprint of this project already has this name."
    start, end = date_field("start_date", errors), date_field("end_date", errors)
    check_dates(start, end, errors)
    return {"name": name, "start_date": start, "end_date": end}


def _form_page(project: Project, sprint: Sprint | None, errors: FormErrors, form):
    return render_template(
        "sprints/form.html", project=project, sprint=sprint, errors=errors, form=form
    ), (400 if errors else 200)


def _detail_page(sprint: Sprint, add_error: str = ""):
    target = next_state(sprint.state)
    # Say why the next move is blocked instead of offering a button that fails.
    blocked = target and transition_error(sprint, target, active_sprint_of(sprint.project))
    return render_template(
        "sprints/detail.html",
        sprint=sprint,
        project=sprint.project,
        addable=[] if sprint.state == CLOSED else addable_requirements(sprint),
        next_state=target,
        state_blocked=blocked,
        transitions=TRANSITIONS,
        add_error=add_error,
    ), (400 if add_error else 200)


# --- FR-14 create (and edit) a sprint ------------------------------------------------


@bp.get("/projects/<int:project_id>/sprints")
def index(project_id: int):
    project = db.get_or_404(Project, project_id)
    return render_template("sprints/list.html", project=project, sprints=load_sprints(project))


@bp.route("/projects/<int:project_id>/sprints/new", methods=["GET", "POST"])
def create(project_id: int):
    project = db.get_or_404(Project, project_id)
    if project.archived:
        abort(400, description="This project is archived; restore it to plan a sprint.")
    errors = FormErrors()
    if request.method == "POST":
        lock_project(project.id)
        fields = _read_sprint(project, None, errors)
        if not errors:
            sprint = Sprint(project=project, state=PLANNED, **fields)
            db.session.add(sprint)
            db.session.commit()
            flash("Sprint created. Now add requirements to it.")
            return redirect(url_for("sprints.detail", sprint_id=sprint.id))
    return _form_page(project, None, errors, request.form)


@bp.get("/sprints/<int:sprint_id>")
def detail(sprint_id: int):
    return _detail_page(db.get_or_404(Sprint, sprint_id))


@bp.route("/sprints/<int:sprint_id>/edit", methods=["GET", "POST"])
def edit(sprint_id: int):
    sprint = db.get_or_404(Sprint, sprint_id)
    if request.method == "POST":
        lock_project(sprint.project_id)
        sprint = lock_sprint(sprint_id)  # read again: it may have been closed meanwhile
    _require_open(sprint)
    errors = FormErrors()
    form = request.form
    if request.method == "POST":
        fields = _read_sprint(sprint.project, sprint, errors)
        if not errors:
            for key, value in fields.items():
                setattr(sprint, key, value)
            db.session.commit()
            flash("Sprint saved.")
            return redirect(url_for("sprints.detail", sprint_id=sprint.id))
    else:
        form = {
            "name": sprint.name,
            "start_date": sprint.start_date.isoformat() if sprint.start_date else "",
            "end_date": sprint.end_date.isoformat() if sprint.end_date else "",
        }
    return _form_page(sprint.project, sprint, errors, form)


# --- FR-15 add requirements to a sprint ----------------------------------------------


@bp.post("/sprints/<int:sprint_id>/requirements")
def add_requirements(sprint_id: int):
    sprint = lock_sprint(sprint_id)
    _require_open(sprint)
    raw_ids = request.form.getlist("requirement_ids")
    if not raw_ids:
        return _detail_page(sprint, "Pick at least one requirement.")
    allowed = {req.id: req for req in addable_requirements(sprint)}
    if not all(raw.isdigit() and int(raw) in allowed for raw in raw_ids):
        # All or nothing: one wrong id (another project, archived epic, already in
        # the sprint, or not a number) rejects the whole request.
        return _detail_page(
            sprint, "Pick only requirements of this project that are not in the sprint yet."
        )
    chosen = [allowed[int(raw)] for raw in dict.fromkeys(raw_ids)]
    sprint.requirements.extend(chosen)
    db.session.commit()
    flash(f"Added {len(chosen)} requirement{'' if len(chosen) == 1 else 's'} to the sprint.")
    return redirect(url_for("sprints.detail", sprint_id=sprint.id))


# --- FR-16 remove a requirement from a sprint ----------------------------------------


@bp.post("/sprints/<int:sprint_id>/requirements/<int:requirement_id>/remove")
def remove_requirement(sprint_id: int, requirement_id: int):
    sprint = lock_sprint(sprint_id)
    _require_open(sprint)
    requirement = next((req for req in sprint.requirements if req.id == requirement_id), None)
    if requirement is None:
        abort(404, description="That requirement is not in this sprint.")
    sprint.requirements.remove(requirement)  # deletes only the link row
    db.session.commit()
    flash(f"{requirement.code} removed from the sprint. Its tests and run history are kept.")
    return redirect(url_for("sprints.detail", sprint_id=sprint.id))


# --- FR-17 sprint states: Planned -> Active -> Closed ---------------------------------


@bp.route("/sprints/<int:sprint_id>/state", methods=["GET", "POST"])
def change_state(sprint_id: int):
    """GET shows a confirmation page; POST moves the sprint to the state in `to`."""
    sprint = db.get_or_404(Sprint, sprint_id)
    if request.method == "POST":
        # Wait for any other state change in this project, then read the sprint again.
        lock_project(sprint.project_id)
        db.session.refresh(sprint)
    target = (request.form if request.method == "POST" else request.args).get("to", "")
    if target not in (PLANNED, ACTIVE, CLOSED):
        abort(400, description="Unknown sprint state.")
    error = transition_error(sprint, target, active_sprint_of(sprint.project))
    if error:
        abort(400, description=error)
    if request.method == "GET":
        verb = TRANSITIONS[(sprint.state, target)]
        return render_template("sprints/state.html", sprint=sprint, target=target, verb=verb)
    sprint.state = target
    db.session.commit()
    flash("Sprint started." if target == ACTIVE else "Sprint closed. It is now read-only.")
    return redirect(url_for("sprints.detail", sprint_id=sprint.id))
