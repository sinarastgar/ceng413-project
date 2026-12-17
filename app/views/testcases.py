"""Block C · Test cases and test steps (FR-09 – FR-13).

A test case belongs to one requirement; its steps are kept in order by `position`
(1, 2, 3, ... with no gaps). Every change to the steps renumbers them, so the order
stays correct even if two people added a step at the same moment.

Test runs keep their own copy of each step (StepResult), so editing, moving or
deleting steps never changes the history of earlier runs.

Every change to the steps locks the test case row first (SELECT ... FOR UPDATE in
PostgreSQL), as saving a run does (app/views/runs.py). Two changes to the same
test case therefore happen one after the other, never at the same time.
"""

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from sqlalchemy.orm.exc import ObjectDeletedError

from ..db import db
from ..models import Project, Requirement, TestCase, TestStep
from .forms import FormErrors, text_field

bp = Blueprint("testcases", __name__)

COPY_SUFFIX = " (copy)"


# --- helpers -------------------------------------------------------------------------


def project_of(requirement: Requirement) -> Project:
    return requirement.epic.project


def linkable_requirements(project: Project, current: Requirement | None) -> list[Requirement]:
    """Requirements a test case may be linked to: those of the same project whose epic
    is not archived (plus the one it is linked to now)."""
    return [
        req
        for req in project.requirements
        if not req.epic.archived or req == current
    ]


def renumber(case: TestCase) -> None:
    """Give the steps positions 1..n in their current order (by position, then id)."""
    for number, step in enumerate(sorted(case.steps, key=lambda s: (s.position, s.id or 0)), 1):
        step.position = number


def ordered_steps(case: TestCase) -> list[TestStep]:
    return sorted(case.steps, key=lambda s: (s.position, s.id or 0))


def lock_case(case_id: int) -> TestCase:
    """Load a test case and lock its row until the transaction ends.
    (SQLite, used by the unit tests, has no row locks and skips this.)"""
    case = db.session.get(TestCase, case_id, with_for_update=True)
    if case is None:
        abort(404)
    return case


def lock_step(step_id: int) -> tuple[TestStep, TestCase]:
    """A step and its locked test case, read again after waiting for the lock."""
    step = db.get_or_404(TestStep, step_id)
    case = lock_case(step.test_case_id)
    try:
        db.session.refresh(step)
    except ObjectDeletedError:  # someone deleted it while we waited
        abort(404)
    return step, case


def _requirement_field(
    project: Project, errors: FormErrors, current: Requirement | None
) -> Requirement | None:
    """The requirement picked in the form: must exist, be in this project and not archived."""
    raw = request.form.get("requirement_id", "").strip()
    requirement = db.session.get(Requirement, int(raw)) if raw.isdigit() else None
    if requirement is None or project_of(requirement).id != project.id:
        errors["requirement_id"] = "Pick a requirement of this project."
        return None
    if requirement.epic.archived and requirement != current:
        errors["requirement_id"] = "This requirement's epic is archived. Pick another requirement."
        return None
    return requirement


def _read_case(errors: FormErrors) -> dict:
    return {
        "title": text_field("title", errors, required=True, max_len=200),
        "preconditions": text_field("preconditions", errors, max_len=5000),
    }


def _read_step(errors: FormErrors) -> dict:
    return {
        "action": text_field("action", errors, required=True, max_len=2000),
        "expected": text_field("expected", errors, required=True, max_len=2000),
    }


def _case_page(case: TestCase, step_errors: FormErrors | None = None, step_form=None):
    from .runs import run_rows, steps_changed_since  # runs.py imports this module

    steps = ordered_steps(case)
    latest = case.latest_run
    return render_template(
        "testcases/detail.html",
        case=case,
        steps=steps,
        history=run_rows(case),
        stale=latest is not None and steps_changed_since(latest, steps),
        requirement=case.requirement,
        project=project_of(case.requirement),
        step_errors=step_errors or FormErrors(),
        step_form=step_form or {},
    ), (400 if step_errors else 200)


# --- FR-09 create a test case linked to a requirement ----------------------------------


@bp.route("/requirements/<int:requirement_id>/tests/new", methods=["GET", "POST"])
def create(requirement_id: int):
    requirement = db.get_or_404(Requirement, requirement_id)
    if requirement.epic.archived:
        abort(400, description="This requirement's epic is archived; restore it to add tests.")
    errors = FormErrors()
    if request.method == "POST":
        fields = _read_case(errors)
        if not errors:
            case = TestCase(requirement=requirement, **fields)
            db.session.add(case)
            db.session.commit()
            flash("Test case created. Now add its steps.")
            return redirect(url_for("testcases.detail", case_id=case.id))
    return render_template(
        "testcases/form.html",
        case=None,
        requirement=requirement,
        project=project_of(requirement),
        requirements=None,
        errors=errors,
        form=request.form,
    ), (400 if errors else 200)


@bp.get("/tests/<int:case_id>")
def detail(case_id: int):
    return _case_page(db.get_or_404(TestCase, case_id))


# --- FR-12 edit a test case (and re-link it inside the same project) -------------------


@bp.route("/tests/<int:case_id>/edit", methods=["GET", "POST"])
def edit(case_id: int):
    case = db.get_or_404(TestCase, case_id)
    project = project_of(case.requirement)
    errors = FormErrors()
    form = request.form
    if request.method == "POST":
        fields = _read_case(errors)
        requirement = _requirement_field(project, errors, current=case.requirement)
        if not errors:
            case.title, case.preconditions = fields["title"], fields["preconditions"]
            case.requirement = requirement
            db.session.commit()
            flash("Test case saved.")
            return redirect(url_for("testcases.detail", case_id=case.id))
    else:
        form = {
            "title": case.title,
            "preconditions": case.preconditions,
            "requirement_id": str(case.requirement_id),
        }
    return render_template(
        "testcases/form.html",
        case=case,
        requirement=case.requirement,
        project=project,
        requirements=linkable_requirements(project, case.requirement),
        errors=errors,
        form=form,
    ), (400 if errors else 200)


# --- FR-10 add ordered steps ---------------------------------------------------------


@bp.post("/tests/<int:case_id>/steps")
def add_step(case_id: int):
    case = lock_case(case_id)
    errors = FormErrors()
    fields = _read_step(errors)
    if errors:
        return _case_page(case, errors, request.form)
    renumber(case)
    case.steps.append(TestStep(position=len(case.steps) + 1, **fields))
    db.session.commit()
    flash(f"Step {len(case.steps)} added.")
    return redirect(url_for("testcases.detail", case_id=case.id) + "#steps")


# --- FR-11 reorder, edit and delete steps --------------------------------------------


@bp.post("/steps/<int:step_id>/move")
def move_step(step_id: int):
    step, case = lock_step(step_id)
    direction = request.form.get("direction", "")
    if direction not in ("up", "down"):
        abort(400, description="Direction must be 'up' or 'down'.")
    renumber(case)
    steps = ordered_steps(case)
    index = steps.index(step)
    other = index - 1 if direction == "up" else index + 1
    if 0 <= other < len(steps):
        steps[index].position, steps[other].position = steps[other].position, steps[index].position
        db.session.commit()
        flash(f"Step moved to position {step.position}.")
    else:
        db.session.commit()  # keep the renumbering
        flash("The step is already " + ("first." if direction == "up" else "last."))
    return redirect(url_for("testcases.detail", case_id=case.id) + "#steps")


@bp.route("/steps/<int:step_id>/edit", methods=["GET", "POST"])
def edit_step(step_id: int):
    step = db.get_or_404(TestStep, step_id)
    errors = FormErrors()
    form = request.form
    if request.method == "POST":
        step, _ = lock_step(step_id)
        fields = _read_step(errors)
        if not errors:
            step.action, step.expected = fields["action"], fields["expected"]
            db.session.commit()
            flash(f"Step {step.position} saved.")
            return redirect(url_for("testcases.detail", case_id=step.test_case_id) + "#steps")
    else:
        form = {"action": step.action, "expected": step.expected}
    return render_template(
        "testcases/step_form.html", step=step, case=step.test_case, errors=errors, form=form
    ), (400 if errors else 200)


@bp.route("/steps/<int:step_id>/delete", methods=["GET", "POST"])
def delete_step(step_id: int):
    step = db.get_or_404(TestStep, step_id)
    case = step.test_case
    if request.method == "GET":  # a confirmation page; the page itself needs no JavaScript
        return render_template("testcases/step_delete.html", step=step, case=case)
    step, case = lock_step(step_id)
    position = step.position
    case.steps.remove(step)  # delete-orphan removes the row
    renumber(case)
    db.session.commit()
    flash(f"Step {position} deleted.")
    return redirect(url_for("testcases.detail", case_id=case.id) + "#steps")


# --- FR-13 copy a test case with its steps -------------------------------------------


def copy_test_case(case: TestCase, title: str, requirement: Requirement) -> TestCase:
    """A new test case with new, independent copies of the steps. Runs are not copied:
    the copy has not been run yet."""
    # Build the steps first: reading case.steps may flush the session, and the new
    # test case must not be half-built at that moment.
    steps = [
        TestStep(position=number, action=step.action, expected=step.expected)
        for number, step in enumerate(ordered_steps(case), 1)
    ]
    copy = TestCase(
        requirement=requirement, title=title, preconditions=case.preconditions, steps=steps
    )
    db.session.add(copy)
    return copy


@bp.route("/tests/<int:case_id>/copy", methods=["GET", "POST"])
def copy(case_id: int):
    case = db.get_or_404(TestCase, case_id)
    project = project_of(case.requirement)
    errors = FormErrors()
    form = request.form
    if request.method == "POST":
        title = text_field("title", errors, required=True, max_len=200)
        requirement = _requirement_field(project, errors, current=None)
        if not errors:
            new_case = copy_test_case(case, title, requirement)
            db.session.commit()
            flash(f"Test case copied with {len(new_case.steps)} steps.")
            return redirect(url_for("testcases.detail", case_id=new_case.id))
    else:
        title = case.title[: 200 - len(COPY_SUFFIX)] + COPY_SUFFIX
        form = {"title": title, "requirement_id": str(case.requirement_id)}
    return render_template(
        "testcases/copy.html",
        case=case,
        project=project,
        requirements=linkable_requirements(project, None),
        errors=errors,
        form=form,
    ), (400 if errors else 200)
