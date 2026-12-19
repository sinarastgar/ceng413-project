# CEng413 Term Project: Plan

**Product:** a tracker for requirements, sprints and tests, published on VibeHub.
**Type:** individual project · **Presentation:** Tuesday 22 December 2026
**Source:** `TermProject.pptx` and `sample-prompt.md` in the instructor's repo
(`github.com/mehmet-kahraman/okan-uni-ceng413`, folder `Term Project`).

> The slides only name the five feature blocks and their FR ranges. The FR split
> below is my reading of them. Check it against the rest of the 1 December class
> recording and fix any FR that differs.

---

## 1. Tech stack (suggested)

| Part | Choice | Why |
| --- | --- | --- |
| Language / web | Python 3.13 + Flask, server-rendered HTML (Jinja) | You already built a Flask + PostgreSQL app in HW-2. The course labs use Python tools. |
| Database | PostgreSQL from VibeHub (`DATABASE_URL`) | Rule: stateless app, data in a VibeHub database |
| Tests | pytest | Course tool. The status rules make good unit tests. |
| Lint | ruff | Fast, one tool |
| Security | bandit (SAST), pip-audit (dependencies), detect-secrets (secrets) | The same three checks as the Week 8 lab |
| Container | `python:3.13-slim` (pinned), non-root user, `HEALTHCHECK` | Rules from Weeks 4–8 |
| Pipeline | `.github/workflows/ci.yml` + the VibeHub build | "Unit tests and a pipeline with a security check" |

Live status: the status is **computed when the page is read** (never stored), and the
board refreshes itself every few seconds. Once QA saves a result, the requirement and
the sprint show it.

---

## 2. Data model

```
Project ─┬─ Epic (priority) ─── Requirement (acceptance criteria)
         │                          │
         └─ Sprint (state) ─────────┤  (sprint ⇄ requirement, many-to-many)
                                    │
                               TestCase ─── TestStep (order)
                                    │
                               TestRun ─── StepResult (pass/fail, note, evidence)
```

- `Project`: name, description, archived
- `Epic`: project, title, priority (High / Medium / Low)
- `Requirement`: epic, code (FR-x), title, description, acceptance criteria
- `Sprint`: project, name, start/end, state (Planned → Active → Closed)
- `TestCase`: requirement, title, preconditions
- `TestStep`: test case, order, action, expected result
- `TestRun`: test case, who, when → `StepResult` per step

---

## 3. Features (FR-01 to FR-24)

**Block A · Project and epic**
- FR-01 Create a project
- FR-02 Edit / archive a project
- FR-03 Create an epic with a priority
- FR-04 Edit / archive an epic

**Block B · Requirements**
- FR-05 Create a functional requirement under an epic
- FR-06 Edit a requirement and its acceptance criteria
- FR-07 Filter requirements (epic, priority, status, sprint)
- FR-08 Show the tests linked to a requirement

**Block C · Test cases**
- FR-09 Create a test case linked to a requirement
- FR-10 Add ordered steps (action + expected result)
- FR-11 Reorder / edit / delete steps
- FR-12 Edit a test case
- FR-13 Copy a test case (with its steps)

**Block D · Sprint**
- FR-14 Create a sprint
- FR-15 Add requirements to a sprint
- FR-16 Remove requirements from a sprint
- FR-17 Sprint states: Planned → Active → Closed

**Block E · Execution and live status**
- FR-18 Run a test: set pass / fail for each step
- FR-19 Add a note (evidence) to a step result
- FR-20 Test status derived from its steps
- FR-21 Requirement status derived from its tests
- FR-22 Sprint progress derived from its requirements
- FR-23 Sprint board (columns by status) that updates live
- FR-24 Run history per test case

### Core logic (write these unit tests first)

```python
def test_status(step_results):          # one run of one test case
    if any(r == "fail" for r in step_results): return "failed"
    if step_results and all(r == "pass" for r in step_results): return "passed"
    return "not_run"

def requirement_status(test_statuses):  # latest run of each linked test
    if any(s == "failed" for s in test_statuses): return "failed"
    if test_statuses and all(s == "passed" for s in test_statuses): return "verified"
    return "waiting"                    # some tests have not run (or none yet)
```

---

## 4. Engineering checklist (graded rules)

- [x] Stateless app; all data in the VibeHub database
- [x] Dockerfile: pinned base image, non-root `USER`, `EXPOSE`, `HEALTHCHECK`
- [x] All keys and settings from environment variables; `.env*` in `.gitignore` and `.dockerignore`
- [x] Secret scan in the pipeline (detect-secrets)
- [x] `/healthz` (and `/readyz`) return 200; resource limits set on VibeHub
- [x] Unit tests + pipeline: lint → test → bandit → pip-audit → detect-secrets
- [x] README: how to run it locally and with Docker
- [x] `AI-LOG.md`: tool, task, what you changed, at least one mistake the AI made
- [ ] You can explain every line (the instructor may pick a file in the demo)

---

## 5. Timeline

Today is Saturday 5 December. There are 17 days until the presentation.

### Week 0 · Sat 5 – Sun 7 Dec · Setup
- [x] Finish `gh auth login`; create the private repo `ceng413-project` and push
- [ ] Create the GitHub personal access token (scopes `repo`, `workflow`)
- [ ] Watch the rest of the 1 Dec recording: VibeHub steps + the exact FR list
- [x] Sign in to VibeHub, connect the repo (the seed files `AGENTS.md`, `PRODUCT.md`, `docs/` were not added)
- [x] **Hello-world deploy:** Flask app with `/healthz` live on VibeHub

### Week 1 · Mon 8 – Sun 13 Dec · Base and publish (FR-01 – FR-13)
- [x] Database tables + connection from `DATABASE_URL`
- [x] Project and epic screens (FR-01 – 04)
- [x] Requirement screens, filter, linked tests (FR-05 – 08)
- [x] Test case + steps screens, copy (FR-09 – 13)
- [x] `ci.yml`: ruff + pytest + bandit, green
- [x] Deploy to VibeHub at the end of the week (first release 16 Dec, `20261216.2`)

### Week 2 · Mon 14 – Fri 18 Dec · Core flow (FR-14 – FR-24)
- [x] Sprints: create, add/remove requirements, states (FR-14 – 17)
- [x] Test execution with step results and notes (FR-18 – 19)
- [x] Derived status functions + their unit tests (FR-20 – 22)
- [x] Sprint board with auto refresh, run history (FR-23 – 24)
- [x] Add pip-audit + detect-secrets to the pipeline, all green
- [x] Resource limits on VibeHub (300m CPU, 350 MiB; read from the live pod on 18 Dec)

### Polish · Sat 19 – Mon 21 Dec
- [x] README, `AI-LOG.md`
- [x] Screenshot of a green pipeline (19 Dec)
- [ ] Optional, only if everything above works: roles + 403 for QA deleting a requirement
- [x] Prepare demo data (the DentEase sample project, see section 7)
- [x] Slides: not needed, the project is presented directly from GitHub
- [ ] Rehearse the demo twice on a local copy, so the live DentEase numbers stay as in DEMO.md

### Tue 22 Dec · Presentation

---

## 6. Demo script (about 5 minutes)

The full version, on DentEase data, is in [DEMO.md](DEMO.md).

1. Show the live app URL on VibeHub and the green pipeline.
2. Create a project and an epic (High priority).
3. Write a requirement with acceptance criteria.
4. Write a test case with three steps.
5. Create a sprint and put the requirement in it.
6. Run the test: pass two steps, **fail one** → the board shows the requirement as *failed*.
7. Run it again, all pass → the requirement becomes *verified*.
8. Show the unit tests for the status rules and the security checks in the pipeline.

---

## 7. Demo data: DentEase sample project

Decided on 16 Dec 2026. The demo data is a fictional project called
**"DentEase – Dental Appointment System"**. It is a *sample project inside
QualityTrack* (rows in QualityTrack's own tables), **not** a separate
application.

- [x] Added on 17 Dec 2026, after FR-01 – FR-24 were finished: 5 epics,
  15 requirements, 25 test cases, 68 steps, 25 historical runs, 3 sprints
  (Closed, Active, Planned). Code: `app/demo.py`; tests: `tests/test_demo.py`.
- [x] Idempotent, insert-only seed: `flask --app wsgi seed-demo` or `SEED_DEMO=1`.
- [x] The demo script (section 6) runs on DentEase data, step by step in
  [DEMO.md](DEMO.md).
- [x] Seed the live VibeHub database: done 17 Dec 2026 with the student's approval
  (`SEED_DEMO=1`, configuration release `20261217.5.1`).

---

## 8. Technical debt backlog

| # | Item | Why it matters | Found |
| --- | --- | --- | --- |
| TD-1 ✅ | **Gunicorn home directory permission.** *Fixed 17 Dec 2026 (Phase 8): `control_socket_disable = True` in `gunicorn.conf.py`; still non-root, works with a read-only root filesystem.* The user is created with `--no-create-home`, so at start-up gunicorn logs `Control server error: [Errno 13] Permission denied: '/home/appuser'`. The app still serves requests. | An error line in every start-up log; the gunicorn control server does not run. Fix options: give gunicorn a writable directory it may use, or turn the control server off in `gunicorn.conf.py`. Also present before the 16 Dec Dockerfile fix. | 16 Dec 2026, local image test |
| TD-2 ✅ | **Pin the base image by digest.** *Fixed 17 Dec 2026 (Phase 8): `FROM python:3.13.18-slim-trixie@sha256:168d3a5d…82a7`, checked with `docker buildx imagetools inspect` and the Docker Hub API.* `FROM python:3.13.18-slim-trixie` is pinned by tag only; a tag can be pushed again with different content. | Reproducible, tamper-proof builds: use `python:3.13.18-slim-trixie@sha256:…` and update the digest on purpose (for example when a new Debian security release lands). | 16 Dec 2026, image-scan fix |

---

## 9. Interface redesign (Phase 7)

Started 17 Dec 2026, after FR-01 – FR-24 and the demo data. Presentation only:
same routes, same form fields, same database schema, no new dependency.

- [x] One layout for every page: sidebar with the project's sections, breadcrumb
  trail, skip link, one stylesheet with named colours (`app/static/style.css`).
- [x] Project overview with real numbers (`app/views/stats.py`) and the
  verification map (one tile per requirement).
- [x] Board: split progress bar with a colour key, test squares on each card,
  short outline on a card that moved in a live update.
- [x] Status icons as same-origin SVG files, so the CSP stays `default-src 'self'`.
- [x] Empty states that say what to do next; confirmation pages that say what
  will change.
- [x] Desktop, tablet (768 px) and phone (375 px) checked in the browser; text
  contrast at least 4.5:1.
- [x] Regression tests: `tests/test_ui.py` (numbers match the database, navigation
  on every page, no inline style or script, empty states, confirmation pages).
- [x] Built and deployed on 17 Dec 2026 as release `20261217.6` (commit b4548dd).

---

## 10. Technical debt resolution (Phase 8)

Started 17 Dec 2026. No route, form, schema or UI change.

- [x] TD-1 and TD-2 fixed (section 8).
- [x] NOFIX review: a fresh `apt-get upgrade` of the amd64 base on 18 Dec leaves every
  package the scan log names at the version it was reported with, so Debian has no fix
  for those yet. The log hid 59 of the 109 findings. Scan of release `20261218.1`:
  **115** NOFIX (50 named, the same packages and CVEs as before; the 6 new ones are in
  the part the log hides), none gating. Found that the build server caches the upgrade layer; the Dockerfile now has a
  dated line to refresh it on purpose.
- [x] Container review: gunicorn is PID 1 (exec form) and stops cleanly on SIGTERM
  (exit 0; `graceful_timeout` 20 s fits in Kubernetes' default 30 s, the live pod's own
  value was not checked); probes `/healthz` and `/readyz`;
  about 100 MiB of the 350 MiB limit with 2 workers (measured locally).
- [x] N+1 queries removed: start page 68 → 7 queries, sprint list 65 → 6, overview
  20 → 16, requirement page 11 → 8; same on PostgreSQL 16.6. `tests/test_queries.py`
  checks the counts do not grow with data.
- [x] Unused code and dependencies: none found (every pinned package is needed).
- [x] `SEED_DEMO` set back to `0` on the live service on 18 Dec 2026, with the student's
  approval (configuration release `20261218.1.1`). DentEase is seeded; with `1` a deleted
  DentEase would come back on restart.
- [ ] Unlink the unused Redis component (needs the student's approval; not urgent).
- [x] Built and deployed on 18 Dec 2026 as release `20261218.1` (commit 52602d9); the
  `/home/appuser` error is gone from the live start-up log.

---

## 11. Independent audit (18 Dec 2026)

ChatGPT read the source archive of commit 33214b4. Claude Code reproduced every finding
before anything was changed. Root causes and before/after results: [AI-LOG.md](AI-LOG.md).

| # | Finding | Result | Action |
| --- | --- | --- | --- |
| 1 | Two copies of one run form at the same moment | Confirmed bug | Fixed |
| 2 | Duplicate requirement codes and sprint names | Confirmed bug (create and edit) | Fixed |
| 3 | Sprint locking is not consistent | No rule could be broken: each result also happens without parallel requests | Sprint edit now locks too (part of 2); the rest unchanged |
| 4 | 115 NOFIX findings instead of 109 | Open: the log names only 50 | Compare the full reports on VibeHub |
| 5 | Old test count and checkboxes | Confirmed | Fixed |
| 6 | Pages load the full run history | Limitation, not a problem at demo size | After the presentation |

- [x] Fixes 1, 2 and 5, with regression tests. No migration, no new dependency, no visible
  UI change.
- [x] Fixes committed and pushed on 18 Dec 2026, with the student's approval.
- [x] Built and deployed on 18 Dec 2026 as release `20261218.2` (commit 2fa290d).
- [ ] Finding 4: name the new NOFIX findings. The final release has **123**, 14 more than the 109
  of 17 Dec: 4 are named (CVE-2026-146837 and CVE-2026-146838, each in `libc6` and `libc-bin`),
  10 are in the part the log hides. None has a published fix. Details: [AI-LOG.md](AI-LOG.md).
- [ ] After the presentation, finding 6: load only the latest run of each test case.
  Measured locally with 36 tests: 19–51 ms per page with 3 runs per test, 0.7–1.5 s and
  231 MiB for one process with 400.

### Before handing in

- [x] Fixes live, CI green, pod healthy (18 Dec 2026)
- [x] The instructor can open the repo (public since 19 Dec 2026)
- [x] Screenshot of the green pipeline
- [ ] Two rehearsals (section 5)
- [ ] I can explain every line (section 4)
- [x] Public web address, after View Mode / Edit Mode was live and `EDIT_PASSWORD` was set
  (section 12)

## 12. View Mode and Edit Mode (19 Dec 2026)

Why: a public web address without any login would let everybody change the data. The platform
offers no login for this project, so the app checks it itself. Reading stays open.

- [x] One check for every request; closed when the password is missing or short
- [x] Guess limit, 4-hour sessions, log out, mode badge on every page
- [x] 35 new tests; all FR tests run unchanged in Edit Mode. No migration, no new dependency
- [x] Committed and pushed, built, deployed as release `20261219.1` (commit bfe674e), each with
  the student's approval
- [x] `EDIT_PASSWORD` set by the student as a secret on VibeHub; live site shows View Mode
- [x] Public web address switched on by the student: <https://ceng413-230212320.okan-uni.atptech.services>
- [x] Checked live: all 87 pages show only the DentEase data; 84 changes without the password
  refused; Edit Mode and Log out tried by the student
- [x] Found in that check: `http://` was not sent to `https://`. Fixed, with 5 test cases
- [x] The HTTPS fix is live as release `20261219.2` (commit b11345f):
  `http://` answers 301 to `https://`, without a redirect loop
- [x] Tests for this release: 357 pass. The 4 PostgreSQL tests were skipped and not rerun; they
  last passed with the code of `20261219.1`
- [x] Market page updated in English and Turkish (live address, View Mode / Edit Mode, 357 tests)
- Known limitation: 123 NOFIX findings remain in the image (see section 11, finding 4)

## 13. Dark theme (19 Dec 2026)

Presentation only: no route, form, database, permission or CSP change, no new dependency.

- [x] Light / dark button in the top bar; follows the system until the visitor chooses; the
  choice is kept in `localStorage`
- [x] 8 new tests (`tests/test_theme.py`): every colour exists in both themes, text contrast is
  at least 4.5:1, no rule has a fixed colour that ignores the theme
- [x] Text contrast measured in the browser on all pages, in View Mode and Edit Mode: lowest
  4.7:1 (light) and 5.4:1 (dark). Checked at 1280, 768 and 375 px
- [x] Live as release `20261219.3` (commit fa1ff82), **the final release**: both themes work,
  data and View Mode unchanged
- [x] Tests for this release: 365 pass. The 4 PostgreSQL tests were skipped and not rerun; they
  last passed with the code of `20261219.1`. No Python code of the app changed since `20261219.2`
- [x] Market page updated in English and Turkish (dark theme, 365 tests)
- Known limitation: 123 NOFIX findings remain in the image (section 11, finding 4)
- Known limitation: after a deploy, browsers may keep the old stylesheet for up to 4 hours
  (set by Cloudflare); a hard reload shows the new one
