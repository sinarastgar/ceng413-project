"""Block C · Test cases and test steps (FR-09 – FR-13)."""

import pytest

from app.db import db
from app.models import Epic, Project, Requirement, StepResult, TestCase, TestRun, TestStep
from app.views.testcases import copy_test_case, renumber

# --- helpers -------------------------------------------------------------------------


def make_requirement(project_name="Clinic", code="FR-01", archived_epic=False, project=None):
    project = project or Project(name=project_name)
    epic = Epic(project=project, title="Booking", priority="High", archived=archived_epic)
    req = Requirement(epic=epic, code=code, title=f"Requirement {code}", acceptance_criteria="AC")
    db.session.add(req)
    db.session.commit()
    return req


def make_case(req, title="Book a slot", steps=()):
    case = TestCase(requirement=req, title=title, preconditions="Patient is logged in")
    case.steps = [
        TestStep(position=i, action=a, expected=f"{a} works") for i, a in enumerate(steps, 1)
    ]
    db.session.add(case)
    db.session.commit()
    return case


def actions(case):
    db.session.refresh(case)
    return [s.action for s in sorted(case.steps, key=lambda s: s.position)]


def positions(case):
    db.session.refresh(case)
    return sorted(s.position for s in case.steps)


def all_cases():
    return db.session.scalars(db.select(TestCase).order_by(TestCase.id)).all()


# --- FR-09 create a test case linked to a requirement ----------------------------------


def test_fr09_create_test_case_linked_to_requirement(client):
    req = make_requirement()
    response = client.post(
        f"/requirements/{req.id}/tests/new",
        data={"title": "Book a free slot", "preconditions": "A free slot exists"},
    )
    assert response.status_code == 302
    case = all_cases()[0]
    assert (case.title, case.preconditions, case.requirement_id) == (
        "Book a free slot",
        "A free slot exists",
        req.id,
    )
    assert response.headers["Location"].endswith(f"/tests/{case.id}")


def test_fr09_new_test_case_shows_on_requirement_page(client):
    req = make_requirement()
    case = make_case(req)
    html = client.get(f"/requirements/{req.id}").get_data(as_text=True)
    assert f"/tests/{case.id}" in html
    assert f"/requirements/{req.id}/tests/new" in html


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"title": "   "}, b"This field is required."),
        ({"title": "t" * 201}, b"Use at most 200 characters."),
        ({"title": "Ok", "preconditions": "p" * 5001}, b"Use at most 5000 characters."),
    ],
)
def test_fr09_invalid_test_case_is_rejected(client, data, message):
    req = make_requirement()
    response = client.post(f"/requirements/{req.id}/tests/new", data=data)
    assert response.status_code == 400
    assert message in response.data
    assert all_cases() == []


def test_fr09_unknown_requirement_is_404(client):
    assert client.get("/requirements/999/tests/new").status_code == 404
    assert client.post("/requirements/999/tests/new", data={"title": "x"}).status_code == 404


def test_fr09_requirement_in_archived_epic_gets_no_new_tests(client):
    req = make_requirement(archived_epic=True)
    assert client.post(f"/requirements/{req.id}/tests/new", data={"title": "x"}).status_code == 400
    assert all_cases() == []
    html = client.get(f"/requirements/{req.id}").get_data(as_text=True)
    assert f"/requirements/{req.id}/tests/new" not in html


def test_fr09_create_requires_csrf_token(app):
    app.config["CSRF_DISABLED"] = False
    req = make_requirement()
    response = app.test_client().post(f"/requirements/{req.id}/tests/new", data={"title": "x"})
    assert response.status_code == 400
    assert all_cases() == []


# --- FR-10 add ordered steps ---------------------------------------------------------


def test_fr10_steps_are_numbered_in_the_order_they_are_added(client):
    case = make_case(make_requirement())
    for action in ("Open the calendar", "Pick a free slot", "Confirm"):
        response = client.post(
            f"/tests/{case.id}/steps", data={"action": action, "expected": "ok"}
        )
        assert response.status_code == 302
    assert actions(case) == ["Open the calendar", "Pick a free slot", "Confirm"]
    assert positions(case) == [1, 2, 3]


def test_fr10_steps_are_shown_in_order(client):
    case = make_case(make_requirement(), steps=["First", "Second", "Third"])
    html = client.get(f"/tests/{case.id}").get_data(as_text=True)
    assert html.index("First") < html.index("Second") < html.index("Third")
    assert "Add step 4" in html


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"action": "", "expected": "ok"}, b"This field is required."),
        ({"action": "Do it", "expected": "  "}, b"This field is required."),
        ({"action": "a" * 2001, "expected": "ok"}, b"Use at most 2000 characters."),
    ],
)
def test_fr10_invalid_step_is_rejected(client, data, message):
    case = make_case(make_requirement())
    response = client.post(f"/tests/{case.id}/steps", data=data)
    assert response.status_code == 400
    assert message in response.data
    assert actions(case) == []


def test_fr10_step_for_unknown_test_case_is_404(client):
    assert client.post("/tests/999/steps", data={"action": "a", "expected": "b"}).status_code == 404


def test_fr10_new_step_goes_last_even_after_gaps(client):
    """Positions 1, 5, 9 (gaps) are renumbered; the new step becomes number 4."""
    case = make_case(make_requirement(), steps=["A", "B", "C"])
    for step, position in zip(sorted(case.steps, key=lambda s: s.position), (1, 5, 9), strict=True):
        step.position = position
    db.session.commit()
    client.post(f"/tests/{case.id}/steps", data={"action": "D", "expected": "ok"})
    assert actions(case) == ["A", "B", "C", "D"]
    assert positions(case) == [1, 2, 3, 4]


# --- FR-11 reorder, edit and delete steps --------------------------------------------


def step_at(case, position):
    db.session.refresh(case)
    return next(s for s in case.steps if s.position == position)


def test_fr11_move_step_up_and_down(client):
    case = make_case(make_requirement(), steps=["A", "B", "C"])
    client.post(f"/steps/{step_at(case, 3).id}/move", data={"direction": "up"})
    assert actions(case) == ["A", "C", "B"]
    client.post(f"/steps/{step_at(case, 1).id}/move", data={"direction": "down"})
    assert actions(case) == ["C", "A", "B"]
    assert positions(case) == [1, 2, 3]


def test_fr11_first_step_cannot_move_up_and_last_cannot_move_down(client):
    case = make_case(make_requirement(), steps=["A", "B"])
    response = client.post(
        f"/steps/{step_at(case, 1).id}/move", data={"direction": "up"}, follow_redirects=True
    )
    assert b"already first" in response.data
    client.post(f"/steps/{step_at(case, 2).id}/move", data={"direction": "down"})
    assert actions(case) == ["A", "B"]


@pytest.mark.parametrize("direction", ["", "left", "UP", "1"])
def test_fr11_wrong_direction_is_400(client, direction):
    case = make_case(make_requirement(), steps=["A", "B"])
    response = client.post(f"/steps/{step_at(case, 2).id}/move", data={"direction": direction})
    assert response.status_code == 400
    assert actions(case) == ["A", "B"]


def test_fr11_edit_step(client):
    case = make_case(make_requirement(), steps=["A", "B"])
    step = step_at(case, 2)
    assert b'B works' in client.get(f"/steps/{step.id}/edit").data
    response = client.post(
        f"/steps/{step.id}/edit", data={"action": "B2", "expected": "B2 works"}
    )
    assert response.status_code == 302
    assert (step.action, step.expected, step.position) == ("B2", "B2 works", 2)


def test_fr11_edit_step_validation(client):
    case = make_case(make_requirement(), steps=["A"])
    step = step_at(case, 1)
    response = client.post(f"/steps/{step.id}/edit", data={"action": "", "expected": "x"})
    assert response.status_code == 400
    assert step.action == "A"


def test_fr11_delete_asks_first_then_renumbers(client):
    case = make_case(make_requirement(), steps=["A", "B", "C"])
    step = step_at(case, 2)
    confirm = client.get(f"/steps/{step.id}/delete")
    assert confirm.status_code == 200 and b"Delete step 2?" in confirm.data
    assert actions(case) == ["A", "B", "C"]  # GET deletes nothing
    assert client.post(f"/steps/{step.id}/delete").status_code == 302
    assert actions(case) == ["A", "C"]
    assert positions(case) == [1, 2]
    assert db.session.get(TestStep, step.id) is None


def test_fr11_delete_page_mentions_renumbering_only_when_steps_follow(client):
    case = make_case(make_requirement(), steps=["A", "B"])
    assert b"move up by one" in client.get(f"/steps/{step_at(case, 1).id}/delete").data
    assert b"move up by one" not in client.get(f"/steps/{step_at(case, 2).id}/delete").data


def test_fr11_delete_requires_csrf_token(app):
    app.config["CSRF_DISABLED"] = False
    case = make_case(make_requirement(), steps=["A"])
    response = app.test_client().post(f"/steps/{step_at(case, 1).id}/delete")
    assert response.status_code == 400
    assert actions(case) == ["A"]


def test_fr11_unknown_step_is_404(client):
    assert client.post("/steps/999/move", data={"direction": "up"}).status_code == 404
    assert client.get("/steps/999/edit").status_code == 404
    assert client.post("/steps/999/delete").status_code == 404


def test_fr11_changing_steps_keeps_earlier_run_results(client):
    """Regression: run history keeps its own copy of each step."""
    case = make_case(make_requirement(), steps=["A", "B"])
    results = [
        StepResult(position=s.position, action=s.action, expected=s.expected, result="pass")
        for s in sorted(case.steps, key=lambda s: s.position)
    ]
    db.session.add(TestRun(test_case=case, results=results))
    db.session.commit()
    run = case.runs[0]
    client.post(f"/steps/{step_at(case, 1).id}/edit", data={"action": "A2", "expected": "x"})
    client.post(f"/steps/{step_at(case, 2).id}/delete")
    db.session.refresh(run)
    assert [(r.position, r.action, r.result) for r in run.results] == [
        (1, "A", "pass"),
        (2, "B", "pass"),
    ]
    assert case.status == "passed"  # status still comes from the latest run


def test_fr11_renumber_is_stable_for_equal_positions(app):
    """Two steps saved with the same position keep their creation order."""
    case = make_case(make_requirement(), steps=["A", "B", "C"])
    for step in case.steps:
        step.position = 1
    renumber(case)
    db.session.commit()
    assert actions(case) == ["A", "B", "C"]
    assert positions(case) == [1, 2, 3]


# --- FR-12 edit a test case ----------------------------------------------------------


def edit_data(case, **fields):
    data = {
        "title": case.title,
        "preconditions": case.preconditions,
        "requirement_id": str(case.requirement_id),
    }
    data.update(fields)
    return data


def test_fr12_edit_title_and_preconditions(client):
    case = make_case(make_requirement())
    form = client.get(f"/tests/{case.id}/edit").get_data(as_text=True)
    assert 'value="Book a slot"' in form and "Patient is logged in" in form
    response = client.post(
        f"/tests/{case.id}/edit",
        data=edit_data(case, title="Book a slot twice", preconditions="Two free slots"),
    )
    assert response.status_code == 302
    assert (case.title, case.preconditions) == ("Book a slot twice", "Two free slots")


def test_fr12_relink_to_another_requirement_of_the_same_project(client):
    first = make_requirement(code="FR-01")
    second = make_requirement(code="FR-02", project=first.epic.project)
    case = make_case(first, steps=["A"])
    client.post(f"/tests/{case.id}/edit", data=edit_data(case, requirement_id=str(second.id)))
    assert case.requirement_id == second.id
    assert actions(case) == ["A"]


def test_fr12_cannot_link_to_a_requirement_of_another_project(client):
    case = make_case(make_requirement("Clinic"))
    foreign = make_requirement("Shop", code="FR-09")
    response = client.post(
        f"/tests/{case.id}/edit", data=edit_data(case, requirement_id=str(foreign.id))
    )
    assert response.status_code == 400
    assert b"Pick a requirement of this project." in response.data
    db.session.refresh(case)
    assert case.requirement.epic.project.name == "Clinic"


@pytest.mark.parametrize("bad_id", ["", "abc", "999", "-1", "1.5"])
def test_fr12_invalid_requirement_reference_is_rejected(client, bad_id):
    req = make_requirement()
    case = make_case(req)
    response = client.post(f"/tests/{case.id}/edit", data=edit_data(case, requirement_id=bad_id))
    assert response.status_code == 400
    assert case.requirement_id == req.id


def test_fr12_cannot_move_to_requirement_in_archived_epic(client):
    req = make_requirement()
    archived = make_requirement(code="FR-02", archived_epic=True, project=req.epic.project)
    case = make_case(req)
    response = client.post(
        f"/tests/{case.id}/edit", data=edit_data(case, requirement_id=str(archived.id))
    )
    assert response.status_code == 400
    assert case.requirement_id == req.id


def test_fr12_can_still_edit_a_test_whose_epic_was_archived(client):
    req = make_requirement()
    case = make_case(req)
    req.epic.archived = True
    db.session.commit()
    response = client.post(f"/tests/{case.id}/edit", data=edit_data(case, title="Renamed"))
    assert response.status_code == 302
    assert case.title == "Renamed"


def test_fr12_title_is_required(client):
    case = make_case(make_requirement())
    assert client.post(f"/tests/{case.id}/edit", data=edit_data(case, title="")).status_code == 400
    assert case.title == "Book a slot"


def test_fr12_unknown_test_case_is_404(client):
    assert client.get("/tests/999").status_code == 404
    assert client.get("/tests/999/edit").status_code == 404


# --- FR-13 copy a test case with its steps -------------------------------------------


def copy_data(case, **fields):
    data = {"title": f"{case.title} (copy)", "requirement_id": str(case.requirement_id)}
    data.update(fields)
    return data


def test_fr13_copy_has_the_same_steps_in_the_same_order(client):
    case = make_case(make_requirement(), steps=["Open", "Pick", "Confirm"])
    response = client.post(f"/tests/{case.id}/copy", data=copy_data(case))
    assert response.status_code == 302
    original, copy = all_cases()
    assert response.headers["Location"].endswith(f"/tests/{copy.id}")
    assert copy.title == "Book a slot (copy)"
    assert copy.preconditions == original.preconditions
    assert copy.requirement_id == original.requirement_id
    assert actions(copy) == actions(original) == ["Open", "Pick", "Confirm"]
    assert positions(copy) == [1, 2, 3]


def test_fr13_copied_steps_are_independent(client):
    case = make_case(make_requirement(), steps=["Open", "Pick"])
    client.post(f"/tests/{case.id}/copy", data=copy_data(case))
    original, copy = all_cases()
    assert {s.id for s in original.steps}.isdisjoint({s.id for s in copy.steps})
    # Change the copy: the original does not change.
    client.post(f"/steps/{step_at(copy, 1).id}/edit", data={"action": "Open v2", "expected": "x"})
    client.post(f"/tests/{copy.id}/steps", data={"action": "Extra", "expected": "x"})
    assert actions(original) == ["Open", "Pick"]
    # Change the original: the copy does not change.
    client.post(f"/steps/{step_at(original, 1).id}/delete")
    client.post(f"/steps/{step_at(original, 1).id}/move", data={"direction": "down"})
    assert actions(copy) == ["Open v2", "Pick", "Extra"]


def test_fr13_copy_does_not_copy_run_history(client):
    case = make_case(make_requirement(), steps=["A"])
    run = TestRun(test_case=case)
    run.results = [StepResult(position=1, action="A", result="fail")]
    db.session.add(run)
    db.session.commit()
    client.post(f"/tests/{case.id}/copy", data=copy_data(case))
    original, copy = all_cases()
    assert (original.status, copy.status) == ("failed", "not_run")
    assert copy.runs == []


def test_fr13_copy_to_another_requirement_of_the_same_project(client):
    first = make_requirement(code="FR-01")
    second = make_requirement(code="FR-02", project=first.epic.project)
    case = make_case(first, steps=["A"])
    client.post(f"/tests/{case.id}/copy", data=copy_data(case, requirement_id=str(second.id)))
    copy = all_cases()[1]
    assert copy.requirement_id == second.id
    assert len(first.test_cases) == 1 and len(second.test_cases) == 1


def test_fr13_cannot_copy_into_another_project(client):
    case = make_case(make_requirement("Clinic"), steps=["A"])
    foreign = make_requirement("Shop", code="FR-09")
    response = client.post(
        f"/tests/{case.id}/copy", data=copy_data(case, requirement_id=str(foreign.id))
    )
    assert response.status_code == 400
    assert len(all_cases()) == 1


def test_fr13_copy_form_suggests_a_title_that_fits(client):
    case = make_case(make_requirement(), title="T" * 200)
    html = client.get(f"/tests/{case.id}/copy").get_data(as_text=True)
    suggested = "T" * 193 + " (copy)"
    assert f'value="{suggested}"' in html and len(suggested) == 200


def test_fr13_copy_title_is_required(client):
    case = make_case(make_requirement(), steps=["A"])
    assert client.post(f"/tests/{case.id}/copy", data=copy_data(case, title="")).status_code == 400
    assert len(all_cases()) == 1


def test_fr13_copy_of_a_test_case_without_steps(client):
    case = make_case(make_requirement())
    client.post(f"/tests/{case.id}/copy", data=copy_data(case))
    assert actions(all_cases()[1]) == []


def test_fr13_copy_function_renumbers_gapped_steps(app):
    case = make_case(make_requirement(), steps=["A", "B"])
    for step, position in zip(sorted(case.steps, key=lambda s: s.position), (3, 7), strict=True):
        step.position = position
    copy = copy_test_case(case, "Copy", case.requirement)
    db.session.commit()
    assert positions(copy) == [1, 2] and actions(copy) == ["A", "B"]


# --- regression: earlier blocks still work with test cases ---------------------------


def test_requirement_status_follows_its_test_cases(client):
    req = make_requirement()
    passing = make_case(req, title="Pass", steps=["A"])
    run = TestRun(test_case=passing)
    run.results = [StepResult(position=1, action="A", result="pass")]
    db.session.add(run)
    db.session.commit()
    assert req.status == "verified"
    client.post(f"/tests/{passing.id}/copy", data=copy_data(passing))
    db.session.refresh(req)
    assert req.status == "waiting"  # the copy has not run yet (FR-21 rule)


def test_user_text_in_steps_is_escaped(client):
    case = make_case(make_requirement())
    client.post(
        f"/tests/{case.id}/steps", data={"action": "<img src=x onerror=alert(1)>", "expected": "x"}
    )
    html = client.get(f"/tests/{case.id}").get_data(as_text=True)
    assert "<img src=x" not in html and "&lt;img src=x" in html
