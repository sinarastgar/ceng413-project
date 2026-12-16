"""Block A · Projects and epics (FR-01 – FR-04)."""

from app import create_app
from app.db import db
from app.models import Epic, Project


def make_project(name="Shop", description="Online shop"):
    project = Project(name=name, description=description)
    db.session.add(project)
    db.session.commit()
    return project


def test_fr01_create_project(client):
    response = client.post("/projects/new", data={"name": "Shop", "description": "Online shop"})
    assert response.status_code == 302
    project = db.session.scalars(db.select(Project)).one()
    assert project.name == "Shop"
    assert client.get("/").get_data(as_text=True).count("Shop") >= 1


def test_fr01_project_name_is_required(client):
    response = client.post("/projects/new", data={"name": "   "})
    assert response.status_code == 200
    assert b"This field is required." in response.data
    assert db.session.scalars(db.select(Project)).first() is None


def test_fr02_edit_project(client):
    project = make_project()
    client.post(f"/projects/{project.id}/edit", data={"name": "Shop v2", "description": "x"})
    assert db.session.get(Project, project.id).name == "Shop v2"


def test_fr02_archive_and_restore_project(client):
    project = make_project()
    client.post(f"/projects/{project.id}/archive")
    assert db.session.get(Project, project.id).archived is True
    assert b"Shop" not in client.get("/").data
    assert b"Shop" in client.get("/?archived=1").data
    client.post(f"/projects/{project.id}/archive")
    assert db.session.get(Project, project.id).archived is False


def test_fr03_create_epic_with_priority(client):
    project = make_project()
    client.post(f"/projects/{project.id}/epics", data={"title": "Checkout", "priority": "High"})
    epic = db.session.scalars(db.select(Epic)).one()
    assert (epic.title, epic.priority, epic.project_id) == ("Checkout", "High", project.id)


def test_fr03_epic_rejects_unknown_priority(client):
    project = make_project()
    response = client.post(
        f"/projects/{project.id}/epics", data={"title": "Checkout", "priority": "Urgent"}
    )
    assert response.status_code == 400
    assert db.session.scalars(db.select(Epic)).first() is None


def test_fr04_edit_and_archive_epic(client):
    project = make_project()
    epic = Epic(project=project, title="Checkout", priority="Low")
    db.session.add(epic)
    db.session.commit()
    client.post(f"/epics/{epic.id}/edit", data={"title": "Payment", "priority": "Medium"})
    assert (epic.title, epic.priority) == ("Payment", "Medium")
    client.post(f"/epics/{epic.id}/archive")
    assert epic.archived is True
    assert b"Payment" not in client.get(f"/projects/{project.id}").data


def test_unknown_project_returns_404(client):
    assert client.get("/projects/999").status_code == 404


def test_post_without_csrf_token_is_rejected():
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SECRET_KEY": "test-only-key",  # pragma: allowlist secret
        }
    )
    response = app.test_client().post("/projects/new", data={"name": "Shop"})
    assert response.status_code == 400
