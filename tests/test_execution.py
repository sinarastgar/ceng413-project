"""Block E · Test execution and live status (FR-18 – FR-24)."""

import re

import pytest

from app import status as rules
from app.db import db
from app.models import Epic, Project, Requirement, Sprint, StepResult, TestCase, TestRun, TestStep
from app.views.board import board_columns
from app.views.runs import steps_fingerprint

from .conftest import edit_client

# --- helpers -------------------------------------------------------------------------


def make_requirement(project=None, code="FR-01", archived_epic=False):
    project = project or Project(name="Clinic")
    epic = Epic(project=project, title="Booking", priority="High", archived=archived_epic)
    req = Requirement(epic=epic, code=code, title=f"Requirement {code}", acceptance_criteria="AC")
    db.session.add(req)
    db.session.commit()
    return req


def make_case(req, title="Book a slot", steps=("Open", "Pick", "Confirm")):
    case = TestCase(requirement=req, title=title)
    case.steps = [
        TestStep(position=i, action=a, expected=f"{a} works") for i, a in enumerate(steps, 1)
    ]
    db.session.add(case)
    db.session.commit()
    return case


def make_sprint(project, reqs, state="Active", name="Sprint 1"):
    sprint = Sprint(project=project, name=name, state=state, requirements=list(reqs))
    db.session.add(sprint)
    db.session.commit()
    return sprint


def ordered(case):
    db.session.refresh(case)
    return sorted(case.steps, key=lambda s: s.position)


def form_fields(client, case):
    html = client.get(f"/tests/{case.id}/run").get_data(as_text=True)
    return {
        "fingerprint": re.search(r'name="fingerprint" value="([^"]+)"', html).group(1),
        "run_key": re.search(r'name="run_key" value="([^"]+)"', html).group(1),
        "last_run": re.search(r'name="last_run" value="(\d+)"', html).group(1),
    }


def run(client, case, results, notes=None, run_by="Ayse (QA)", **extra):
    """Open the run form like a browser, then send results ("pass", "fail" or "")."""
    data = {**form_fields(client, case), "run_by": run_by, **extra}
    for step, result in zip(ordered(case), results, strict=True):
        data[f"result_{step.id}"] = result
    for step, note in zip(ordered(case), notes or [], strict=False):
        data[f"note_{step.id}"] = note
    return client.post(f"/tests/{case.id}/run", data=data)


def runs_of(case):
    db.session.expire_all()
    return db.session.scalars(
        db.select(TestRun).where(TestRun.test_case_id == case.id).order_by(TestRun.id)
    ).all()


def status_of(obj):
    db.session.expire_all()
    return obj.status


# --- the professor's rules (pure functions) -------------------------------------------


@pytest.mark.parametrize(
    ("results", "expected"),
    [
        (["pass", "pass", "pass"], "passed"),
        (["pass", "fail", "pass"], "failed"),
        (["fail", None, None], "failed"),
        (["pass", None, "pass"], "not_run"),
        ([None, None], "not_run"),
        ([], "not_run"),
    ],
)
def test_rule_test_status_from_steps(results, expected):
    assert rules.case_status(results) == expected


@pytest.mark.parametrize(
    ("tests", "expected"),
    [
        (["passed", "passed"], "verified"),
        (["passed", "failed"], "failed"),
        (["failed", "not_run"], "failed"),
        (["passed", "not_run"], "waiting"),
        (["not_run", "not_run"], "waiting"),
        ([], "waiting"),  # no tests: never verified
    ],
)
def test_rule_requirement_status_from_tests(tests, expected):
    assert rules.requirement_status(tests) == expected


def test_rule_result_counts():
    assert rules.result_counts(["pass", "fail", None, "pass"]) == {
        "pass": 2,
        "fail": 1,
        "not_run": 1,
    }


def test_every_status_has_a_label():
    for value in (*rules.STEP_RESULTS, None, "passed", "failed", "not_run", "verified", "waiting"):
        assert rules.LABELS[value]


# --- FR-18 run a test and set a result for each step ----------------------------------


def test_fr18_run_form_lists_every_step_in_order(client):
    case = make_case(make_requirement())
    html = client.get(f"/tests/{case.id}/run").get_data(as_text=True)
    assert html.index("Open works") < html.index("Pick works") < html.index("Confirm works")
    assert html.count('type="radio"') == 9


def test_fr18_saving_a_run_keeps_a_copy_of_each_step(client):
    case = make_case(make_requirement())
    response = run(client, case, ["pass", "fail", ""])
    assert response.status_code == 302
    (saved,) = runs_of(case)
    assert response.headers["Location"].endswith(f"/runs/{saved.id}")
    assert saved.run_by == "Ayse (QA)"
    assert [(r.position, r.action, r.expected, r.result) for r in saved.results] == [
        (1, "Open", "Open works", "pass"),
        (2, "Pick", "Pick works", "fail"),
        (3, "Confirm", "Confirm works", None),
    ]


def test_fr18_run_by_is_required(client):
    case = make_case(make_requirement())
    response = run(client, case, ["pass", "pass", "pass"], run_by="  ")
    assert response.status_code == 400
    assert b"This field is required." in response.data
    assert runs_of(case) == []


def test_fr18_at_least_one_result_is_needed(client):
    case = make_case(make_requirement())
    response = run(client, case, ["", "", ""])
    assert response.status_code == 400
    assert b"Set Pass or Fail for at least one step." in response.data
    assert runs_of(case) == []


@pytest.mark.parametrize("bad", ["PASS", "ok", "skip", "1"])
def test_fr18_unknown_result_is_400(client, bad):
    case = make_case(make_requirement(), steps=("Open",))
    assert run(client, case, [bad]).status_code == 400
    assert runs_of(case) == []


def test_fr18_test_without_steps_cannot_run(client):
    case = make_case(make_requirement(), steps=())
    assert client.get(f"/tests/{case.id}/run").status_code == 400
    assert client.post(f"/tests/{case.id}/run", data={"run_by": "x"}).status_code == 400
    assert b"/run" not in client.get(f"/tests/{case.id}").data.replace(b"/runs/", b"")


def test_fr18_archived_epic_cannot_run(client):
    case = make_case(make_requirement(archived_epic=True))
    assert client.get(f"/tests/{case.id}/run").status_code == 400


def test_fr18_unknown_test_or_run_is_404(client):
    assert client.get("/tests/999/run").status_code == 404
    assert client.post("/tests/999/run", data={}).status_code == 404
    assert client.get("/runs/999").status_code == 404


def test_fr18_run_requires_csrf_token(app):
    case = make_case(make_requirement(), steps=("Open",))
    app.config["CSRF_DISABLED"] = False
    client = edit_client(app)
    fields = form_fields(client, case)
    step = ordered(case)[0]
    data = {**fields, "run_by": "x", f"result_{step.id}": "pass"}
    assert client.post(f"/tests/{case.id}/run", data=data).status_code == 400
    assert runs_of(case) == []


def test_fr18_name_is_remembered_for_the_next_run(client):
    case = make_case(make_requirement(), steps=("Open",))
    run(client, case, ["pass"], run_by="Mehmet")
    assert b'value="Mehmet"' in client.get(f"/tests/{case.id}/run").data


# --- FR-19 a note (evidence) per step result -------------------------------------------


def test_fr19_notes_are_saved_per_step(client):
    case = make_case(make_requirement())
    run(client, case, ["pass", "fail", "pass"], notes=["", "Error 500 on confirm", ""])
    (saved,) = runs_of(case)
    assert [r.note for r in saved.results] == ["", "Error 500 on confirm", ""]
    html = client.get(f"/runs/{saved.id}").get_data(as_text=True)
    assert "Error 500 on confirm" in html


def test_fr19_note_too_long_is_400(client):
    case = make_case(make_requirement(), steps=("Open",))
    response = run(client, case, ["fail"], notes=["x" * 2001])
    assert response.status_code == 400
    assert b"Use at most 2000 characters." in response.data
    assert runs_of(case) == []


def test_fr19_note_is_escaped(client):
    case = make_case(make_requirement(), steps=("Open",))
    run(client, case, ["fail"], notes=["<script>alert(1)</script>"])
    html = client.get(f"/runs/{runs_of(case)[0].id}").get_data(as_text=True)
    assert "<script>alert(1)" not in html and "&lt;script&gt;" in html


# --- FR-20 test status from its steps -------------------------------------------------


@pytest.mark.parametrize(
    ("results", "expected"),
    [
        (["pass", "pass", "pass"], "passed"),
        (["pass", "fail", "pass"], "failed"),
        (["pass", "", ""], "not_run"),
        (["", "fail", ""], "failed"),
    ],
)
def test_fr20_test_status_after_a_run(client, results, expected):
    case = make_case(make_requirement())
    run(client, case, results)
    assert status_of(case) == expected


def test_fr20_latest_run_decides(client):
    case = make_case(make_requirement())
    run(client, case, ["pass", "fail", "pass"])
    assert status_of(case) == "failed"
    run(client, case, ["pass", "pass", "pass"])
    assert status_of(case) == "passed"


# --- FR-21 requirement status from its tests ------------------------------------------


def test_fr21_requirement_status_follows_every_linked_test(client):
    req = make_requirement()
    first, second = make_case(req, "First"), make_case(req, "Second")
    assert status_of(req) == "waiting"
    run(client, first, ["pass", "pass", "pass"])
    assert status_of(req) == "waiting"  # the second test has not run
    run(client, second, ["pass", "fail", "pass"])
    assert status_of(req) == "failed"  # any failed test fails it
    run(client, second, ["pass", "pass", "pass"])
    assert status_of(req) == "verified"  # all tests passed


def test_fr21_requirement_without_tests_is_never_verified(client):
    req = make_requirement()
    make_sprint(req.epic.project, [req])
    assert status_of(req) == "waiting"
    html = client.get(f"/projects/{req.epic.project.id}/board", follow_redirects=True).data
    assert b"cannot be verified" in html


def test_fr21_requirement_page_shows_new_status_right_after_a_run(client):
    req = make_requirement()
    case = make_case(req, steps=("Open",))
    run(client, case, ["fail"])
    assert b'status-failed">Failed</span></dd>' in client.get(f"/requirements/{req.id}").data


# --- FR-22 / FR-23 sprint progress and live board ---------------------------------------


def progress_key(html):
    """The colour key under the first progress bar, as plain words.

    Phase 7 shows the counts as a key under a split bar ("2 verified", "1 failed", ...)
    instead of one "2 verified · 1 failed · ..." sentence.
    """
    start = html.index('<ul class="legend">')
    key = html[start : html.index("</ul>", start)]
    return " ".join(re.sub(r"<[^>]+>", " ", key).split())


def board_html(client, sprint, fragment=False):
    return client.get(f"/sprints/{sprint.id}/board" + ("?fragment=1" if fragment else "")).get_data(
        as_text=True
    )


def column_of(html, code):
    """Which board column a requirement card is in."""
    for status in ("waiting", "failed", "verified"):
        start = html.index(f"column column-{status}")
        end = html.find("<section", start + 1)
        if code in html[start : end if end != -1 else None]:
            return status
    return None


def test_fr23_board_moves_the_requirement_when_a_result_is_saved(client):
    """The demo from the briefing: run, fail one step, the board changes."""
    req = make_requirement()
    case = make_case(req)
    sprint = make_sprint(req.epic.project, [req])
    assert column_of(board_html(client, sprint), "FR-01") == "waiting"
    run(client, case, ["pass", "fail", "pass"])
    assert column_of(board_html(client, sprint, fragment=True), "FR-01") == "failed"
    run(client, case, ["pass", "pass", "pass"])
    assert column_of(board_html(client, sprint, fragment=True), "FR-01") == "verified"


def test_fr23_fragment_is_never_cached_and_has_no_page_frame(client):
    req = make_requirement()
    sprint = make_sprint(req.epic.project, [req])
    response = client.get(f"/sprints/{sprint.id}/board?fragment=1")
    assert response.headers["Cache-Control"] == "no-store"
    assert b"<html" not in response.data and b"column-waiting" in response.data


def test_fr23_board_page_refreshes_itself(client):
    req = make_requirement()
    sprint = make_sprint(req.epic.project, [req])
    html = board_html(client, sprint)
    assert f'data-live-url="/sprints/{sprint.id}/board?fragment=1"' in html
    assert "app.js" in html  # the refresh script is a file (the CSP blocks inline scripts)


def test_fr22_progress_counts_on_board_sprint_page_and_list(client):
    project = Project(name="Clinic")
    reqs = [make_requirement(project, f"FR-0{i}") for i in (1, 2, 3, 4)]
    cases = [make_case(req, steps=("Open",)) for req in reqs[:3]]
    sprint = make_sprint(project, reqs)
    run(client, cases[0], ["pass"])
    run(client, cases[1], ["pass"])
    run(client, cases[2], ["fail"])
    expected = "2 verified 1 failed 1 waiting 4 total"
    assert progress_key(board_html(client, sprint)) == expected
    assert progress_key(client.get(f"/sprints/{sprint.id}").get_data(as_text=True)) == expected
    assert "50%" in board_html(client, sprint)
    assert ">50%<" in client.get(f"/projects/{project.id}/sprints").get_data(as_text=True)


def test_fr23_project_board_opens_the_active_sprint(client):
    project = Project(name="Clinic")
    req = make_requirement(project)
    make_sprint(project, [req], state="Closed", name="Old")
    active = make_sprint(project, [req], state="Active", name="Now")
    make_sprint(project, [], state="Planned", name="Next")
    response = client.get(f"/projects/{project.id}/board")
    assert response.headers["Location"].endswith(f"/sprints/{active.id}/board")


def test_fr23_project_without_sprints_explains_the_board(client):
    project = make_requirement().epic.project
    response = client.get(f"/projects/{project.id}/board")
    assert response.status_code == 200 and b"no sprints yet" in response.data


def test_fr23_unknown_sprint_board_is_404(client):
    assert client.get("/sprints/999/board").status_code == 404
    assert client.get("/projects/999/board").status_code == 404


def test_board_columns_is_a_pure_grouping(app):
    req = make_requirement()
    columns = board_columns([req])
    assert list(columns) == ["waiting", "failed", "verified"]
    assert [card["req"].code for card in columns["waiting"]] == ["FR-01"]


# --- FR-24 run history ---------------------------------------------------------------


def test_fr24_history_lists_every_run_newest_first(client):
    case = make_case(make_requirement(), steps=("Open",))
    for result in ("fail", "pass", "fail"):
        run(client, case, [result])
    html = client.get(f"/tests/{case.id}").get_data(as_text=True)
    history = html[html.index('id="history"') :]
    assert history.index("#3") < history.index("#2") < history.index("#1")
    assert history.count("status-failed") == 2 and history.count("status-passed") == 1


def test_fr24_run_page_says_whether_it_decides_the_status(client):
    case = make_case(make_requirement(), steps=("Open",))
    run(client, case, ["fail"])
    run(client, case, ["pass"])
    older, newer = runs_of(case)
    assert b"a newer run decides" in client.get(f"/runs/{older.id}").data
    assert b"this is the latest run" in client.get(f"/runs/{newer.id}").data
    assert b"Run #1" in client.get(f"/runs/{older.id}").data


def test_fr24_old_runs_do_not_change_when_steps_are_edited(client):
    case = make_case(make_requirement())
    run(client, case, ["pass", "fail", "pass"])
    (old,) = runs_of(case)
    first, second, third = ordered(case)
    client.post(f"/steps/{first.id}/edit", data={"action": "Open v2", "expected": "new"})
    client.post(f"/steps/{third.id}/move", data={"direction": "up"})
    client.post(f"/steps/{second.id}/delete")
    client.post(f"/tests/{case.id}/steps", data={"action": "Extra", "expected": "x"})
    db.session.expire_all()
    assert [(r.position, r.action, r.result) for r in old.results] == [
        (1, "Open", "pass"),
        (2, "Pick", "fail"),
        (3, "Confirm", "pass"),
    ]
    html = client.get(f"/runs/{old.id}").get_data(as_text=True)
    assert "steps were changed after this run" in html and "Pick works" in html
    assert b"steps were changed after the last run" in client.get(f"/tests/{case.id}").data


def test_fr24_new_runs_never_change_earlier_runs(client):
    case = make_case(make_requirement(), steps=("Open",))
    run(client, case, ["fail"], notes=["broken"])
    run(client, case, ["pass"], notes=["fixed"])
    first, second = runs_of(case)
    assert (first.results[0].result, first.results[0].note) == ("fail", "broken")
    assert (second.results[0].result, second.results[0].note) == ("pass", "fixed")


# --- concurrency and integrity --------------------------------------------------------


def test_steps_changed_while_running_are_refused(client):
    case = make_case(make_requirement())
    fields = form_fields(client, case)  # QA opens the form ...
    first = ordered(case)[0]
    # ... and a business analyst edits a step before QA saves.
    client.post(f"/steps/{first.id}/edit", data={"action": "Changed", "expected": "x"})
    data = {**fields, "run_by": "x", **{f"result_{s.id}": "pass" for s in ordered(case)}}
    response = client.post(f"/tests/{case.id}/run", data=data)
    assert response.status_code == 409
    assert b"steps were changed while you were running" in response.data
    assert b"Changed" in response.data  # the form shows the current steps
    assert runs_of(case) == []


def test_step_added_while_running_is_refused(client):
    case = make_case(make_requirement(), steps=("Open",))
    fields = form_fields(client, case)
    step = ordered(case)[0]
    client.post(f"/tests/{case.id}/steps", data={"action": "New", "expected": "x"})
    data = {**fields, "run_by": "x", f"result_{step.id}": "pass"}
    assert client.post(f"/tests/{case.id}/run", data=data).status_code == 409
    assert runs_of(case) == []


def test_same_form_sent_twice_saves_one_run(client):
    case = make_case(make_requirement(), steps=("Open",))
    fields = form_fields(client, case)
    step = ordered(case)[0]
    data = {**fields, "run_by": "x", f"result_{step.id}": "pass"}
    assert client.post(f"/tests/{case.id}/run", data=data).status_code == 302
    again = client.post(f"/tests/{case.id}/run", data=data, follow_redirects=True)
    assert b"This run was already saved." in again.data
    assert len(runs_of(case)) == 1


def send(app, case, fields, run_by="x", result="pass"):
    """Send a run form from a browser whose session does not know the form's key yet:
    what the server sees when two copies of one form arrive at the same moment."""
    data = {**fields, "run_by": run_by, f"result_{ordered(case)[0].id}": result}
    return edit_client(app).post(f"/tests/{case.id}/run", data=data, follow_redirects=True)


def test_two_copies_of_one_form_at_once_save_one_run(app, client):
    case = make_case(make_requirement(), steps=("Open",))
    for saved in (1, 2):  # the first run of a test, and a later one
        fields = form_fields(client, case)
        assert b"Run saved" in send(app, case, fields).data
        assert b"This run was already saved." in send(app, case, fields).data
        assert len(runs_of(case)) == saved


def test_running_a_test_again_with_the_same_results_saves_a_new_run(client):
    case = make_case(make_requirement(), steps=("Open",))
    for _ in range(3):
        assert run(client, case, ["pass"]).status_code == 302
    assert len(runs_of(case)) == 3


def test_different_tester_or_result_since_the_form_was_opened_is_saved(app, client):
    case = make_case(make_requirement(), steps=("Open",))
    fields = form_fields(client, case)  # everyone opened the form at the same time
    send(app, case, fields, run_by="Ayse")
    send(app, case, fields, run_by="Mehmet")
    send(app, case, fields, run_by="Ayse", result="fail")
    assert len(runs_of(case)) == 3


@pytest.mark.parametrize("last_run", ["", "abc", "\u00b2", "999999"])
def test_unknown_last_run_never_blocks_a_run(app, client, last_run):
    case = make_case(make_requirement(), steps=("Open",))
    send(app, case, form_fields(client, case))
    fields = {**form_fields(client, case), "last_run": last_run}
    assert b"Run saved" in send(app, case, fields).data


def test_fingerprint_changes_with_every_kind_of_step_change(app):
    case = make_case(make_requirement())
    steps = sorted(case.steps, key=lambda s: s.position)
    before = steps_fingerprint(steps)
    steps[0].expected = "other"
    assert steps_fingerprint(steps) != before
    steps[0].expected = "Open works"
    assert steps_fingerprint(steps) == before
    assert steps_fingerprint(steps[::-1]) != before  # moved
    assert steps_fingerprint(steps[:2]) != before  # removed


def test_run_form_submit_button_sends_once(client):
    case = make_case(make_requirement(), steps=("Open",))
    assert b"data-once" in client.get(f"/tests/{case.id}/run").data


# --- traceability --------------------------------------------------------------------


def test_traceability_shows_epic_requirement_test_and_step_results(client):
    req = make_requirement()
    case = make_case(req)
    make_sprint(req.epic.project, [req])
    run(client, case, ["pass", "fail", ""])
    html = client.get(f"/projects/{req.epic.project.id}/traceability").get_data(as_text=True)
    html = html[html.index("<h1>") :]
    for text in ("Booking", "FR-01", "Book a slot", "Sprint 1", "dot-pass", "dot-fail", "dot-none"):
        assert text in html
    assert html.index("Booking") < html.index("FR-01") < html.index("Book a slot")


def test_traceability_unknown_project_is_404(client):
    assert client.get("/projects/999/traceability").status_code == 404


# --- end to end: the demo flow from the briefing, through the real pages --------------


def test_demo_flow_through_the_pages(client):
    def new_id(response):
        return int(response.headers["Location"].rstrip("/").split("/")[-1])

    pid = new_id(client.post("/projects/new", data={"name": "Clinic"}))
    client.post(f"/projects/{pid}/epics", data={"title": "Booking", "priority": "High"})
    epic_id = db.session.scalar(db.select(Epic.id))
    rid = new_id(
        client.post(
            f"/projects/{pid}/requirements/new",
            data={"epic_id": epic_id, "code": "FR-01", "title": "Book", "acceptance_criteria": "A"},
        )
    )
    cid = new_id(client.post(f"/requirements/{rid}/tests/new", data={"title": "Book a slot"}))
    for action in ("Open", "Pick", "Confirm"):
        client.post(f"/tests/{cid}/steps", data={"action": action, "expected": "ok"})
    sid = new_id(client.post(f"/projects/{pid}/sprints/new", data={"name": "Sprint 1"}))
    client.post(f"/sprints/{sid}/requirements", data={"requirement_ids": [rid]})
    client.post(f"/sprints/{sid}/state", data={"to": "Active"})
    case, sprint = db.session.get(TestCase, cid), db.session.get(Sprint, sid)

    run(client, case, ["pass", "fail", "pass"])
    assert column_of(board_html(client, sprint, fragment=True), "FR-01") == "failed"
    run(client, case, ["pass", "pass", "pass"])
    assert column_of(board_html(client, sprint, fragment=True), "FR-01") == "verified"
    assert progress_key(board_html(client, sprint)) == "1 verified 0 failed 0 waiting 1 total"
    assert len(runs_of(case)) == 2


def test_status_is_never_stored(app):
    """Regression guard: no status column exists, so nothing can go stale."""
    for model in (TestCase, Requirement, Sprint, TestRun):
        assert "status" not in model.__table__.columns
    assert "result" in StepResult.__table__.columns  # only the raw step result is stored
