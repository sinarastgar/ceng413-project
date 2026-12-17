# QualityTrack

A tracker for requirements, sprints and tests. Term project for
**CEng413 Software Quality Standards**, published on VibeHub.

A manager creates projects and epics, a business analyst writes functional
requirements with acceptance criteria, and a QA analyst writes and runs test
cases. When a test result is saved, the requirement and the sprint show it
right away (traceability: epic → requirement → test case → step → result).

See [PLAN.md](PLAN.md) for the features (FR-01 to FR-24) and the timeline.

## Run locally

Needs Python 3.13.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python wsgi.py                 # http://127.0.0.1:8080
```

## Run with Docker

```bash
docker build -t qualitytrack .
docker run --rm -p 8080:8080 qualitytrack
curl localhost:8080/healthz    # {"status":"ok"}
```

## Quality gates

Run every check, in the same order as the CI pipeline:

```bash
./scripts/check.sh
```

| Gate | Tool | Fails when |
| --- | --- | --- |
| Lint | ruff | style errors, unused imports |
| Unit tests | pytest | any test fails |
| SAST | bandit | medium or high finding in the code |
| Dependencies | pip-audit | a pinned library has a known vulnerability |
| Secrets | detect-secrets | a new secret appears in a tracked file |
| Container | docker build (CI only) | the image does not build |

The same gates run on every push in `.github/workflows/ci.yml`.

## Configuration

All settings come from environment variables. No secrets are in the code or the image.

| Variable | Default | Meaning |
| --- | --- | --- |
| `PORT` | `8080` | Port the server listens on |
| `DATABASE_URL` | empty | PostgreSQL connection from VibeHub |
| `APP_NAME` | `QualityTrack` | Name shown in the header |
| `WEB_CONCURRENCY` | `2` | Number of gunicorn workers |
| `SECRET_KEY` | random per process | Signs the session cookie (and so the CSRF token). **Set it in production** as a secret env var, or sessions break on every restart |
| `SESSION_COOKIE_SECURE` | `1` | Send the session cookie over HTTPS only. Use `0` only for local plain-HTTP runs |

## Endpoints

| Path | Purpose |
| --- | --- |
| `/` | Projects (FR-01, FR-02) |
| `/projects/<id>` | A project and its epics (FR-03, FR-04) |
| `/projects/<id>/requirements` | Requirements list with filters `epic`, `priority`, `status`, `sprint` (FR-07) |
| `/projects/<id>/requirements/new` | New requirement under an epic (FR-05) |
| `/requirements/<id>` | Requirement, acceptance criteria and linked tests (FR-08) |
| `/requirements/<id>/edit` | Edit a requirement and its acceptance criteria (FR-06) |
| `/requirements/<id>/tests/new` | New test case linked to the requirement (FR-09) |
| `/tests/<id>` | Test case with its ordered steps; add a step here (FR-10) |
| `/tests/<id>/edit` | Edit a test case, or link it to another requirement of the same project (FR-12) |
| `/tests/<id>/copy` | Copy a test case with its steps (FR-13) |
| `/steps/<id>/move`, `/steps/<id>/edit`, `/steps/<id>/delete` | Move a step up or down, edit it, delete it after a confirmation page (FR-11) |
| `/projects/<id>/sprints` | Sprints of a project, with state, dates and requirement count |
| `/projects/<id>/sprints/new` | New sprint; it starts as Planned (FR-14) |
| `/sprints/<id>` | Sprint with its requirements; add requirements here (FR-15) and remove them (FR-16) |
| `/sprints/<id>/edit` | Edit name and dates of a sprint that is not closed (FR-14) |
| `/sprints/<id>/state?to=Active\|Closed` | Confirmation page, then POST moves the sprint one state forward (FR-17) |
| `/healthz` | Liveness: always 200 while the process runs |
| `/readyz` | Readiness: 200 when the database answers, 503 when it does not (never shows its URL) |

## Features done

| Block | FRs | Rules worth knowing |
| --- | --- | --- |
| A · Projects and epics | FR-01 – FR-04 | Archive hides a project or epic; it can be restored |
| B · Requirements | FR-05 – FR-08 | Code is unique per project (stored in upper case, `FR-05` suggested); acceptance criteria are required; no new requirements in an archived epic; the list hides archived epics unless that epic is picked; status (`waiting` / `failed` / `verified`) is computed from the latest run of each linked test, never stored; a wrong filter value returns 400 |
| C · Test cases | FR-09 – FR-13 | A test case links only to a requirement of the same project whose epic is not archived; steps need an action and an expected result and are always numbered 1..n (every change renumbers them); a copy gets new, independent steps and no run history; earlier run results keep their own copy of each step, so editing or deleting steps never changes history |
| D · Sprints | FR-14 – FR-17 | Sprint names are unique inside a project and the end date cannot be before the start date; a sprint holds only requirements of its own project (an archived epic's requirements cannot be added; one wrong id rejects the whole request); states only move forward, Planned → Active → Closed; a sprint starts only with at least one requirement and when no other sprint of the project is active; a closed sprint is read-only; adding or removing requirements never touches test cases or run history; no database schema change |

## Engineering rules followed

- Stateless app; data will live in the VibeHub database
- Pinned base image (`python:3.13.18-slim-trixie`), non-root user, `HEALTHCHECK`
- Exact versions for every dependency
- Graceful shutdown: 20 seconds on SIGTERM
- `.env*` is ignored by Git and Docker

## AI use

See [AI-LOG.md](AI-LOG.md).
