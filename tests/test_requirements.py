"""Block B · Functional requirements (FR-05 – FR-08)."""

import pytest

from app.db import db
from app.models import Epic, Project, Requirement, Sprint, StepResult, TestCase, TestRun
from app.views.requirements import RequirementFilter, apply_filter

CRITERIA = "Given a patient\nwhen they book a free slot\nthen the slot is reserved"


# --- helpers -------------------------------------------------------------------------


def make_project(name="Clinic"):
    project = Project(name=name)
    db.session.add(project)
    db.session.commit()
    return project


def make_epic(project, title="Booking", priority="High", archived=False):
    epic = Epic(project=project, title=title, priority=priority, archived=archived)
    db.session.add(epic)
    db.session.commit()
    return epic


def make_requirement(epic, code="FR-01", title="Book a slot"):
    req = Requirement(epic=epic, code=code, title=title, acceptance_criteria=CRITERIA)
    db.session.add(req)
    db.session.commit()
    return req


def add_test(req, title="Book happy path", results=None):
    """A test case linked to `req`; `results` (e.g. ["pass", "fail"]) adds one run."""
    case = TestCase(requirement=req, title=title)
    db.session.add(case)
    if results is not None:
        run = TestRun(test_case=case)
        run.results = [
            StepResult(position=i, action=f"step {i}", result=r) for i, r in enumerate(results, 1)
        ]
        db.session.add(run)
    db.session.commit()
    return case


def form(epic, **fields):
    data = {
        "epic_id": str(epic.id),
        "code": "FR-01",
        "title": "Book a slot",
        "description": "",
        "acceptance_criteria": CRITERIA,
    }
    data.update(fields)
    return data


def all_requirements():
    return db.session.scalars(db.select(Requirement).order_by(Requirement.id)).all()


# --- FR-05 create --------------------------------------------------------------------


def test_fr05_create_requirement_under_epic(client):
    epic = make_epic(make_project())
    response = client.post(f"/projects/{epic.project_id}/requirements/new", data=form(epic))
    assert response.status_code == 302
    req = all_requirements()[0]
    assert (req.code, req.title, req.epic_id) == ("FR-01", "Book a slot", epic.id)
    assert req.acceptance_criteria == CRITERIA
    assert response.headers["Location"].endswith(f"/requirements/{req.id}")


def test_fr05_code_is_stored_in_upper_case(client):
    epic = make_epic(make_project())
    client.post(f"/projects/{epic.project_id}/requirements/new", data=form(epic, code="fr-7"))
    assert all_requirements()[0].code == "FR-7"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("code", "  ", b"This field is required."),
        ("title", "", b"This field is required."),
        ("acceptance_criteria", "", b"This field is required."),
        ("code", "FR 05", b"Use letters, digits"),
        ("code", "X" * 21, b"Use at most 20 characters."),
        ("title", "t" * 201, b"Use at most 200 characters."),
    ],
)
def test_fr05_invalid_input_is_rejected(client, field, value, message):
    epic = make_epic(make_project())
    response = client.post(
        f"/projects/{epic.project_id}/requirements/new", data=form(epic, **{field: value})
    )
    assert response.status_code == 400
    assert message in response.data
    assert all_requirements() == []


def test_fr05_code_must_be_unique_in_the_project(client):
    project = make_project()
    epic = make_epic(project)
    make_requirement(make_epic(project, title="Billing"), code="FR-01")
    response = client.post(
        f"/projects/{project.id}/requirements/new", data=form(epic, code="fr-01")
    )
    assert response.status_code == 400
    assert b"FR-01 is already used in this project." in response.data
    assert len(all_requirements()) == 1


def test_fr05_same_code_is_allowed_in_another_project(client):
    make_requirement(make_epic(make_project("Shop")), code="FR-01")
    epic = make_epic(make_project("Clinic"))
    response = client.post(f"/projects/{epic.project_id}/requirements/new", data=form(epic))
    assert response.status_code == 302
    assert len(all_requirements()) == 2


def test_fr05_epic_of_another_project_is_rejected(client):
    project = make_project("Clinic")
    make_epic(project)
    other_epic = make_epic(make_project("Shop"))
    response = client.post(f"/projects/{project.id}/requirements/new", data=form(other_epic))
    assert response.status_code == 400
    assert b"Pick an epic of this project." in response.data


def test_fr05_archived_epic_gets_no_new_requirements(client):
    project = make_project()
    make_epic(project, title="Billing")
    epic = make_epic(project, archived=True)
    response = client.post(f"/projects/{project.id}/requirements/new", data=form(epic))
    assert response.status_code == 400
    assert b"This epic is archived." in response.data
    assert all_requirements() == []


def test_fr05_post_without_active_epic_is_rejected(client):
    epic = make_epic(make_project(), archived=True)
    response = client.post(f"/projects/{epic.project_id}/requirements/new", data=form(epic))
    assert response.status_code == 400
    assert b"Add an epic first." in response.data
    assert all_requirements() == []


def test_fr05_form_suggests_the_next_code_and_preselects_the_epic(client):
    project = make_project()
    epic = make_epic(project)
    make_requirement(epic, code="FR-01")
    make_requirement(epic, code="FR-04")
    make_requirement(epic, code="LOGIN-1")
    page = client.get(f"/projects/{project.id}/requirements/new?epic={epic.id}")
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert 'value="FR-05"' in html
    assert f'value="{epic.id}" selected' in html


def test_fr05_project_without_active_epic_asks_for_one(client):
    project = make_project()
    page = client.get(f"/projects/{project.id}/requirements/new")
    assert b"Add an epic first." in page.data


def test_fr05_create_requires_csrf_token(app):
    app.config["CSRF_DISABLED"] = False  # the shared fixture turns CSRF off; turn it back on
    epic = make_epic(make_project())
    response = app.test_client().post(
        f"/projects/{epic.project_id}/requirements/new", data=form(epic)
    )
    assert response.status_code == 400
    assert all_requirements() == []


# --- FR-06 edit ----------------------------------------------------------------------


def test_fr06_edit_requirement_and_acceptance_criteria(client):
    epic = make_epic(make_project())
    req = make_requirement(epic)
    new_criteria = "Given a booked slot\nwhen the patient cancels\nthen the slot is free again"
    response = client.post(
        f"/requirements/{req.id}/edit",
        data=form(epic, title="Book or cancel a slot", acceptance_criteria=new_criteria),
    )
    assert response.status_code == 302
    assert (req.title, req.acceptance_criteria) == ("Book or cancel a slot", new_criteria)


def test_fr06_move_requirement_to_another_epic(client):
    project = make_project()
    req = make_requirement(make_epic(project, title="Booking"))
    billing = make_epic(project, title="Billing")
    client.post(f"/requirements/{req.id}/edit", data=form(billing))
    assert req.epic_id == billing.id


def test_fr06_keeping_own_code_is_fine_but_taking_another_is_not(client):
    epic = make_epic(make_project())
    first = make_requirement(epic, code="FR-01")
    make_requirement(epic, code="FR-02", title="Cancel")
    assert client.post(f"/requirements/{first.id}/edit", data=form(epic)).status_code == 302
    response = client.post(f"/requirements/{first.id}/edit", data=form(epic, code="FR-02"))
    assert response.status_code == 400
    assert first.code == "FR-01"


def test_fr06_requirement_can_stay_in_its_archived_epic(client):
    epic = make_epic(make_project())
    req = make_requirement(epic)
    epic.archived = True
    db.session.commit()
    response = client.post(f"/requirements/{req.id}/edit", data=form(epic, title="Renamed"))
    assert response.status_code == 302
    assert req.title == "Renamed"


def test_fr06_edit_form_is_filled_with_current_values(client):
    req = make_requirement(make_epic(make_project()))
    html = client.get(f"/requirements/{req.id}/edit").get_data(as_text=True)
    assert 'value="FR-01"' in html and "Given a patient" in html


def test_fr06_unknown_requirement_returns_404(client):
    assert client.get("/requirements/999/edit").status_code == 404
    assert client.get("/requirements/999").status_code == 404


# --- FR-07 filter --------------------------------------------------------------------


@pytest.fixture
def clinic(client):
    """Four requirements with different epics, priorities, statuses and sprints."""
    project = make_project()
    booking = make_epic(project, title="Booking", priority="High")
    billing = make_epic(project, title="Billing", priority="Low")
    old = make_epic(project, title="Old", priority="High", archived=True)
    verified = make_requirement(booking, code="FR-01", title="Verified one")
    add_test(verified, results=["pass", "pass"])
    failed = make_requirement(booking, code="FR-02", title="Failed one")
    add_test(failed, results=["pass", "fail"])
    waiting = make_requirement(billing, code="FR-03", title="Waiting one")
    hidden = make_requirement(old, code="FR-04", title="Hidden one")
    sprint = Sprint(project=project, name="Sprint 1")
    sprint.requirements = [verified, waiting]
    db.session.add(sprint)
    db.session.commit()
    return {
        "project": project,
        "booking": booking,
        "old": old,
        "sprint": sprint,
        "reqs": [verified, failed, waiting, hidden],
    }


def codes(client, project, query=""):
    html = client.get(f"/projects/{project.id}/requirements{query}").get_data(as_text=True)
    return [code for code in ("FR-01", "FR-02", "FR-03", "FR-04") if f">{code}</a>" in html]


def test_fr07_default_list_hides_archived_epics(client, clinic):
    assert codes(client, clinic["project"]) == ["FR-01", "FR-02", "FR-03"]


def test_fr07_filter_by_epic(client, clinic):
    assert codes(client, clinic["project"], f"?epic={clinic['booking'].id}") == ["FR-01", "FR-02"]
    assert codes(client, clinic["project"], f"?epic={clinic['old'].id}") == ["FR-04"]


def test_fr07_filter_by_priority(client, clinic):
    assert codes(client, clinic["project"], "?priority=Low") == ["FR-03"]


@pytest.mark.parametrize(
    ("status", "expected"),
    [("verified", ["FR-01"]), ("failed", ["FR-02"]), ("waiting", ["FR-03"])],
)
def test_fr07_filter_by_derived_status(client, clinic, status, expected):
    assert codes(client, clinic["project"], f"?status={status}") == expected


def test_fr07_filter_by_sprint_and_by_no_sprint(client, clinic):
    project, sprint = clinic["project"], clinic["sprint"]
    assert codes(client, project, f"?sprint={sprint.id}") == ["FR-01", "FR-03"]
    assert codes(client, project, "?sprint=none") == ["FR-02"]


def test_fr07_filters_combine(client, clinic):
    epic_id, sprint_id = clinic["booking"].id, clinic["sprint"].id
    query = f"?epic={epic_id}&priority=High&status=verified&sprint={sprint_id}"
    assert codes(client, clinic["project"], query) == ["FR-01"]
    assert codes(client, clinic["project"], "?priority=Low&status=failed") == []


def test_fr07_empty_result_says_so(client, clinic):
    html = client.get(f"/projects/{clinic['project'].id}/requirements?priority=Medium")
    assert b"No requirement matches these filters." in html.data


@pytest.mark.parametrize(
    "query",
    ["?epic=abc", "?epic=999", "?priority=Urgent", "?status=done", "?sprint=999", "?sprint=-1"],
)
def test_fr07_wrong_filter_value_is_a_400(client, clinic, query):
    assert client.get(f"/projects/{clinic['project'].id}/requirements{query}").status_code == 400


def test_fr07_epic_of_another_project_is_a_400(client, clinic):
    other_epic = make_epic(make_project("Shop"))
    url = f"/projects/{clinic['project'].id}/requirements?epic={other_epic.id}"
    assert client.get(url).status_code == 400


def test_fr07_apply_filter_without_http(clinic):
    """The filter is a plain function, so it can be checked without a request."""
    reqs = clinic["reqs"]
    assert [r.code for r in apply_filter(reqs, RequirementFilter())] == ["FR-01", "FR-02", "FR-03"]
    wanted = RequirementFilter(priority="High", status="failed")
    assert [r.code for r in apply_filter(reqs, wanted)] == ["FR-02"]
    assert RequirementFilter().active is False and wanted.active is True


# --- FR-08 linked tests --------------------------------------------------------------


def test_fr08_detail_shows_criteria_and_linked_tests(client):
    req = make_requirement(make_epic(make_project()))
    add_test(req, title="Book happy path", results=["pass", "pass"])
    add_test(req, title="Book a taken slot", results=["pass", "fail"])
    add_test(req, title="Book without login")
    html = client.get(f"/requirements/{req.id}").get_data(as_text=True)
    assert "Given a patient" in html
    for title in ("Book happy path", "Book a taken slot", "Book without login"):
        assert title in html
    assert 'status-passed">Passed' in html
    assert 'status-failed">Failed' in html
    assert 'status-not_run">Not run' in html
    # One linked test failed, so the requirement is failed (FR-21 rule).
    assert 'status-failed">Failed</span></dd>' in html


def test_fr08_latest_run_decides_the_test_status(client):
    req = make_requirement(make_epic(make_project()))
    case = add_test(req, results=["fail"])
    rerun = TestRun(test_case=case)
    rerun.results = [StepResult(position=1, action="step 1", result="pass")]
    db.session.add(rerun)
    db.session.commit()
    db.session.expire_all()
    html = client.get(f"/requirements/{req.id}").get_data(as_text=True)
    assert 'status-verified">Verified' in html


def test_fr08_requirement_without_tests_is_waiting(client):
    req = make_requirement(make_epic(make_project()))
    html = client.get(f"/requirements/{req.id}").get_data(as_text=True)
    assert "No tests are linked to this requirement yet" in html
    assert 'status-waiting">Waiting for tests' in html


def test_fr08_user_text_is_escaped(client):
    epic = make_epic(make_project())
    client.post(
        f"/projects/{epic.project_id}/requirements/new",
        data=form(epic, title="<script>alert(1)</script>"),
    )
    html = client.get(f"/requirements/{all_requirements()[0].id}").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_project_page_links_to_requirements(client):
    epic = make_epic(make_project())
    html = client.get(f"/projects/{epic.project_id}").get_data(as_text=True)
    assert f"/projects/{epic.project_id}/requirements" in html
    assert f"/requirements/new?epic={epic.id}" in html
