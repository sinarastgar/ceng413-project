"""Two requests at the same moment (audit findings 1 to 3).

The first part runs everywhere: SQLite has no row locks, so it checks that the views ask
for the lock before they check. The second part sends real parallel requests and needs
PostgreSQL. It is skipped unless TEST_POSTGRES_URL names a local, throwaway database:

    docker run --rm -d --name qt-test -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_DB=qt_test \
        -p 127.0.0.1:15433:5432 postgres:16.6
    TEST_POSTGRES_URL=postgresql+psycopg://postgres@127.0.0.1:15433/qt_test \
        pytest tests/test_concurrency.py
"""

import os
import re
import threading

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.engine import make_url

from app import create_app
from app.db import db
from app.models import Epic, Project, Requirement, Sprint, TestCase, TestRun, TestStep
from app.views import requirements, sprints

from .conftest import TEST_PASSWORD, edit_client

PG_URL = os.environ.get("TEST_POSTGRES_URL", "")
ROUNDS = 15


def seed():
    """One project with an epic, two requirements, a one-step test case and two sprints."""
    project = Project(name="Clinic")
    epic = Epic(project=project, title="Booking")
    reqs = [
        Requirement(epic=epic, code=f"OLD-{n}", title="x", acceptance_criteria="-") for n in (1, 2)
    ]
    case = TestCase(requirement=reqs[0], title="Book")
    case.steps = [TestStep(position=1, action="Open", expected="Opens")]
    plans = [Sprint(project=project, name=f"Old {n}", requirements=[reqs[0]]) for n in (1, 2)]
    db.session.add_all([project, *reqs, case, *plans])
    db.session.commit()
    return {
        "project": project.id,
        "epic": epic.id,
        "reqs": [req.id for req in reqs],
        "case": case.id,
        "sprints": [sprint.id for sprint in plans],
    }


def req_form(ids, code):
    return {"code": code, "title": "x", "acceptance_criteria": "-", "epic_id": str(ids["epic"])}


# --- everywhere: the lock is asked for before the check -------------------------------


@pytest.fixture
def locked(app):
    """Names of the models read with FOR UPDATE so far, in order."""
    seen = []

    def note(state):
        if state.is_select and state.statement._for_update_arg is not None:
            seen.append(state.bind_mapper.class_.__name__)

    event.listen(db.session, "do_orm_execute", note)
    yield seen
    event.remove(db.session, "do_orm_execute", note)


def spy(monkeypatch, module, name, locked):
    """Record which locks were held when module.name was called."""
    original, held = getattr(module, name), []

    def wrapper(*args, **kwargs):
        held.append(list(locked))
        return original(*args, **kwargs)

    monkeypatch.setattr(module, name, wrapper)
    return held


def test_requirement_code_is_checked_with_the_project_locked(client, locked, monkeypatch):
    ids = seed()
    held = spy(monkeypatch, requirements, "code_taken", locked)
    client.post(f"/projects/{ids['project']}/requirements/new", data=req_form(ids, "NEW-1"))
    locked.clear()
    client.post(f"/requirements/{ids['reqs'][0]}/edit", data=req_form(ids, "NEW-2"))
    assert held == [["Project"], ["Project"]]


def test_sprint_name_is_checked_with_the_project_locked(client, locked, monkeypatch):
    ids = seed()
    held = spy(monkeypatch, sprints, "name_taken", locked)
    client.post(f"/projects/{ids['project']}/sprints/new", data={"name": "New 1"})
    locked.clear()
    client.post(f"/sprints/{ids['sprints'][0]}/edit", data={"name": "New 2"})
    # Project before sprint, the same order everywhere, so there is no deadlock.
    assert held == [["Project"], ["Project", "Sprint"]]


def test_sprint_closed_while_the_edit_waited_stays_read_only(client, monkeypatch):
    ids = seed()
    sprint_id = ids["sprints"][0]

    def closed_meanwhile(project_id):
        db.session.execute(
            db.update(Sprint).where(Sprint.id == sprint_id).values(state="Closed"),
            execution_options={"synchronize_session": False},
        )

    monkeypatch.setattr(sprints, "lock_project", closed_meanwhile)
    answer = client.post(f"/sprints/{sprint_id}/edit", data={"name": "Renamed"})
    assert answer.status_code == 400
    assert b"can no longer be changed" in answer.data


# --- PostgreSQL only: real parallel requests ------------------------------------------


@pytest.fixture
def pg():
    if not PG_URL:
        pytest.skip("TEST_POSTGRES_URL is not set")
    url = make_url(PG_URL)
    # These tests drop every table, so refuse anything but a local test database.
    if url.host not in ("127.0.0.1", "localhost") or not (url.database or "").endswith("_test"):
        pytest.fail("TEST_POSTGRES_URL must be a local database whose name ends in _test")
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": PG_URL,
            "SECRET_KEY": "test-only-key",  # pragma: allowlist secret
            "SESSION_COOKIE_SECURE": False,
            "CSRF_DISABLED": True,
            "EDIT_PASSWORD": TEST_PASSWORD,
        }
    )
    with app.app_context():
        db.drop_all()
        db.create_all()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


def at_once(app, *requests):
    """Send POST requests (url, data) at the same moment; return their status codes."""
    barrier = threading.Barrier(len(requests))
    codes = [None] * len(requests)

    def send(index, url, data):
        client = edit_client(app)
        barrier.wait()
        codes[index] = client.post(url, data=data).status_code

    threads = [
        threading.Thread(target=send, args=(i, url, data)) for i, (url, data) in enumerate(requests)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    return codes


def count(app, column, *where):
    with app.app_context():
        return db.session.scalar(select(func.count(column)).where(*where))


def test_pg_same_run_form_twice_at_once(pg):
    with pg.app_context():
        ids = seed()
    url = f"/tests/{ids['case']}/run"
    for n in range(ROUNDS):
        html = edit_client(pg).get(url).get_data(as_text=True)
        data = dict(re.findall(r'name="(run_key|fingerprint|last_run)" value="([^"]+)"', html))
        data |= {re.search(r'name="(result_\d+)"', html).group(1): "pass", "run_by": "QA"}
        assert at_once(pg, (url, data), (url, data)) == [302, 302]
        assert count(pg, TestRun.id) == n + 1  # one more run per form, never two


def test_pg_same_requirement_code_at_once(pg):
    with pg.app_context():
        ids = seed()
    create = f"/projects/{ids['project']}/requirements/new"
    first, second = (f"/requirements/{req}/edit" for req in ids["reqs"])
    for n in range(ROUNDS):
        for kind, urls in (("C", (create, create)), ("E", (first, second)), ("M", (create, first))):
            data = req_form(ids, f"{kind}-{n}")
            assert sorted(at_once(pg, *((url, data) for url in urls))) == [302, 400]
            assert count(pg, Requirement.id, Requirement.code == data["code"]) == 1


def test_pg_same_sprint_name_at_once(pg):
    with pg.app_context():
        ids = seed()
    create = f"/projects/{ids['project']}/sprints/new"
    first, second = (f"/sprints/{sprint}/edit" for sprint in ids["sprints"])
    for n in range(ROUNDS):
        for kind, urls in (("C", (create, create)), ("E", (first, second)), ("M", (create, first))):
            data = {"name": f"{kind} {n}"}
            assert sorted(at_once(pg, *((url, data) for url in urls))) == [302, 400]
            assert count(pg, Sprint.id, Sprint.name == data["name"]) == 1


def test_pg_mixed_changes_do_not_deadlock(pg):
    """Every request that locks a project, sprint or test case, all at once. PostgreSQL
    ends a deadlock with an error, which would be a 500 here."""
    with pg.app_context():
        ids = seed()
    sprint, req = ids["sprints"][0], ids["reqs"][1]
    for n in range(ROUNDS):
        codes = at_once(
            pg,
            (f"/projects/{ids['project']}/requirements/new", req_form(ids, f"N-{n}")),
            (f"/requirements/{req}/edit", req_form(ids, f"R-{n}")),
            (f"/projects/{ids['project']}/sprints/new", {"name": f"New {n}"}),
            (f"/sprints/{sprint}/edit", {"name": f"Edit {n}"}),
            (f"/sprints/{sprint}/requirements", {"requirement_ids": str(req)}),
            (f"/sprints/{sprint}/requirements/{req}/remove", {}),
            (f"/sprints/{ids['sprints'][1]}/state", {"to": "Active"}),
            (f"/tests/{ids['case']}/steps", {"action": "a", "expected": "b"}),
        )
        assert None not in codes and max(codes) < 500, codes
