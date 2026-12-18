"""Block E · Test execution and run history (FR-18, FR-19, FR-24).

A run is saved once and never changed afterwards. Each StepResult keeps a copy of
its step (position, action, expected result), so later edits to the test case do
not change what an earlier run shows.

Concurrency rules:
- The form carries a fingerprint of the steps it showed. If the steps were changed
  between opening the form and saving it, the run is refused (409) and the form is
  shown again with the current steps, so results are never stored against the
  wrong step.
- Saving a run and changing steps both lock the test case row (SELECT ... FOR
  UPDATE in PostgreSQL), so the fingerprint check and the insert happen as one step.
- Each form has a one-time key kept in the session, so sending the same form again
  later (back button) saves one run, not two.
- Two copies of one form sent at the same moment both carry the session from before
  the first was saved, so the key cannot stop them. The form therefore also says which
  run was the latest when it was opened: if the same tester has saved exactly the same
  results since then, the second copy is not saved. Opening the form again and running
  the test again always saves a new run.
"""

import hashlib
import secrets

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from .. import status as rules
from ..db import db
from ..models import StepResult, TestCase, TestRun, TestStep
from .forms import FormErrors, text_field
from .testcases import lock_case

bp = Blueprint("runs", __name__)

USED_KEYS = "used_run_keys"
KEEP_KEYS = 20  # remember the last 20 saved forms of this browser
NOTE_MAX = 2000


# --- helpers -------------------------------------------------------------------------


def ordered_steps(case: TestCase) -> list[TestStep]:
    return sorted(case.steps, key=lambda s: (s.position, s.id))


def steps_fingerprint(steps: list[TestStep]) -> str:
    """Changes when a step is added, removed, moved or edited."""
    digest = hashlib.sha256()
    for step in steps:
        for part in (str(step.id), str(step.position), step.action, step.expected):
            digest.update(part.encode())
            digest.update(b"\x1f")
        digest.update(b"\x1e")
    return digest.hexdigest()


def steps_changed_since(run: TestRun, steps: list[TestStep]) -> bool:
    """True when the test case's steps differ from the copy the run kept."""
    then = [(r.position, r.action, r.expected) for r in run.results]
    now = [(s.position, s.action, s.expected) for s in steps]
    return then != now


def run_number(run: TestRun) -> int:
    """Runs are numbered 1, 2, 3 ... per test case, oldest first."""
    return sorted(r.id for r in run.test_case.runs).index(run.id) + 1


def run_rows(case: TestCase) -> list[dict]:
    """FR-24: the run history of a test case, newest first, with step counts."""
    total = len(case.runs)
    return [
        {
            "run": run,
            "number": total - index,
            "counts": rules.result_counts([r.result for r in run.results]),
        }
        for index, run in enumerate(case.runs)  # case.runs is newest first
    ]


def already_saved(case: TestCase, last_run: str, run_by: str, results: list[StepResult]) -> bool:
    """True when this tester saved exactly these results after the form was opened.

    `last_run` is the id of the latest run the form knew ("0": none). Call this with the
    test case locked, so a copy of the form sent at the same moment is already visible."""

    def content(rows: list[StepResult]) -> list[tuple]:
        return [(r.position, r.action, r.expected, r.result, r.note) for r in rows]

    ids = [str(run.id) for run in case.runs]  # newest first
    if last_run in ids:
        newer = case.runs[: ids.index(last_run)]
    else:
        newer = case.runs if last_run == "0" else []
    return any(run.run_by == run_by and content(run.results) == content(results) for run in newer)


def _check_runnable(case: TestCase) -> None:
    if case.requirement.epic.archived:
        abort(400, description="This test's epic is archived; restore it to run the test.")
    if not case.steps:
        abort(400, description="Add at least one step before running this test.")


def _form_page(case: TestCase, errors: FormErrors, form, status: int = 200):
    steps = ordered_steps(case)
    return render_template(
        "runs/form.html",
        case=case,
        steps=steps,
        requirement=case.requirement,
        project=case.requirement.epic.project,
        fingerprint=steps_fingerprint(steps),
        run_key=secrets.token_urlsafe(16),
        last_run=case.latest_run.id if case.latest_run else 0,
        errors=errors,
        form=form,
        run_by=form.get("run_by", session.get("run_by", "")),
    ), status


# --- FR-18 run a test: a result for each step; FR-19 a note (evidence) per step -------


@bp.get("/tests/<int:case_id>/run")
def new(case_id: int):
    case = db.get_or_404(TestCase, case_id)
    _check_runnable(case)
    return _form_page(case, FormErrors(), {})


@bp.post("/tests/<int:case_id>/run")
def save(case_id: int):
    case = lock_case(case_id)
    _check_runnable(case)

    run_key = request.form.get("run_key", "")
    used = session.get(USED_KEYS, [])
    if run_key and run_key in used:
        db.session.rollback()  # release the lock; nothing to save
        flash("This run was already saved.")
        return redirect(url_for("testcases.detail", case_id=case.id) + "#history")

    steps = ordered_steps(case)
    if request.form.get("fingerprint") != steps_fingerprint(steps):
        db.session.rollback()
        errors = FormErrors(steps="The steps were changed while you were running the test. "
                                  "Check the steps below and enter the results again.")
        return _form_page(case, errors, {"run_by": request.form.get("run_by", "")}, 409)

    errors = FormErrors()
    run_by = text_field("run_by", errors, required=True, max_len=80)
    results = []
    for step in steps:
        value = request.form.get(f"result_{step.id}", "")
        if value not in (*rules.STEP_RESULTS, ""):
            abort(400, description="A step result must be pass, fail or empty (not run).")
        note = request.form.get(f"note_{step.id}", "").strip()
        if len(note) > NOTE_MAX:
            errors[f"note_{step.id}"] = f"Use at most {NOTE_MAX} characters."
        results.append(
            StepResult(
                position=step.position,
                action=step.action,
                expected=step.expected,
                result=value or None,
                note=note,
            )
        )
    if all(r.result is None for r in results):
        errors["steps"] = "Set Pass or Fail for at least one step."
    if errors:
        db.session.rollback()
        return _form_page(case, errors, request.form, 400)

    if already_saved(case, request.form.get("last_run", ""), run_by, results):
        db.session.rollback()
        flash("This run was already saved.")
        return redirect(url_for("testcases.detail", case_id=case_id) + "#history")

    run = TestRun(test_case=case, run_by=run_by, results=results)
    db.session.add(run)
    db.session.commit()  # also releases the row lock

    session[USED_KEYS] = ([*used, run_key] if run_key else used)[-KEEP_KEYS:]
    session["run_by"] = run_by
    label = rules.LABELS[run.status]
    flash(f"Run saved: the test {label.lower()}. Requirement {case.requirement.code} "
          f"is now {rules.LABELS[case.requirement.status].lower()}.")
    return redirect(url_for("runs.detail", run_id=run.id))


# --- FR-24 run history per test case --------------------------------------------------


@bp.get("/runs/<int:run_id>")
def detail(run_id: int):
    run = db.get_or_404(TestRun, run_id)
    case = run.test_case
    return render_template(
        "runs/detail.html",
        run=run,
        number=run_number(run),
        case=case,
        requirement=case.requirement,
        project=case.requirement.epic.project,
        counts=rules.result_counts([r.result for r in run.results]),
        changed=steps_changed_since(run, ordered_steps(case)),
        is_latest=case.latest_run is not None and case.latest_run.id == run.id,
    )
