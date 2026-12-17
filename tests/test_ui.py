"""Phase 7 interface: real numbers on the overview, navigation, accessibility and the CSP.

The redesign must not change what the app does (FR-01 – FR-24 have their own tests).
These tests guard what the new pages add: every number on the overview is counted
from the database, every page has the same navigation, and nothing breaks the CSP.
"""

import re
from datetime import date

import pytest
from sqlalchemy import func, select

from app import status as rules
from app.db import db
from app.models import Epic, Project, Requirement, Sprint, StepResult, TestCase, TestRun
from app.views.stats import project_overview, segments, sprint_timing

from .test_demo import EXPECTED_REQUIREMENT_STATUS, seeded  # noqa: F401  (fixture)
from .test_execution import make_case, make_requirement, make_sprint


def text_of(html: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def section(html: str, marker: str) -> str:
    """The <nav> that carries this attribute."""
    start = html.index(marker)
    return html[start : html.index("</nav>", start)]


def pages_of(project: Project) -> list[str]:
    """One page of every kind the app has, for a project with data."""
    sprint = project.sprints[0]
    req = project.requirements[0]
    case = next(r for r in project.requirements if r.test_cases).test_cases[0]
    pages = ["/", "/projects/new", f"/projects/{project.id}", f"/projects/{project.id}/edit",
             f"/projects/{project.id}/requirements", f"/projects/{project.id}/requirements/new",
             f"/projects/{project.id}/sprints", f"/projects/{project.id}/sprints/new",
             f"/projects/{project.id}/traceability", f"/sprints/{sprint.id}",
             f"/sprints/{sprint.id}/board", f"/requirements/{req.id}",
             f"/requirements/{req.id}/edit",
             f"/requirements/{case.requirement_id}/tests/new", f"/tests/{case.id}",
             f"/tests/{case.id}/edit", f"/tests/{case.id}/copy", f"/tests/{case.id}/run",
             f"/steps/{case.steps[0].id}/edit", f"/steps/{case.steps[0].id}/delete",
             f"/epics/{project.epics[0].id}/edit"]  # fmt: skip
    pages += [f"/runs/{r.id}" for r in case.runs]
    return pages


# --- Bars and sprint timing (pure functions) ----------------------------------------------


def test_bar_segments_add_up_to_the_whole_and_skip_empty_parts():
    parts = segments([("verified", 8), ("failed", 2), ("waiting", 5)])
    assert [p["key"] for p in parts] == ["verified", "failed", "waiting"]
    assert sum(p["width"] for p in parts) == pytest.approx(100, abs=0.01)
    assert parts[1]["x"] == pytest.approx(parts[0]["width"], abs=0.01)
    assert [p["key"] for p in segments([("verified", 0), ("failed", 3)])] == ["failed"]
    assert segments([("verified", 0), ("failed", 0)]) == []


@pytest.mark.parametrize(
    ("state", "start", "end", "expected"),
    [
        ("Active", date(2026, 12, 14), date(2026, 12, 25), "8 days left"),
        ("Active", date(2026, 12, 14), date(2026, 12, 18), "1 day left"),
        ("Active", date(2026, 12, 1), date(2026, 12, 17), "Ends today"),
        ("Active", date(2026, 12, 1), date(2026, 12, 10), "Ended 7 days ago"),
        ("Active", None, None, "Active, no end date"),
        ("Planned", date(2026, 12, 28), None, "Starts in 11 days"),
        ("Planned", None, None, "Not started"),
        ("Closed", date(2026, 11, 30), date(2026, 12, 11), "Closed"),
    ],
)
def test_sprint_timing(state, start, end, expected):
    sprint = Sprint(name="S", state=state, start_date=start, end_date=end)
    assert sprint_timing(sprint, today=date(2026, 12, 17)) == expected


# --- The overview counts what is in the database --------------------------------------------


def test_overview_numbers_are_counted_from_the_database(app, seeded):  # noqa: F811
    overview = project_overview(seeded, today=date(2026, 12, 17))
    expected = list(EXPECTED_REQUIREMENT_STATUS.values())
    assert overview["requirements"] == rules.sprint_progress(expected)
    assert overview["requirements"]["total"] == 15

    # Test statuses counted again, straight from the latest run of each case.
    statuses = []
    for case in db.session.scalars(select(TestCase)):
        latest = db.session.scalars(
            select(TestRun).where(TestRun.test_case_id == case.id).order_by(TestRun.id.desc())
        ).first()
        statuses.append(latest.status if latest else rules.TEST_NOT_RUN)
    tests = overview["tests"]
    assert tests["total"] == len(statuses) == 25
    for key in (rules.TEST_PASSED, rules.TEST_FAILED, rules.TEST_NOT_RUN):
        assert tests[key] == statuses.count(key)

    assert overview["run_total"] == db.session.scalar(select(func.count(TestRun.id)))
    newest = db.session.scalars(select(TestRun.id).order_by(TestRun.id.desc()).limit(5)).all()
    assert [r.id for r in overview["recent_runs"]] == newest
    assert overview["untested"] == 1  # FR-15
    assert overview["active_sprint"].state == "Active"
    assert overview["active_timing"] == "8 days left"
    mapped = [req.code for _, reqs in overview["map"] for req in reqs]
    assert sorted(mapped) == sorted(EXPECTED_REQUIREMENT_STATUS)


def test_overview_page_shows_the_same_numbers(client, seeded):  # noqa: F811
    html = client.get(f"/projects/{seeded.id}").get_data(as_text=True)
    overview = project_overview(seeded)
    r, t = overview["requirements"], overview["tests"]
    text = text_of(html)
    assert f"{r['verified']} of {r['total']} verified" in text
    assert f"{t['passed']} of {t['total']} passing" in text
    assert f"{overview['active_progress']['percent_verified']}% verified" in text
    # One map tile per requirement, coloured and labelled by its real status.
    tile = r'class="tile tile-(\w+)" href="/requirements/\d+"[^>]*>.*?</svg>([\w-]+)<'
    tiles = re.findall(tile, html)
    assert dict((code, status) for status, code in tiles) == EXPECTED_REQUIREMENT_STATUS


def test_overview_leaves_out_archived_epics(client):
    project = Project(name="Clinic")
    kept = make_requirement(project, "FR-01")
    gone = make_requirement(project, "FR-02", archived_epic=True)
    gone.epic.title = "Old billing"
    case = make_case(gone, steps=("Open",))
    # The run page refuses archived epics, so the old run is written directly.
    db.session.add(TestRun(test_case=case, run_by="QA", results=[
        StepResult(position=1, action="Open", expected="Open works", result="fail")
    ]))  # fmt: skip
    db.session.commit()
    overview = project_overview(project)
    assert overview["requirements"]["total"] == 1
    assert overview["tests"]["total"] == 0 and overview["run_total"] == 0
    assert overview["recent_runs"] == []
    html = client.get(f"/projects/{project.id}").get_data(as_text=True)
    assert "Old billing" not in html and kept.code in html


def test_project_list_card_shows_verified_count(client, seeded):  # noqa: F811
    text = text_of(client.get("/").get_data(as_text=True))
    assert "8 of 15 requirements verified, 2 failed" in text
    assert "active sprint: Sprint 2" in text


# --- Navigation and accessibility on every page ------------------------------------------


def test_every_page_has_the_shell_breadcrumb_and_one_current_item(client, seeded):  # noqa: F811
    for page in pages_of(seeded):
        response = client.get(page)
        assert response.status_code == 200, page
        html = response.get_data(as_text=True)
        assert '<a class="skip-link" href="#main">' in html, page
        assert '<main id="main"' in html, page
        assert section(html, 'aria-label="Breadcrumb"').count('aria-current="page"') == 1, page
        assert html.count('class="nav-link"') in (1, 6), page  # all projects (+ 5 project sections)
        assert section(html, 'aria-label="Main"').count('aria-current="page"') == 1, page


@pytest.mark.parametrize(
    ("path", "current"),
    [("", "Overview"), ("/requirements", "Requirements"), ("/sprints", "Sprints"),
     ("/traceability", "Traceability")],
)  # fmt: skip
def test_sidebar_marks_the_section_you_are_in(client, seeded, path, current):  # noqa: F811
    html = client.get(f"/projects/{seeded.id}{path}").get_data(as_text=True)
    assert re.search(rf'aria-current="page">.*?<span>{current}</span>', html)


def test_board_and_test_pages_mark_their_section(client, seeded):  # noqa: F811
    sprint = next(s for s in seeded.sprints if s.state == "Active")
    board = client.get(f"/sprints/{sprint.id}/board").get_data(as_text=True)
    assert re.search(r'aria-current="page">.*?<span>Board</span>', board)
    case = seeded.requirements[0].test_cases[0]
    page = client.get(f"/tests/{case.id}").get_data(as_text=True)
    assert re.search(r'aria-current="page">.*?<span>Requirements</span>', page)


def test_no_page_needs_inline_styles_scripts_or_outside_files(client, seeded):  # noqa: F811
    """The CSP is default-src 'self': inline styles, inline scripts and CDNs would break."""
    for page in pages_of(seeded) + [f"/sprints/{seeded.sprints[1].id}/board?fragment=1"]:
        html = client.get(page).get_data(as_text=True)
        assert " style=" not in html, page
        assert "<style" not in html, page
        assert not re.search(r"<script(?![^>]*\ssrc=)", html), page
        assert not re.search(r'(src|href)="(https?:)?//', html), page


def test_status_icons_are_served_from_the_app(client):
    css = client.get("/static/style.css").get_data(as_text=True)
    for name in ("check", "cross", "clock", "dash"):
        assert f'url("icons/{name}.svg")' in css
        response = client.get(f"/static/icons/{name}.svg")
        assert response.status_code == 200 and b"<svg" in response.data


def test_status_badges_keep_a_word_next_to_the_colour(client, seeded):  # noqa: F811
    html = client.get(f"/projects/{seeded.id}/requirements").get_data(as_text=True)
    labels = {"verified": "Verified", "failed": "Failed", "waiting": "Waiting for tests"}
    for status, label in labels.items():
        assert f'<span class="status status-{status}">{label}</span>' in html


# --- Board -------------------------------------------------------------------------------


def test_board_cards_carry_what_the_live_highlight_needs(client):
    req = make_requirement()
    sprint = make_sprint(req.epic.project, [req])
    fragment = client.get(f"/sprints/{sprint.id}/board?fragment=1").get_data(as_text=True)
    assert f'data-req="{req.id}"' in fragment
    for status in ("waiting", "failed", "verified"):
        assert f'data-status="{status}"' in fragment
    assert '<svg class="segbar"' in fragment


def test_sprint_list_shows_progress_and_timing(client):
    req = make_requirement()
    sprint = make_sprint(req.epic.project, [req], state="Planned")
    sprint.start_date = None
    db.session.commit()
    html = client.get(f"/projects/{req.epic.project_id}/sprints").get_data(as_text=True)
    assert ">0%<" in html and "Not started" in html


# --- Empty states and confirmation pages ------------------------------------------------------


def test_empty_states_say_what_to_do_next(client):
    assert b"Create the first project" in client.get("/").data
    project = Project(name="Empty")
    db.session.add(project)
    db.session.commit()
    pid = project.id
    overview = client.get(f"/projects/{pid}").get_data(as_text=True)
    assert "No epics yet, so there is nothing to verify" in overview
    assert "No requirements yet" in overview and "No test runs yet" in overview
    assert b"Plan the first sprint" in client.get(f"/projects/{pid}/sprints").data
    assert b"This project has no sprints yet" in client.get(f"/projects/{pid}/board").data


def test_archived_project_offers_no_create_buttons(client):
    project = Project(name="Old", archived=True)
    db.session.add(project)
    db.session.commit()
    assert b"Plan the first sprint" not in client.get(f"/projects/{project.id}/sprints").data
    assert b"/sprints/new" not in client.get(f"/projects/{project.id}/board").data


def test_confirmation_pages_explain_the_effect_and_offer_cancel(client):
    req = make_requirement()
    case = make_case(req)
    step = case.steps[0]
    html = client.get(f"/steps/{step.id}/delete").get_data(as_text=True)
    assert 'class="confirm confirm-danger"' in html and 'class="danger">Delete step<' in html
    assert "cannot be brought back" in html and ">Cancel</a>" in html
    sprint = make_sprint(req.epic.project, [req], state="Active")
    html = client.get(f"/sprints/{sprint.id}/state?to=Closed").get_data(as_text=True)
    assert 'class="confirm"' in html and "cannot be opened again" in html and ">Cancel</a>" in html


def test_error_page_uses_the_shell(client):
    response = client.get("/projects/999")
    html = response.get_data(as_text=True)
    assert response.status_code == 404
    assert "Error 404" in html and "Back to projects" in html and 'aria-label="Breadcrumb"' in html


def test_redesign_adds_no_table_or_column():
    """Phase 7 is presentation only: the schema is the one of Phase 6."""
    tables = {t.name: sorted(c.name for c in t.columns) for t in db.metadata.sorted_tables}
    assert sorted(tables) == sorted([
        "projects", "epics", "requirements", "sprints", "sprint_requirements",
        "test_cases", "test_steps", "test_runs", "step_results",
    ])  # fmt: skip
    assert tables["requirements"] == sorted(
        ["id", "epic_id", "code", "title", "description", "acceptance_criteria"]
    )
    assert Epic.__table__ is db.metadata.tables["epics"] and Requirement.__tablename__
