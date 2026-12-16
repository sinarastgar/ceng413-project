"""Database tables.

Project ─┬─ Epic ─── Requirement ─── TestCase ─── TestStep
         │                │              │
         └─ Sprint ⇄──────┘           TestRun ─── StepResult

Statuses are never stored: they are computed from the latest run when a page is read
(see app/status.py and the `status` properties below).
"""

from datetime import UTC, date, datetime

from sqlalchemy import Column, ForeignKey, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from . import status as rules
from .db import db

PRIORITIES = ("High", "Medium", "Low")
SPRINT_STATES = ("Planned", "Active", "Closed")


def _now() -> datetime:
    return datetime.now(UTC)


sprint_requirements = Table(
    "sprint_requirements",
    db.metadata,
    Column("sprint_id", ForeignKey("sprints.id", ondelete="CASCADE"), primary_key=True),
    Column("requirement_id", ForeignKey("requirements.id", ondelete="CASCADE"), primary_key=True),
)


class Project(db.Model):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    archived: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=_now)

    epics: Mapped[list["Epic"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Epic.id"
    )
    sprints: Mapped[list["Sprint"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Sprint.id"
    )

    @property
    def requirements(self) -> list["Requirement"]:
        return [req for epic in self.epics for req in epic.requirements]


class Epic(db.Model):
    __tablename__ = "epics"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(10), default="Medium")
    archived: Mapped[bool] = mapped_column(default=False)

    project: Mapped[Project] = relationship(back_populates="epics")
    requirements: Mapped[list["Requirement"]] = relationship(
        back_populates="epic", cascade="all, delete-orphan", order_by="Requirement.id"
    )


class Requirement(db.Model):
    __tablename__ = "requirements"

    id: Mapped[int] = mapped_column(primary_key=True)
    epic_id: Mapped[int] = mapped_column(ForeignKey("epics.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    acceptance_criteria: Mapped[str] = mapped_column(Text, default="")

    epic: Mapped[Epic] = relationship(back_populates="requirements")
    test_cases: Mapped[list["TestCase"]] = relationship(
        back_populates="requirement", cascade="all, delete-orphan", order_by="TestCase.id"
    )
    sprints: Mapped[list["Sprint"]] = relationship(
        secondary=sprint_requirements, back_populates="requirements"
    )

    @property
    def status(self) -> str:
        return rules.requirement_status([case.status for case in self.test_cases])


class Sprint(db.Model):
    __tablename__ = "sprints"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    start_date: Mapped[date | None]
    end_date: Mapped[date | None]
    state: Mapped[str] = mapped_column(String(10), default="Planned")

    project: Mapped[Project] = relationship(back_populates="sprints")
    requirements: Mapped[list[Requirement]] = relationship(
        secondary=sprint_requirements, back_populates="sprints", order_by="Requirement.id"
    )

    @property
    def progress(self) -> dict:
        return rules.sprint_progress([req.status for req in self.requirements])


class TestCase(db.Model):
    __tablename__ = "test_cases"
    __test__ = False  # tell pytest this is not a test class

    id: Mapped[int] = mapped_column(primary_key=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("requirements.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    preconditions: Mapped[str] = mapped_column(Text, default="")

    requirement: Mapped[Requirement] = relationship(back_populates="test_cases")
    steps: Mapped[list["TestStep"]] = relationship(
        back_populates="test_case", cascade="all, delete-orphan", order_by="TestStep.position"
    )
    runs: Mapped[list["TestRun"]] = relationship(
        back_populates="test_case", cascade="all, delete-orphan", order_by="TestRun.id.desc()"
    )

    @property
    def latest_run(self) -> "TestRun | None":
        return self.runs[0] if self.runs else None

    @property
    def status(self) -> str:
        run = self.latest_run
        return run.status if run else rules.TEST_NOT_RUN


class TestStep(db.Model):
    __tablename__ = "test_steps"
    __test__ = False

    id: Mapped[int] = mapped_column(primary_key=True)
    test_case_id: Mapped[int] = mapped_column(ForeignKey("test_cases.id", ondelete="CASCADE"))
    position: Mapped[int]
    action: Mapped[str] = mapped_column(Text)
    expected: Mapped[str] = mapped_column(Text, default="")

    test_case: Mapped[TestCase] = relationship(back_populates="steps")


class TestRun(db.Model):
    __tablename__ = "test_runs"
    __test__ = False

    id: Mapped[int] = mapped_column(primary_key=True)
    test_case_id: Mapped[int] = mapped_column(ForeignKey("test_cases.id", ondelete="CASCADE"))
    run_by: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(default=_now)

    test_case: Mapped[TestCase] = relationship(back_populates="runs")
    results: Mapped[list["StepResult"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="StepResult.position"
    )

    @property
    def status(self) -> str:
        return rules.case_status([result.result for result in self.results])


class StepResult(db.Model):
    __tablename__ = "step_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("test_runs.id", ondelete="CASCADE"))
    # A copy of the step at run time, so history stays correct after steps are edited.
    position: Mapped[int]
    action: Mapped[str] = mapped_column(Text)
    expected: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[str | None] = mapped_column(String(10))
    note: Mapped[str] = mapped_column(Text, default="")

    run: Mapped[TestRun] = relationship(back_populates="results")
