# QualityTrack

A tracker for requirements, sprints and tests. Term project for
**CEng413 Software Quality Standards**, published on VibeHub.

A manager creates projects and epics, a business analyst writes functional
requirements with acceptance criteria, and a QA analyst writes and runs test
cases. When a test result is saved, the requirement and the sprint show it
right away (traceability: epic → requirement → test case → step → result).

**Live app:** <https://ceng413-230212320.okan-uni.atptech.services> (View Mode for everybody, with the
fictional DentEase project). Current release: `20261219.3`.

See [PLAN.md](PLAN.md) for the features (FR-01 to FR-24) and the timeline.

## Run locally

Needs Python 3.13.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python wsgi.py                 # http://127.0.0.1:8080, View Mode only
```

To edit as well, give the server an edit password of your own (12 characters or more). The
prompt keeps it out of the shell history:

```bash
read -rs EDIT_PASSWORD && export EDIT_PASSWORD
SESSION_COOKIE_SECURE=0 python wsgi.py         # plain HTTP, so no secure-only cookie
```

## Run with Docker

```bash
docker build -t qualitytrack .
docker run --rm -p 8080:8080 qualitytrack
curl localhost:8080/healthz    # {"status":"ok"}
```

The base image is pinned by tag **and digest**. The app runs as user 10001, also with a
read-only root filesystem (`--read-only --tmpfs /tmp`), and stops cleanly on SIGTERM.
To pull in new Debian security fixes, change the date in the `apt-get upgrade` line:
the build server caches that layer otherwise.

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

Four tests send real parallel requests and need PostgreSQL. They are skipped unless
`TEST_POSTGRES_URL` names a local database whose name ends in `_test` (they drop its
tables); the commands are at the top of `tests/test_concurrency.py`.

Release `20261219.3`: 365 tests passed, 4 skipped (the PostgreSQL ones, not rerun for this
release). VibeHub's secret, code and dependency scans found nothing. **Known limitation:** its
image scan lists 123 vulnerabilities without a published fix (NOFIX) in the container image;
details are in [AI-LOG.md](AI-LOG.md).

## Configuration

All settings come from environment variables. No secrets are in the code or the image.

| Variable | Default | Meaning |
| --- | --- | --- |
| `PORT` | `8080` | Port the server listens on |
| `DATABASE_URL` | empty | PostgreSQL connection from VibeHub |
| `APP_NAME` | `QualityTrack` | Name shown in the header |
| `WEB_CONCURRENCY` | `2` | Number of gunicorn workers |
| `SECRET_KEY` | random per process | Signs the session cookie (and so the CSRF token). **Set it in production** as a secret env var, or sessions break on every restart |
| `EDIT_PASSWORD` | empty | Unlocks Edit Mode (see [View Mode and Edit Mode](#view-mode-and-edit-mode)). At least 12 characters; missing or shorter = everybody can only view. **Secret**: set it only as a secret env var, never in a file or the repository |
| `SEED_DEMO` | `0` | `1` = add the fictional DentEase demo project at start-up if it is missing (see [Demo data](#demo-data-dentease)). Set it back to `0` once seeded |
| `SESSION_COOKIE_SECURE` | `1` | Send the session cookie over HTTPS only. Use `0` only for local plain-HTTP runs |

## View Mode and Edit Mode

Everybody who can reach the app can **read** every page. **Changing** anything needs the edit
password. The badge at the top of every page says which mode the browser is in. There are no
user accounts and no new tables; the code is in `app/access.py`.

- **Checked on the server, for every route.** One check runs before every request and refuses
  each POST, PUT, PATCH or DELETE without Edit Mode (403). It looks at the method, not at a
  list of pages, so a new route is protected too. Hiding the buttons is only for clarity.
- **Closed by default.** No password, or one shorter than 12 characters: nobody can edit.
- **Password guessing.** After 5 wrong passwords in 15 minutes a client address must wait (429);
  after 100 from all addresses together, everybody must. Open Edit Mode sessions keep working.
- **Session.** Edit Mode ends after 4 hours, on "Log out", and everywhere at once when the
  password or `SECRET_KEY` changes. Unlocking starts a new session with a new CSRF token. The
  cookie is signed, `HttpOnly`, `Secure` and `SameSite=Lax`, and never holds the password.
- **HTTPS only.** A visitor who opens the live app with `http://` is sent to `https://`, so the
  password is never typed on an unencrypted page; browsers then remember it (HSTS).
- **CSRF protection is unchanged** and also covers the unlock and log-out forms.

Known limits (decisions for a class demo):

- One shared password: no separate users or roles, and no record of who changed what.
- Everything in the database can be read by everybody. Enter only fictional data.
- The guess counter is in memory: each of the 2 workers counts for itself (so 10 tries per
  address, not 5) and a restart clears it. If the proxy in front hides the visitors' addresses,
  they share one counter, and one person's wrong guesses make the others wait.
- "Log out" clears the cookie in that browser. A stolen copy of the cookie works until its
  4 hours end or the password changes.
- The limit covers password guesses only. It is no protection against floods of requests.

## Endpoints

Every path that changes data needs Edit Mode; its form redirects to `/unlock` otherwise.

| Path | Purpose |
| --- | --- |
| `/` | Projects with their verified share and active sprint (FR-01, FR-02) |
| `/projects/<id>` | Project overview: requirement and test numbers, active sprint, verification map, recent runs, and its epics (FR-03, FR-04) |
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
| `/tests/<id>/run` | Run a test: Pass / Fail / Not run and a note for each step (FR-18, FR-19) |
| `/runs/<id>` | One saved run with its step results and notes, as they were at run time (FR-24) |
| `/sprints/<id>/board` | Live sprint board: columns Waiting for tests / Failed / Verified and the sprint progress (FR-22, FR-23) |
| `/projects/<id>/board` | Opens the board of the project's active sprint |
| `/projects/<id>/traceability` | Epic → requirement → test case → latest run → step results |
| `/unlock`, `/lock` | Switch to Edit Mode with the password; log out again |
| `/healthz` | Liveness: always 200 while the process runs |
| `/readyz` | Readiness: 200 when the database answers, 503 when it does not (never shows its URL) |

## Features done

| Block | FRs | Rules worth knowing |
| --- | --- | --- |
| A · Projects and epics | FR-01 – FR-04 | Archive hides a project or epic; it can be restored |
| B · Requirements | FR-05 – FR-08 | Code is unique per project (stored in upper case, `FR-05` suggested); acceptance criteria are required; no new requirements in an archived epic; the list hides archived epics unless that epic is picked; status (`waiting` / `failed` / `verified`) is computed from the latest run of each linked test, never stored; a wrong filter value returns 400 |
| C · Test cases | FR-09 – FR-13 | A test case links only to a requirement of the same project whose epic is not archived; steps need an action and an expected result and are always numbered 1..n (every change renumbers them); a copy gets new, independent steps and no run history; earlier run results keep their own copy of each step, so editing or deleting steps never changes history |
| D · Sprints | FR-14 – FR-17 | Sprint names are unique inside a project and the end date cannot be before the start date; a sprint holds only requirements of its own project (an archived epic's requirements cannot be added; one wrong id rejects the whole request); states only move forward, Planned → Active → Closed; a sprint starts only with at least one requirement and when no other sprint of the project is active; a closed sprint is read-only; adding or removing requirements never touches test cases or run history; no database schema change |
| E · Execution and live status | FR-18 – FR-24 | See below |
| Demo data | — | DentEase sample project and demo scenario: see [Demo data](#demo-data-dentease) and [DEMO.md](DEMO.md) |
| Interface | — | Sidebar, breadcrumbs, project overview and verification map: see [Interface](#interface) |

## Interface

The pages share one layout: a sidebar with the project's sections (Overview,
Requirements, Sprints, Board, Traceability) and a breadcrumb trail on top. Below
1024 px the sidebar turns into a header with a scrolling row of sections.

- **Overview** (`/projects/<id>`): how many requirements are verified, failed or
  waiting, how many test cases pass, the active sprint and its days left, and the
  **verification map**: one row per epic, one tile per requirement, coloured and
  labelled by its status. Every number is counted from the database when the page
  is read (`app/views/stats.py`); nothing is stored or estimated. The overview covers
  active epics, like the requirement list's default filter.
- **Board**: the split bar shows verified / failed / waiting; each card shows its
  tests as small squares and the last run. A card that changes column in a live
  update is outlined for a moment (off when the system asks for reduced motion).
- **Status** is never shown by colour alone: every badge and tile has an icon and a
  word. Text colours reach at least 4.5:1 contrast.
- **Light and dark theme**: the button in the top bar switches; until a visitor chooses, the
  system's setting decides. The choice is kept in the browser (`localStorage`). Both themes use
  the same colour names in `style.css`; `app/static/theme.js` only sets which values count.
- **No outside files**: system fonts, icons as SVG files of the app, bars drawn as SVG.
  The Content Security Policy (`default-src 'self'`) needs no exception: no inline
  styles or scripts, no CDN.
- Pages that change data for good (delete a step, start or close a sprint) ask first
  on a confirmation page that says what will happen.

## How a result becomes a status (Block E)

The rules from the briefing, in `app/status.py` (pure functions, unit tested):

| If… | …then |
| --- | --- |
| any step of a run failed | the test **failed** |
| every step of a run passed | the test **passed** |
| some steps were not run and none failed (or the test never ran) | the test is **not run** |
| any linked test failed | the requirement **failed** |
| every linked test passed | the requirement is **verified** |
| otherwise, including a requirement with **no tests** | the requirement is **waiting for tests** (never verified) |

Sprint progress = the share of its requirements that are verified, plus the counts per status.

- **Never stored.** Statuses are computed from the latest run of each test every time a page is read, so they can never go stale. Only the raw step results (`pass`, `fail` or empty) are stored.
- **Live board.** The board page fetches its columns again every 5 seconds (`app/static/app.js`, a file because the Content Security Policy blocks inline scripts) and pauses while the tab is hidden. Without JavaScript a reload shows the same.
- **Runs are history.** A run is saved once and never edited or deleted. Each step result keeps a copy of the step's text, so editing, moving or deleting steps later does not change earlier runs; their page says when the steps have changed since.
- **Concurrency.** The run form carries a fingerprint of the steps it showed: if a step was changed before the run is saved, the run is refused (409) and the form shows the current steps. Saving a run and changing steps lock the test case row (`SELECT … FOR UPDATE`), adding or removing a sprint's requirements locks the sprint row, and creating or editing a requirement or sprint and starting or closing a sprint lock the project row, so parallel requests are handled one after another and a requirement code or sprint name cannot be used twice. A request that needs two locks takes the project first, so requests do not deadlock. The same run is not saved twice: the submit button disables itself, each form has a one-time key kept in the session, and the form says which run was the latest when it was opened, so a copy sent at the same moment is recognised (same tester, same results). Opening the form again and repeating the test always saves a new run.

Known limits (decisions, not bugs):

- The latest run decides a test's status even if steps were changed after it; the pages warn "run the test again" in that case.
- A closed sprint shows the current status of its requirements, not a snapshot from the day it closed.
- A test can run only when it has steps and its epic is not archived.
- Who ran a test is a typed name ("Run by"); there are no user accounts (roles are an optional feature), only the shared edit password.
- Two browsers sending at the same moment both save a run if the tester name, a result or a note differs (both are real runs). If all are the same, the second counts as a copy and is not saved.

## Demo data (DentEase)

A fictional sample project for the presentation: **DentEase – Dental Appointment System**
(`app/demo.py`). The step-by-step demo is in [DEMO.md](DEMO.md).

| What | Content |
| --- | --- |
| Epics | User Management, Appointment Booking, Payment System, Appointment Management, Notifications |
| Requirements | FR-01 – FR-15, each with acceptance criteria |
| Test cases | 25, with 68 numbered steps (action and expected result) |
| Test runs | 25 historical runs between 2 and 16 Dec 2026: passed, failed and partly run, with evidence notes and fictional defect ids (DE-112 …) |
| Sprints | Sprint 1 *Closed* (100% verified), Sprint 2 *Active* (2 verified · 2 failed · 2 waiting), Sprint 3 *Planned* |
| Special cases | Failed then passed on retest (FR-02, FR-05, FR-06, FR-09); still failing after a retest (FR-07); a run with steps not run (FR-08); a requirement without tests that stays *waiting* (FR-15) |

Add it in one of two ways:

```bash
flask --app wsgi seed-demo                     # local, or inside the container
SEED_DEMO=1 python wsgi.py                     # or set SEED_DEMO=1 at start-up
```

How the seed keeps data safe:

- **Idempotent.** If a project with that exact name exists (also when archived), nothing is
  written. Running it again, or restarting with `SEED_DEMO=1`, never makes a second copy.
- **Insert only.** It never updates or deletes a row; data entered by users stays exactly as
  it was (checked by a test and on PostgreSQL by comparing the rows before and after).
- **All or nothing.** One transaction: if anything fails, nothing is written; at start-up the
  error is logged and the app still starts.
- **Parallel starts.** On PostgreSQL an advisory lock makes two instances that start at the
  same moment seed one after the other, so only one copy is created.
- **Reproducible.** Every value, including the dates, is fixed in the code.

## Engineering rules followed

- Stateless app; all data is in the VibeHub database
- Pinned base image (`python:3.13.18-slim-trixie`), non-root user, `HEALTHCHECK`
- Exact versions for every dependency
- Graceful shutdown: 20 seconds on SIGTERM
- `.env*` is ignored by Git and Docker

## AI use

See [AI-LOG.md](AI-LOG.md).
