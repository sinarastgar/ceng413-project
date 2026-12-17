"""Block D · Sprints (FR-14 – FR-17)."""

from datetime import date

import pytest

from app.db import db
from app.models import Epic, Project, Requirement, Sprint, StepResult, TestCase, TestRun, TestStep
from app.views.sprints import ACTIVE, CLOSED, PLANNED, next_state, transition_error

# --- helpers -------------------------------------------------------------------------


def make_project(name="Clinic", archived=False):
    project = Project(name=name, archived=archived)
    db.session.add(project)
    db.session.commit()
    return project


def make_requirement(project, code="FR-01", archived_epic=False):
    epic = Epic(project=project, title=f"Epic {code}", priority="High", archived=archived_epic)
    req = Requirement(epic=epic, code=code, title=f"Requirement {code}", acceptance_criteria="AC")
    db.session.add(req)
    db.session.commit()
    return req


def make_sprint(project, name="Sprint 1", state=PLANNED, requirements=()):
    sprint = Sprint(project=project, name=name, state=state, requirements=list(requirements))
    db.session.add(sprint)
    db.session.commit()
    return sprint


def all_sprints():
    return db.session.scalars(db.select(Sprint).order_by(Sprint.id)).all()


def codes(sprint):
    db.session.refresh(sprint)
    return [req.code for req in sprint.requirements]


def state_of(sprint):
    db.session.refresh(sprint)
    return sprint.state


# --- FR-17 rules as pure functions ---------------------------------------------------


@pytest.mark.parametrize(
    ("state", "expected"), [(PLANNED, ACTIVE), (ACTIVE, CLOSED), (CLOSED, None)]
)
def test_fr17_next_state(state, expected):
    assert next_state(state) == expected


@pytest.mark.parametrize(
    ("state", "target"),
    [
        (PLANNED, CLOSED),
        (PLANNED, PLANNED),
        (ACTIVE, PLANNED),
        (ACTIVE, ACTIVE),
        (CLOSED, PLANNED),
        (CLOSED, ACTIVE),
        (CLOSED, CLOSED),
    ],
)
def test_fr17_only_forward_one_step(state, target):
    sprint = Sprint(name="S", state=state, requirements=[Requirement(code="FR-01")])
    assert "cannot become" in transition_error(sprint, target, active_sprint=None)


def test_fr17_allowed_moves_have_no_error():
    req = Requirement(code="FR-01")
    assert transition_error(Sprint(id=1, state=PLANNED, requirements=[req]), ACTIVE, None) is None
    assert transition_error(Sprint(id=1, state=ACTIVE, requirements=[]), CLOSED, None) is None


# --- FR-14 create and edit a sprint --------------------------------------------------


def test_fr14_create_sprint_starts_planned(client):
    project = make_project()
    response = client.post(
        f"/projects/{project.id}/sprints/new",
        data={"name": "Sprint 1", "start_date": "2026-12-14", "end_date": "2026-12-18"},
    )
    assert response.status_code == 302
    sprint = all_sprints()[0]
    assert response.headers["Location"].endswith(f"/sprints/{sprint.id}")
    assert (sprint.name, sprint.state, sprint.project_id) == ("Sprint 1", PLANNED, project.id)
    assert (sprint.start_date, sprint.end_date) == (date(2026, 12, 14), date(2026, 12, 18))


def test_fr14_dates_are_optional(client):
    project = make_project()
    client.post(f"/projects/{project.id}/sprints/new", data={"name": "Sprint 1"})
    sprint = all_sprints()[0]
    assert (sprint.start_date, sprint.end_date) == (None, None)


def test_fr14_sprint_list_and_project_link(client):
    project = make_project()
    sprint = make_sprint(project, requirements=[make_requirement(project)])
    html = client.get(f"/projects/{project.id}/sprints").get_data(as_text=True)
    assert f"/sprints/{sprint.id}" in html and "Planned" in html
    assert f"/projects/{project.id}/sprints" in client.get(f"/projects/{project.id}").get_data(
        as_text=True
    )


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"name": "  "}, b"This field is required."),
        ({"name": "s" * 121}, b"Use at most 120 characters."),
        ({"name": "S", "start_date": "14/12/2026"}, b"Use a date like 2026-12-21."),
        ({"name": "S", "end_date": "2026-02-30"}, b"Use a date like 2026-12-21."),
        (
            {"name": "S", "start_date": "2026-12-18", "end_date": "2026-12-14"},
            b"The end date must be on or after the start date.",
        ),
    ],
)
def test_fr14_invalid_sprint_is_rejected(client, data, message):
    project = make_project()
    response = client.post(f"/projects/{project.id}/sprints/new", data=data)
    assert response.status_code == 400
    assert message in response.data
    assert all_sprints() == []


def test_fr14_one_day_sprint_is_allowed(client):
    project = make_project()
    data = {"name": "S", "start_date": "2026-12-14", "end_date": "2026-12-14"}
    assert client.post(f"/projects/{project.id}/sprints/new", data=data).status_code == 302


def test_fr14_name_is_unique_inside_a_project_only(client):
    clinic, shop = make_project("Clinic"), make_project("Shop")
    make_sprint(clinic, name="Sprint 1")
    response = client.post(f"/projects/{clinic.id}/sprints/new", data={"name": " sprint 1 "})
    assert response.status_code == 400
    assert b"already has this name" in response.data
    response = client.post(f"/projects/{shop.id}/sprints/new", data={"name": "Sprint 1"})
    assert response.status_code == 302


def test_fr14_archived_project_gets_no_new_sprint(client):
    project = make_project(archived=True)
    assert client.post(f"/projects/{project.id}/sprints/new", data={"name": "S"}).status_code == 400
    assert all_sprints() == []
    html = client.get(f"/projects/{project.id}/sprints").get_data(as_text=True)
    assert f"/projects/{project.id}/sprints/new" not in html


def test_fr14_unknown_project_or_sprint_is_404(client):
    assert client.get("/projects/999/sprints").status_code == 404
    assert client.post("/projects/999/sprints/new", data={"name": "S"}).status_code == 404
    assert client.get("/sprints/999").status_code == 404
    assert client.get("/sprints/999/edit").status_code == 404


def test_fr14_create_requires_csrf_token(app):
    app.config["CSRF_DISABLED"] = False
    project = make_project()
    response = app.test_client().post(f"/projects/{project.id}/sprints/new", data={"name": "S"})
    assert response.status_code == 400
    assert all_sprints() == []


def test_fr14_edit_sprint(client):
    project = make_project()
    sprint = make_sprint(project)
    assert b'value="Sprint 1"' in client.get(f"/sprints/{sprint.id}/edit").data
    response = client.post(
        f"/sprints/{sprint.id}/edit",
        data={"name": "Sprint 1 (booking)", "start_date": "2026-12-14", "end_date": ""},
    )
    assert response.status_code == 302
    assert (sprint.name, sprint.start_date, sprint.end_date) == (
        "Sprint 1 (booking)",
        date(2026, 12, 14),
        None,
    )
    assert sprint.state == PLANNED


def test_fr14_edit_keeps_its_own_name_and_rejects_another(client):
    project = make_project()
    sprint = make_sprint(project, name="Sprint 1")
    make_sprint(project, name="Sprint 2")
    assert client.post(f"/sprints/{sprint.id}/edit", data={"name": "SPRINT 1"}).status_code == 302
    assert client.post(f"/sprints/{sprint.id}/edit", data={"name": "sprint 2"}).status_code == 400
    assert sprint.name == "SPRINT 1"


def test_fr14_closed_sprint_cannot_be_edited(client):
    sprint = make_sprint(make_project(), state=CLOSED)
    assert client.get(f"/sprints/{sprint.id}/edit").status_code == 400
    assert client.post(f"/sprints/{sprint.id}/edit", data={"name": "New"}).status_code == 400
    assert sprint.name == "Sprint 1"


# --- FR-15 add requirements to a sprint ----------------------------------------------


def test_fr15_add_several_requirements(client):
    project = make_project()
    reqs = [make_requirement(project, f"FR-0{i}") for i in (1, 2, 3)]
    sprint = make_sprint(project)
    html = client.get(f"/sprints/{sprint.id}").get_data(as_text=True)
    assert all(f'value="{req.id}"' in html for req in reqs)
    response = client.post(
        f"/sprints/{sprint.id}/requirements",
        data={"requirement_ids": [str(reqs[0].id), str(reqs[2].id)]},
    )
    assert response.status_code == 302
    assert codes(sprint) == ["FR-01", "FR-03"]
    html = client.get(f"/sprints/{sprint.id}").get_data(as_text=True)
    assert f'value="{reqs[0].id}"' not in html and f'value="{reqs[1].id}"' in html


def test_fr15_the_same_id_twice_is_added_once(client):
    project = make_project()
    req = make_requirement(project)
    sprint = make_sprint(project)
    client.post(f"/sprints/{sprint.id}/requirements", data={"requirement_ids": [req.id, req.id]})
    assert codes(sprint) == ["FR-01"]


def test_fr15_nothing_picked_is_400(client):
    project = make_project()
    make_requirement(project)
    sprint = make_sprint(project)
    response = client.post(f"/sprints/{sprint.id}/requirements", data={})
    assert response.status_code == 400
    assert b"Pick at least one requirement." in response.data


@pytest.mark.parametrize("kind", ["other_project", "archived_epic", "already_in", "abc", "999"])
def test_fr15_bad_pick_rejects_the_whole_request(client, kind):
    project = make_project()
    good = make_requirement(project, "FR-01")
    inside = make_requirement(project, "FR-02")
    sprint = make_sprint(project, requirements=[inside])
    bad = {
        "other_project": lambda: make_requirement(make_project("Shop"), "FR-09").id,
        "archived_epic": lambda: make_requirement(project, "FR-03", archived_epic=True).id,
        "already_in": lambda: inside.id,
        "abc": lambda: "abc",
        "999": lambda: 999,
    }[kind]()
    response = client.post(
        f"/sprints/{sprint.id}/requirements", data={"requirement_ids": [good.id, bad]}
    )
    assert response.status_code == 400
    assert b"Pick only requirements of this project" in response.data
    assert codes(sprint) == ["FR-02"]  # the good one was not added either


def test_fr15_requirement_can_be_in_a_closed_and_a_new_sprint(client):
    project = make_project()
    req = make_requirement(project)
    make_sprint(project, name="Sprint 1", state=CLOSED, requirements=[req])
    sprint2 = make_sprint(project, name="Sprint 2")
    client.post(f"/sprints/{sprint2.id}/requirements", data={"requirement_ids": [req.id]})
    db.session.refresh(req)
    assert sorted(s.name for s in req.sprints) == ["Sprint 1", "Sprint 2"]


def test_fr15_can_add_to_an_active_sprint(client):
    project = make_project()
    first, second = make_requirement(project, "FR-01"), make_requirement(project, "FR-02")
    sprint = make_sprint(project, state=ACTIVE, requirements=[first])
    client.post(f"/sprints/{sprint.id}/requirements", data={"requirement_ids": [second.id]})
    assert codes(sprint) == ["FR-01", "FR-02"]


def test_fr15_closed_sprint_gets_no_requirements(client):
    project = make_project()
    req = make_requirement(project)
    sprint = make_sprint(project, state=CLOSED)
    response = client.post(f"/sprints/{sprint.id}/requirements", data={"requirement_ids": [req.id]})
    assert response.status_code == 400
    assert codes(sprint) == []
    assert b"Add requirements" not in client.get(f"/sprints/{sprint.id}").data


def test_fr15_add_requires_csrf_token(app):
    app.config["CSRF_DISABLED"] = False
    project = make_project()
    req = make_requirement(project)
    sprint = make_sprint(project)
    response = app.test_client().post(
        f"/sprints/{sprint.id}/requirements", data={"requirement_ids": [req.id]}
    )
    assert response.status_code == 400
    assert codes(sprint) == []


# --- FR-16 remove a requirement from a sprint ----------------------------------------


def run_once(req, result="pass"):
    case = TestCase(requirement=req, title="T", steps=[TestStep(position=1, action="A")])
    results = [StepResult(position=1, action="A", result=result)]
    db.session.add(TestRun(test_case=case, results=results))
    db.session.commit()
    return case


def test_fr16_remove_requirement_keeps_its_tests_and_history(client):
    project = make_project()
    req, other = make_requirement(project, "FR-01"), make_requirement(project, "FR-02")
    case = run_once(req, "fail")
    sprint = make_sprint(project, state=ACTIVE, requirements=[req, other])
    response = client.post(f"/sprints/{sprint.id}/requirements/{req.id}/remove")
    assert response.status_code == 302
    assert codes(sprint) == ["FR-02"]
    db.session.refresh(req)
    assert db.session.get(Requirement, req.id) is not None
    assert [c.id for c in req.test_cases] == [case.id]
    assert [r.result for r in case.runs[0].results] == ["fail"]
    assert req.status == "failed" and req.sprints == []


def test_fr16_requirement_not_in_the_sprint_is_404(client):
    project = make_project()
    req = make_requirement(project)
    sprint = make_sprint(project)
    assert client.post(f"/sprints/{sprint.id}/requirements/{req.id}/remove").status_code == 404
    assert client.post(f"/sprints/{sprint.id}/requirements/999/remove").status_code == 404
    assert client.post(f"/sprints/999/requirements/{req.id}/remove").status_code == 404


def test_fr16_removing_from_one_sprint_leaves_the_other(client):
    project = make_project()
    req = make_requirement(project)
    closed = make_sprint(project, name="Sprint 1", state=CLOSED, requirements=[req])
    planned = make_sprint(project, name="Sprint 2", requirements=[req])
    client.post(f"/sprints/{planned.id}/requirements/{req.id}/remove")
    assert codes(planned) == [] and codes(closed) == ["FR-01"]


def test_fr16_closed_sprint_keeps_its_requirements(client):
    project = make_project()
    req = make_requirement(project)
    sprint = make_sprint(project, state=CLOSED, requirements=[req])
    assert client.post(f"/sprints/{sprint.id}/requirements/{req.id}/remove").status_code == 400
    assert codes(sprint) == ["FR-01"]
    assert b"/remove" not in client.get(f"/sprints/{sprint.id}").data


def test_fr16_remove_requires_csrf_token(app):
    app.config["CSRF_DISABLED"] = False
    project = make_project()
    req = make_requirement(project)
    sprint = make_sprint(project, requirements=[req])
    response = app.test_client().post(f"/sprints/{sprint.id}/requirements/{req.id}/remove")
    assert response.status_code == 400
    assert codes(sprint) == ["FR-01"]


# --- FR-17 sprint states -------------------------------------------------------------


def test_fr17_full_lifecycle(client):
    project = make_project()
    sprint = make_sprint(project, requirements=[make_requirement(project)])
    confirm = client.get(f"/sprints/{sprint.id}/state?to=Active")
    assert confirm.status_code == 200 and b"Start" in confirm.data
    assert state_of(sprint) == PLANNED  # GET changes nothing
    assert client.post(f"/sprints/{sprint.id}/state", data={"to": ACTIVE}).status_code == 302
    assert state_of(sprint) == ACTIVE
    assert b"Close" in client.get(f"/sprints/{sprint.id}/state?to=Closed").data
    assert client.post(f"/sprints/{sprint.id}/state", data={"to": CLOSED}).status_code == 302
    assert state_of(sprint) == CLOSED
    html = client.get(f"/sprints/{sprint.id}").get_data(as_text=True)
    assert "read-only" in html and "/state?to=" not in html


@pytest.mark.parametrize(
    ("state", "target"),
    [(PLANNED, CLOSED), (ACTIVE, PLANNED), (CLOSED, ACTIVE), (CLOSED, PLANNED), (ACTIVE, ACTIVE)],
)
def test_fr17_invalid_transition_is_400(client, state, target):
    project = make_project()
    sprint = make_sprint(project, state=state, requirements=[make_requirement(project)])
    assert client.post(f"/sprints/{sprint.id}/state", data={"to": target}).status_code == 400
    assert client.get(f"/sprints/{sprint.id}/state?to={target}").status_code == 400
    assert state_of(sprint) == state


@pytest.mark.parametrize("target", ["", "active", "Done", "Planned "])
def test_fr17_unknown_state_is_400(client, target):
    project = make_project()
    sprint = make_sprint(project, requirements=[make_requirement(project)])
    assert client.post(f"/sprints/{sprint.id}/state", data={"to": target}).status_code == 400
    assert state_of(sprint) == PLANNED


def test_fr17_empty_sprint_cannot_start(client):
    sprint = make_sprint(make_project())
    response = client.post(f"/sprints/{sprint.id}/state", data={"to": ACTIVE})
    assert response.status_code == 400
    assert b"Add at least one requirement" in response.data
    assert state_of(sprint) == PLANNED


def test_fr17_one_active_sprint_per_project(client):
    project = make_project()
    req = make_requirement(project)
    first = make_sprint(project, name="Sprint 1", requirements=[req])
    second = make_sprint(project, name="Sprint 2", requirements=[req])
    client.post(f"/sprints/{first.id}/state", data={"to": ACTIVE})
    response = client.post(f"/sprints/{second.id}/state", data={"to": ACTIVE})
    assert response.status_code == 400
    assert b"Close the active sprint" in response.data
    assert state_of(second) == PLANNED
    client.post(f"/sprints/{first.id}/state", data={"to": CLOSED})
    assert client.post(f"/sprints/{second.id}/state", data={"to": ACTIVE}).status_code == 302
    assert state_of(second) == ACTIVE


def test_fr17_detail_page_explains_why_a_sprint_cannot_start(client):
    project = make_project()
    req = make_requirement(project)
    empty = make_sprint(project, name="Empty")
    html = client.get(f"/sprints/{empty.id}").get_data(as_text=True)
    assert "/state?to=Active" not in html and "Add at least one requirement" in html
    make_sprint(project, name="Running", state=ACTIVE, requirements=[req])
    waiting = make_sprint(project, name="Next", requirements=[req])
    html = client.get(f"/sprints/{waiting.id}").get_data(as_text=True)
    assert "/state?to=Active" not in html and "Close the active sprint" in html


def test_fr17_active_sprint_of_another_project_does_not_block(client):
    clinic, shop = make_project("Clinic"), make_project("Shop")
    make_sprint(shop, state=ACTIVE, requirements=[make_requirement(shop)])
    sprint = make_sprint(clinic, requirements=[make_requirement(clinic)])
    assert client.post(f"/sprints/{sprint.id}/state", data={"to": ACTIVE}).status_code == 302


def test_fr17_state_change_requires_csrf_token(app):
    app.config["CSRF_DISABLED"] = False
    project = make_project()
    sprint = make_sprint(project, requirements=[make_requirement(project)])
    response = app.test_client().post(f"/sprints/{sprint.id}/state", data={"to": ACTIVE})
    assert response.status_code == 400
    assert state_of(sprint) == PLANNED


def test_fr17_closing_keeps_requirements_and_history(client):
    project = make_project()
    req = make_requirement(project)
    case = run_once(req, "pass")
    sprint = make_sprint(project, state=ACTIVE, requirements=[req])
    client.post(f"/sprints/{sprint.id}/state", data={"to": CLOSED})
    assert codes(sprint) == ["FR-01"]
    db.session.refresh(case)
    assert len(case.runs) == 1 and req.status == "verified"


# --- regression with earlier blocks --------------------------------------------------


def test_requirement_filter_and_detail_follow_sprint_changes(client):
    project = make_project()
    req = make_requirement(project)
    sprint = make_sprint(project)
    client.post(f"/sprints/{sprint.id}/requirements", data={"requirement_ids": [req.id]})
    listed = client.get(f"/projects/{project.id}/requirements?sprint={sprint.id}").data
    assert b"FR-01" in listed
    assert f"/sprints/{sprint.id}".encode() in client.get(f"/requirements/{req.id}").data
    client.post(f"/sprints/{sprint.id}/requirements/{req.id}/remove")
    listed = client.get(f"/projects/{project.id}/requirements?sprint=none").data
    assert b"FR-01" in listed


def test_sprint_page_shows_derived_requirement_status(client):
    project = make_project()
    req = make_requirement(project)
    run_once(req, "fail")
    sprint = make_sprint(project, requirements=[req])
    assert b"status-failed" in client.get(f"/sprints/{sprint.id}").data


def test_deleting_a_project_deletes_its_sprints_but_not_others(app):
    clinic, shop = make_project("Clinic"), make_project("Shop")
    make_sprint(clinic, requirements=[make_requirement(clinic)])
    make_sprint(shop, name="Shop sprint")
    db.session.delete(clinic)
    db.session.commit()
    assert [s.name for s in all_sprints()] == ["Shop sprint"]


def test_sprint_name_is_escaped(client):
    project = make_project()
    client.post(f"/projects/{project.id}/sprints/new", data={"name": "<script>alert(1)</script>"})
    html = client.get(f"/projects/{project.id}/sprints").get_data(as_text=True)
    assert "<script>alert(1)" not in html and "&lt;script&gt;" in html
