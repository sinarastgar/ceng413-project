"""The DentEase demo seed: content, business rules, idempotency and safety for existing data."""

import logging
import re

import pytest
from sqlalchemy import select

from app import create_app
from app import demo as demo_module
from app import status as rules
from app.db import db
from app.demo import EPICS, PROJECT_NAME, SPRINTS, seed_demo
from app.models import (
    Epic,
    Project,
    Requirement,
    Sprint,
    StepResult,
    TestCase,
    TestRun,
    TestStep,
    sprint_requirements,
)
from app.views.requirements import CODE_FORMAT
from app.views.runs import NOTE_MAX

from .test_execution import column_of

# What the board must show, from the briefing's rules (slide 6).
EXPECTED_REQUIREMENT_STATUS = {
    "FR-01": "verified", "FR-02": "verified", "FR-03": "verified",
    "FR-04": "verified", "FR-05": "verified", "FR-06": "verified",
    "FR-07": "failed",     # latest run of one test failed
    "FR-08": "waiting",    # one test only partly run, nothing failed
    "FR-09": "verified",   # failed once, passed on retest
    "FR-10": "verified",
    "FR-11": "failed",
    "FR-12": "waiting",    # tests written, never run
    "FR-13": "waiting", "FR-14": "waiting",
    "FR-15": "waiting",    # no test cases at all: never verified
}  # fmt: skip

TABLES = (Project, Epic, Requirement, TestCase, TestStep, TestRun, StepResult, Sprint)


def row_counts():
    counts = {model.__tablename__: db.session.query(model).count() for model in TABLES}
    counts["sprint_requirements"] = db.session.execute(
        select(sprint_requirements)
    ).all().__len__()
    return counts


def dump(model):
    """Every row of a table as plain values, by id."""
    columns = [c.key for c in model.__table__.columns]
    return {
        row.id: tuple(getattr(row, c) for c in columns)
        for row in db.session.scalars(select(model))
    }


def demo_project():
    return db.session.scalar(select(Project).where(Project.name == PROJECT_NAME))


def content(project):
    """The project's content without database ids, to compare two seeds."""
    return {
        "epics": [
            (e.title, e.priority, e.description, [
                (r.code, r.title, r.acceptance_criteria, [
                    (c.title, c.preconditions,
                     [(s.position, s.action, s.expected) for s in c.steps],
                     [(run.run_by, run.created_at.replace(tzinfo=None),
                       [(x.position, x.result, x.note) for x in run.results])
                      for run in c.runs])
                    for c in r.test_cases])
                for r in e.requirements])
            for e in project.epics],
        "sprints": [
            (s.name, s.state, s.start_date, s.end_date, [r.code for r in s.requirements])
            for s in project.sprints
        ],
    }  # fmt: skip


@pytest.fixture
def seeded(app):
    project = seed_demo()
    assert project is not None
    db.session.expire_all()
    return demo_project()


# --- What the seed creates ------------------------------------------------------------------


def test_seed_creates_five_epics_fifteen_requirements_and_enough_tests(seeded):
    assert [e.title for e in seeded.epics] == [
        "User Management", "Appointment Booking", "Payment System",
        "Appointment Management", "Notifications",
    ]  # fmt: skip
    reqs = seeded.requirements
    assert [r.code for r in reqs] == [f"FR-{n:02d}" for n in range(1, 16)]
    assert all(r.acceptance_criteria.strip() and r.title.strip() for r in reqs)
    cases = [c for r in reqs for c in r.test_cases]
    assert len(cases) >= 20
    for case in cases:
        assert len(case.steps) >= 2
        assert [s.position for s in case.steps] == list(range(1, len(case.steps) + 1))
        assert all(s.action.strip() and s.expected.strip() for s in case.steps)


def test_seed_data_passes_the_same_limits_as_the_forms(seeded):
    """The seed writes rows directly, so check it keeps every rule the forms enforce."""
    assert len(seeded.name) <= 120
    assert len({r.code for r in seeded.requirements}) == 15  # unique in the project
    for epic in seeded.epics:
        assert len(epic.title) <= 200 and epic.priority in ("High", "Medium", "Low")
    for req in seeded.requirements:
        assert CODE_FORMAT.fullmatch(req.code) and len(req.code) <= 20
        assert len(req.title) <= 200 and len(req.acceptance_criteria) <= 5000
        for case in req.test_cases:
            assert len(case.title) <= 200 and len(case.preconditions) <= 5000
            assert all(len(s.action) <= 2000 and len(s.expected) <= 2000 for s in case.steps)
            for run in case.runs:
                assert run.run_by.strip() and len(run.run_by) <= 80
                assert all(x.result in (rules.PASS, rules.FAIL, None) for x in run.results)
                assert all(len(x.note) <= NOTE_MAX for x in run.results)
                assert any(x.result is not None for x in run.results)  # like the run form


def test_sprints_are_closed_active_and_planned_with_valid_dates(seeded):
    sprints = seeded.sprints
    assert sorted(s.state for s in sprints) == ["Active", "Closed", "Planned"]
    assert len({s.name for s in sprints}) == 3
    for sprint in sprints:
        assert sprint.start_date <= sprint.end_date
        assert sprint.requirements, "a sprint that started must have requirements"
        assert all(r.epic.project_id == seeded.id for r in sprint.requirements)
    by_state = {s.state: s for s in sprints}
    assert by_state["Closed"].end_date < by_state["Active"].start_date
    assert by_state["Active"].end_date < by_state["Planned"].start_date


def test_requirement_statuses_follow_the_briefing_rules(seeded):
    actual = {r.code: r.status for r in seeded.requirements}
    assert actual == EXPECTED_REQUIREMENT_STATUS
    no_tests = [r for r in seeded.requirements if not r.test_cases]
    assert no_tests and all(r.status == rules.REQ_WAITING for r in no_tests)


def test_statuses_are_derived_from_the_runs_not_stored(seeded):
    for req in seeded.requirements:
        case_statuses = []
        for case in req.test_cases:
            expected = rules.case_status([x.result for x in case.runs[0].results]) \
                if case.runs else rules.TEST_NOT_RUN
            assert case.status == expected
            case_statuses.append(expected)
        assert req.status == rules.requirement_status(case_statuses)


def test_a_realistic_mix_of_passed_failed_and_not_run_tests(seeded):
    statuses = [c.status for r in seeded.requirements for c in r.test_cases]
    assert statuses.count(rules.TEST_PASSED) >= 10
    assert statuses.count(rules.TEST_FAILED) >= 2
    assert statuses.count(rules.TEST_NOT_RUN) >= 3
    partly_run = [
        c for r in seeded.requirements for c in r.test_cases
        if c.runs and c.status == rules.TEST_NOT_RUN
    ]  # fmt: skip
    assert partly_run, "one test was started but not finished"


def test_history_shows_failures_and_successful_retests(seeded):
    cases = [c for r in seeded.requirements for c in r.test_cases]
    retested = [
        c for c in cases
        if len(c.runs) >= 2 and c.runs[0].status == rules.TEST_PASSED
        and any(run.status == rules.TEST_FAILED for run in c.runs[1:])
    ]  # fmt: skip
    assert len(retested) >= 3
    still_failing_after_retest = [
        c for c in cases if len(c.runs) >= 2 and c.runs[0].status == rules.TEST_FAILED
    ]
    assert still_failing_after_retest
    for case in cases:
        # Newest first, and the newest run is the one with the highest id.
        times = [run.created_at for run in case.runs]
        assert times == sorted(times, reverse=True)
        assert [run.id for run in case.runs] == sorted((r.id for r in case.runs), reverse=True)
        for run in case.runs:
            # Each result is a copy of the step as it was at run time.
            assert [(x.position, x.action, x.expected) for x in run.results] == [
                (s.position, s.action, s.expected) for s in case.steps
            ]


def test_runs_happen_inside_their_sprint(seeded):
    for sprint in seeded.sprints:
        for req in sprint.requirements:
            for case in req.test_cases:
                for run in case.runs:
                    assert sprint.start_date <= run.created_at.date() <= sprint.end_date


def test_demo_data_is_fictional(seeded):
    text = repr(EPICS) + repr(SPRINTS) + seeded.description
    emails = re.findall(r"[\w.+-]+@[\w.-]+", text)
    assert emails and all(e.rstrip(".").endswith("@example.com") for e in emails)
    phones = re.findall(r"\+90 \d{3} \d{3} \d{4}", text)
    assert phones and all(p.startswith("+90 555 010") for p in phones)
    assert "Fictional" in seeded.description


# --- Idempotent and safe ----------------------------------------------------------------------


def test_running_the_seed_again_changes_nothing(seeded):
    before = row_counts()
    assert seed_demo() is None
    assert seed_demo() is None
    assert row_counts() == before
    assert db.session.query(Project).filter_by(name=PROJECT_NAME).count() == 1


def test_an_archived_demo_project_is_not_created_again(app):
    seed_demo()
    project = demo_project()
    project.archived = True
    db.session.commit()
    before = row_counts()
    assert seed_demo() is None
    assert row_counts() == before


def test_the_seed_never_changes_or_deletes_existing_data(client):
    # Data a user entered through the pages, including a project with a similar name.
    client.post("/projects/new", data={"name": "DentEase"})
    client.post("/projects/1/epics", data={"title": "Booking", "priority": "High"})
    client.post(
        "/projects/1/requirements/new",
        data={"epic_id": 1, "code": "FR-01", "title": "Mine", "acceptance_criteria": "A"},
    )
    client.post("/requirements/1/tests/new", data={"title": "My test"})
    client.post("/tests/1/steps", data={"action": "Do", "expected": "Done"})
    client.post("/projects/1/sprints/new", data={"name": "Sprint 1"})
    client.post("/sprints/1/requirements", data={"requirement_ids": [1]})
    client.post("/sprints/1/state", data={"to": "Active"})
    before = {model: dump(model) for model in TABLES}
    links_before = set(db.session.execute(select(sprint_requirements)).all())
    assert before[Sprint][1][-1] == "Active"

    assert seed_demo() is not None
    db.session.expire_all()
    for model, rows in before.items():
        after = dump(model)
        assert {k: after[k] for k in rows} == rows, f"{model.__tablename__} changed"
    assert links_before <= set(db.session.execute(select(sprint_requirements)).all())
    # Both projects have an active sprint; "one active sprint" is per project.
    assert db.session.query(Sprint).filter_by(state="Active").count() == 2


def test_the_seed_is_reproducible(app):
    first = content(seed_demo())
    db.session.delete(demo_project())
    db.session.commit()
    assert row_counts() == dict.fromkeys(row_counts(), 0)
    second = content(seed_demo())
    assert first == second


def test_a_failing_seed_writes_nothing(app, monkeypatch):
    def broken(case, runs):
        raise RuntimeError("database went away")

    monkeypatch.setattr(demo_module, "_add_runs", broken)
    with pytest.raises(RuntimeError):
        seed_demo()
    assert row_counts() == dict.fromkeys(row_counts(), 0)
    monkeypatch.undo()
    assert seed_demo() is not None  # and a later seed works


# --- How it is started ------------------------------------------------------------------------


def test_cli_command_seeds_once(app):
    runner = app.test_cli_runner()
    first = runner.invoke(args=["seed-demo"])
    assert first.exit_code == 0 and "Created DentEase" in first.output
    assert "15 requirements" in first.output
    second = runner.invoke(args=["seed-demo"])
    assert second.exit_code == 0 and "already exists; nothing changed" in second.output
    assert db.session.query(Project).count() == 1


def file_app(tmp_path, **config):
    return create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'qt.db'}",
            "SECRET_KEY": "test-only-key",  # pragma: allowlist secret
            **config,
        }
    )


def test_start_up_seed_is_off_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("SEED_DEMO", raising=False)
    app = file_app(tmp_path)
    with app.app_context():
        assert db.session.query(Project).count() == 0


def test_start_up_seed_with_seed_demo_1_runs_once_across_restarts(tmp_path, monkeypatch):
    monkeypatch.setenv("SEED_DEMO", "1")
    for _ in range(3):  # three restarts of the app
        app = file_app(tmp_path)
    with app.app_context():
        assert db.session.query(Project).filter_by(name=PROJECT_NAME).count() == 1
        assert db.session.query(Requirement).count() == 15


def test_a_start_up_seed_failure_is_logged_and_the_app_still_starts(
    tmp_path, monkeypatch, caplog
):
    def broken():
        raise RuntimeError("database went away")

    monkeypatch.setattr(demo_module, "seed_demo", broken)
    with caplog.at_level(logging.ERROR):
        app = file_app(tmp_path, SEED_DEMO=True)
    assert "Demo seed failed" in caplog.text
    assert app.test_client().get("/healthz").status_code == 200


# --- The demo pages ---------------------------------------------------------------------------


def test_the_active_sprint_board_shows_all_three_columns(client, seeded):
    active = next(s for s in seeded.sprints if s.state == "Active")
    html = client.get(f"/sprints/{active.id}/board").get_data(as_text=True)
    columns = {r.code: column_of(html, f">{r.code}<") for r in active.requirements}
    assert columns == {code: EXPECTED_REQUIREMENT_STATUS[code] for code in columns}
    assert set(columns.values()) == {"verified", "failed", "waiting"}
    assert "33%" in html  # 2 of 6 verified
    assert client.get(f"/projects/{seeded.id}/board").headers["Location"].endswith(
        f"/sprints/{active.id}/board"
    )


def test_every_demo_page_opens(client, seeded):
    pid = seeded.id
    pages = [f"/projects/{pid}", f"/projects/{pid}/requirements", f"/projects/{pid}/sprints",
             f"/projects/{pid}/traceability"]  # fmt: skip
    pages += [f"/sprints/{s.id}" for s in seeded.sprints]
    pages += [f"/sprints/{s.id}/board" for s in seeded.sprints]
    for req in seeded.requirements:
        pages.append(f"/requirements/{req.id}")
        for case in req.test_cases:
            pages.append(f"/tests/{case.id}")
            pages += [f"/runs/{run.id}" for run in case.runs]
    for page in pages:
        assert client.get(page).status_code == 200, page


def test_the_closed_sprint_is_read_only_and_tests_can_still_be_run(client, seeded):
    closed = next(s for s in seeded.sprints if s.state == "Closed")
    assert client.post(f"/sprints/{closed.id}/requirements", data={}).status_code == 400
    case = seeded.requirements[11].test_cases[0]  # FR-12, never run
    assert client.get(f"/tests/{case.id}/run").status_code == 200
