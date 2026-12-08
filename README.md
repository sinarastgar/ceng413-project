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

## Endpoints

| Path | Purpose |
| --- | --- |
| `/` | Landing page |
| `/healthz` | Liveness: always 200 while the process runs |
| `/readyz` | Readiness: 200, and says if a database is configured (never its URL) |

## Engineering rules followed

- Stateless app; data will live in the VibeHub database
- Pinned base image (`python:3.13.18-slim-trixie`), non-root user, `HEALTHCHECK`
- Exact versions for every dependency
- Graceful shutdown: 20 seconds on SIGTERM
- `.env*` is ignored by Git and Docker

## AI use

See [AI-LOG.md](AI-LOG.md).
