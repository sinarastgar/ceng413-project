"""Block A · Projects and epics (FR-01 – FR-04)."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy import select

from ..db import db
from ..models import PRIORITIES, Epic, Project
from .forms import FormErrors, choice_field, text_field
from .stats import project_overview, project_summary

bp = Blueprint("projects", __name__)


@bp.get("/")
def index():
    show_archived = request.args.get("archived") == "1"
    query = select(Project).where(Project.archived == show_archived).order_by(Project.id)
    projects = db.session.scalars(query).all()
    return render_template(
        "projects/list.html",
        projects=projects,
        summaries={project.id: project_summary(project) for project in projects},
        show_archived=show_archived,
    )


def _project_form(project: Project | None):
    errors = FormErrors()
    if request.method == "POST":
        name = text_field("name", errors, required=True, max_len=120)
        description = text_field("description", errors, max_len=5000)
        if not errors:
            if project is None:  # FR-01 create
                project = Project(name=name, description=description)
                db.session.add(project)
                message = "Project created."
            else:  # FR-02 edit
                project.name, project.description = name, description
                message = "Project saved."
            db.session.commit()
            flash(message)
            return redirect(url_for("projects.detail", project_id=project.id))
    return render_template("projects/form.html", project=project, errors=errors, form=request.form)


@bp.route("/projects/new", methods=["GET", "POST"])
def create():
    return _project_form(None)


@bp.route("/projects/<int:project_id>/edit", methods=["GET", "POST"])
def edit(project_id: int):
    return _project_form(db.get_or_404(Project, project_id))


@bp.post("/projects/<int:project_id>/archive")
def toggle_archive(project_id: int):
    """FR-02: archive a project, or bring it back."""
    project = db.get_or_404(Project, project_id)
    project.archived = not project.archived
    db.session.commit()
    flash("Project archived." if project.archived else "Project restored.")
    return redirect(url_for("projects.detail", project_id=project.id))


@bp.get("/projects/<int:project_id>")
def detail(project_id: int):
    project = db.get_or_404(Project, project_id)
    return _detail_page(project, request.args.get("archived") == "1", FormErrors(), {})


def _detail_page(project: Project, show_archived: bool, errors: FormErrors, form):
    """The project overview (Phase 7): live numbers, the verification map and the epics."""
    return render_template(
        "projects/detail.html",
        project=project,
        epics=[epic for epic in project.epics if epic.archived == show_archived],
        overview=None if show_archived else project_overview(project),
        show_archived=show_archived,
        priorities=PRIORITIES,
        errors=errors,
        form=form,
    )


def _read_epic(errors: FormErrors) -> dict:
    return {
        "title": text_field("title", errors, required=True, max_len=200),
        "description": text_field("description", errors, max_len=5000),
        "priority": choice_field("priority", PRIORITIES, errors, default="Medium"),
    }


@bp.post("/projects/<int:project_id>/epics")
def create_epic(project_id: int):
    """FR-03: create an epic with a priority."""
    project = db.get_or_404(Project, project_id)
    errors = FormErrors()
    fields = _read_epic(errors)
    if errors:
        return _detail_page(project, False, errors, request.form), 400
    db.session.add(Epic(project=project, **fields))
    db.session.commit()
    flash("Epic created.")
    return redirect(url_for("projects.detail", project_id=project.id))


@bp.route("/epics/<int:epic_id>/edit", methods=["GET", "POST"])
def edit_epic(epic_id: int):
    """FR-04: edit an epic."""
    epic = db.get_or_404(Epic, epic_id)
    errors = FormErrors()
    if request.method == "POST":
        fields = _read_epic(errors)
        if not errors:
            for key, value in fields.items():
                setattr(epic, key, value)
            db.session.commit()
            flash("Epic saved.")
            return redirect(url_for("projects.detail", project_id=epic.project_id))
    return render_template(
        "projects/epic_form.html",
        epic=epic,
        priorities=PRIORITIES,
        errors=errors,
        form=request.form,
    )


@bp.post("/epics/<int:epic_id>/archive")
def toggle_epic_archive(epic_id: int):
    """FR-04: archive an epic, or bring it back."""
    epic = db.get_or_404(Epic, epic_id)
    epic.archived = not epic.archived
    db.session.commit()
    flash("Epic archived." if epic.archived else "Epic restored.")
    return redirect(url_for("projects.detail", project_id=epic.project_id))
