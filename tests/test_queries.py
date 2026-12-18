"""Phase 8 · Query efficiency: no page may run one query per row (no N+1).

Each test counts the SQL statements a page runs on the DentEase demo data, then adds
more rows of the kind the page lists and counts again. With eager loading
(selectinload) the count depends on how many tables a page reads, not on how many
rows they hold, so it must stay the same.
"""

from datetime import date

import pytest
from sqlalchemy import event

from app.db import db
from app.models import (
    Epic,
    Project,
    Requirement,
    Sprint,
    StepResult,
    TestCase,
    TestRun,
    TestStep,
)

from .test_demo import seeded  # noqa: F401  (fixture)


def count_queries(client, url: str) -> int:
    """How many SQL statements one GET of the page runs, starting from an empty session."""
    statements = []

    def record(*_args, **_kwargs):
        statements.append(1)

    db.session.remove()  # nothing cached in the session from earlier requests
    event.listen(db.engine, "before_cursor_execute", record)
    try:
        response = client.get(url)
    finally:
        event.remove(db.engine, "before_cursor_execute", record)
    assert response.status_code == 200, url
    return len(statements)


def add_requirement(epic: Epic, code: str, sprints: tuple[Sprint, ...] = ()) -> Requirement:
    """A requirement with two tested test cases, so every status level has rows."""
    requirement = Requirement(epic=epic, code=code, title=f"Extra {code}", acceptance_criteria="-")
    requirement.sprints.extend(sprints)
    for n in (1, 2):
        case = TestCase(requirement=requirement, title=f"{code} test {n}")
        case.steps.append(TestStep(position=1, action="Do it", expected="It works"))
        run = TestRun(test_case=case, run_by="QA")
        run.results.append(
            StepResult(position=1, action="Do it", expected="It works", result="pass")
        )
        db.session.add_all([case, run])
    db.session.add(requirement)
    return requirement


def grow_project(project_id: int, extra: int) -> None:
    """More epics, requirements, tests, runs and sprints in an existing project."""
    project = db.session.get(Project, project_id)
    for n in range(extra):
        epic = Epic(project=project, title=f"Extra epic {n}", priority="Low")
        sprint = Sprint(
            project=project, name=f"Extra sprint {n}", state="Planned",
            start_date=date(2027, 2, 1), end_date=date(2027, 2, 14),
        )
        db.session.add_all([epic, sprint])
        for m in range(3):
            add_requirement(epic, f"EX-{n}{m}", (sprint,))
    db.session.commit()


def add_projects(extra: int) -> None:
    for n in range(extra):
        project = Project(name=f"Extra project {n}", description="")
        epic = Epic(project=project, title="Only epic", priority="High")
        db.session.add_all([project, epic])
        add_requirement(epic, "FR-01")
    db.session.commit()


@pytest.mark.parametrize("url", ["/", "/projects/1", "/projects/1/sprints",
                                 "/projects/1/requirements", "/projects/1/traceability",
                                 "/sprints/2/board"])
def test_page_query_count_does_not_grow_with_rows(client, seeded, url):  # noqa: F811
    project_id = seeded.id
    before = count_queries(client, url)
    add_projects(4)
    grow_project(project_id, 4)
    after = count_queries(client, url)
    assert after == before, f"{url}: {before} queries before, {after} after adding rows"


def test_requirement_page_query_count_does_not_grow_with_tests(client, seeded):  # noqa: F811
    requirement_id = seeded.epics[0].requirements[0].id
    url = f"/requirements/{requirement_id}"
    before = count_queries(client, url)
    requirement = db.session.get(Requirement, requirement_id)
    for n in range(5):
        case = TestCase(requirement=requirement, title=f"Extra test {n}")
        case.steps.append(TestStep(position=1, action="Do it", expected="It works"))
        db.session.add_all([case, TestRun(test_case=case, run_by="QA")])
    db.session.commit()
    assert count_queries(client, url) == before


def test_start_page_and_sprint_list_stay_small(client, seeded):  # noqa: F811
    """Absolute guard: these two pages ran 68 and 65 queries before Phase 8."""
    assert count_queries(client, "/") <= 10
    assert count_queries(client, "/projects/1/sprints") <= 10
