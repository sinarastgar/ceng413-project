# AI use log

The course allows AI assistants with four rules: I can explain every line,
I keep this log, no secrets go into the chat or the repo, and AI code passes
the same pipeline checks.

| Date | Tool | Task | What I changed or checked | Mistake the AI made |
| --- | --- | --- | --- | --- |
| 2026-12-05 | Claude Code | Read the course slides and the term project brief; wrote PLAN.md | Checked the FR list against the class recording | — |
| 2026-12-08 | Claude Code | Project skeleton: Flask app, `/healthz` and `/readyz`, status rules, unit tests, Dockerfile, CI pipeline, local check script | Ran `./scripts/check.sh` (all gates green) and called the health endpoints | First named the status function `test_status`; pytest would collect it as a test, so it was renamed to `case_status` |
| 2026-12-11 | Claude Code | Rotated the GitHub token used by VibeHub | Deleted both old tokens, made a new one (scopes `repo`, `workflow`, 30 days) and pasted it straight into VibeHub | A token was shown in a chat screenshot, so it counted as leaked ("a pushed secret is a burned secret"); it was revoked, not reused. The AI also noticed a trailing space in the pasted token and removed it |
| 2026-12-11 | Claude Code | Database layer (SQLAlchemy, `DATABASE_URL`), CSRF protection, security headers, FR-01 – FR-04 (projects and epics) with tests | Ran all gates: ruff, 30 tests, bandit, pip-audit, detect-secrets | A test still passed a fake PostgreSQL URL; after the database layer it would try to connect, so the test now also sets an in-memory SQLite URL |
| 2026-12-16 | Claude Code | First VibeHub build (release `20261216.1`) failed the image-scan gate; fixed the 16 HIGH findings that have a published fix in the Dockerfile | Local Docker build, checked package versions and pip removal inside the image, ran the image against PostgreSQL 16.6 (`/healthz`, `/readyz`, `/` all 200, tables created, HEALTHCHECK healthy), reran all gates (ruff, 30 tests, bandit, pip-audit, detect-secrets). Details in the section below | My local checks only scanned `requirements.txt`, not the container image, so the OS packages and pip's vendored libraries were missed before the first platform build |
| 2026-12-16 | Claude Code | VibeHub rebuild (release `20261216.2`, commit `a4f0d6b`) and first deploy | Rebuild passed every gate (secret-scan, SAST, SCA, image-scan 0 critical/high/medium with a fix, `gate.passed: true`); deployed with release notes; pod Running 1/1, 0 restarts, Kubernetes probes `/healthz` and `/readyz` return 200 (database reachable). Release id `ad6039c4-84b9-48e9-b32f-8662dc600e3c` | — |
| 2026-12-17 | Claude Code | Checked the live service after `SECRET_KEY` was set; FR-05 – FR-08 (create, edit, filter requirements; linked tests) | Live: pod ready, probes 200, the random-key warning is gone from the start-up log (the secret value was never read). Session/CSRF checked locally on the release image with 2 gunicorn workers and PostgreSQL: no token / wrong token / no cookie → 400, 20 valid posts → all accepted, session still valid after a restart only when `SECRET_KEY` is set. FR-05 – 08: 44 new tests (ruff, bandit, pip-audit, detect-secrets green). No database schema change | Two tests checked a validation message on a project with no active epic, where the form is not shown at all, so they failed; they were fixed to test the real path, and a separate test now covers the "no active epic" case. The AI also first silenced an unused import with an `__all__` trick instead of removing it |
| 2026-12-17 | Claude Code | VibeHub build and deploy of FR-05 – FR-08 (release `20261217.1`, commit `e749d55`) | Every scan gate passed (secret-scan, SAST, SCA, image-scan: 0 findings with a fix; the same 109 NOFIX remain, not gating). Deployed with release notes; pod Running 1/1, 0 restarts, `/healthz` and `/readyz` 200, no random-key warning. Release id `252bfcbc-878f-46a8-bada-68d97a57fc76` | — |
| 2026-12-17 | Claude Code | FR-09 – FR-13: test cases linked to requirements, ordered steps (add, move, edit, delete), edit and re-link, copy with steps | Read the official brief (`TermProject.pptx`: "link to requirements, ordered steps, copy"); no `AGENTS.md` exists in this repo. 52 new tests (validation, cross-project links, invalid ids, independent copied steps, run history kept, renumbering); all gates green (126 tests). PostgreSQL 16.6 smoke test with real CSRF: data made by the live FR-01 – 08 image stayed readable after switching to the new image (no schema change), 19/19 checks passed. Checked the pages in a browser, desktop and mobile width | The first copy function built the new test case before reading the original's steps, so SQLAlchemy flushed a half-built object (SAWarning); fixed by building the steps first, and the tests now run with SQLAlchemy warnings as errors. The delete page said "the steps after it move up" even for the last step; found in the browser check and fixed |
| 2026-12-17 | Claude Code (VibeHub MCP) | Build and deploy FR-09 – FR-13 (commit 27f0d63) as release `20261217.2` | CI green; VibeHub build `vibehub-build-f4ee002c-165474` passed every gate (secret-scan, SAST, SCA, image-scan: 0 high/critical with a fix; 109 NOFIX unchanged). Release notes shown to and approved by the student before deploy. Pod 1/1 ready, 0 restarts, `/healthz` and `/readyz` 200, no SECRET_KEY warning; public web still off | None in this step. Only the known gunicorn control-server line (TD-1) is in the log |
| 2026-12-17 | Claude Code | FR-14 – FR-17: sprints (create, edit, add and remove requirements, Planned → Active → Closed) | Read the brief ("Create, add and remove requirements, states") and PLAN.md. Chose and documented the rules the brief leaves open: one active sprint per project, a sprint needs a requirement to start, closed sprints are read-only, all-or-nothing when adding. 64 new tests (pure state rules, validation, cross-project and invalid ids, invalid transitions, CSRF, history kept); 190 tests and all gates green. PostgreSQL 16.6 smoke test with real CSRF: data and a recorded test run made with the live FR-01 – 13 image survived the switch (no schema change), 28/28 checks, 0 cross-project links, at most 1 active sprint per project. Checked every page in a browser at desktop and 375 px width | The first sprint page offered a "Start sprint" button that could only fail (empty sprint, or another sprint active) and led to an error page; now the page says why instead. The mobile check also found tables wider than the screen (the new sprint table, and the older epic and requirement tables): fixed with CSS so a wide table scrolls by itself |
| 2026-12-17 | Claude Code (VibeHub MCP) | Build and deploy FR-14 – FR-17 (commit d106ed4) as release `20261217.3` | CI green; VibeHub build `vibehub-build-f4ee002c-038cb6` passed every gate (secret-scan, SAST, SCA, image-scan: 0 high/critical with a fix; 109 NOFIX unchanged). Release notes shown to and approved by the student before deploy. Pod 1/1 ready, 0 restarts, `/healthz` and `/readyz` 200; public web still off | None in this step. Only the known gunicorn control-server line (TD-1) is in the log |
| 2026-12-17 | Claude Code | FR-18 – FR-24: run a test with a result and note per step, derived test / requirement / sprint status, live sprint board, run history, traceability page | Re-read the brief (slides 3–6 and the demo on slide 9) and PLAN.md; kept the status rules exactly as on slide 6, with a requirement without tests never verified. Added concurrency protection: a steps fingerprint (409 if steps changed while running), row locks for runs, step edits and sprint changes, and a one-time form key. 59 new tests (rules, every FR, concurrency, history, the slide 9 demo flow through the real pages); 249 tests and all gates green. PostgreSQL 16.6 smoke test with real CSRF and truly parallel requests: 21/21; a run recorded before the release was unchanged (md5 of its rows), 0 integrity problems. Checked in a browser at desktop and 375 px, including the board updating by itself after a run saved in another tab | Two mistakes in its own tests: one checked the steps fingerprint after a refresh that threw the change away, one searched the whole page and matched the flash message. The first sprint list put a progress bar and badge in one cell that did not fit on a phone; found in the browser check and fixed. Changing the status labels ("passed" → "Passed", "waiting" → "Waiting for tests") broke 3 older tests that checked the exact text; updated them on purpose |
| 2026-12-17 | Claude Code (VibeHub MCP) | Build and deploy FR-18 – FR-24 (commit e907825) as release `20261217.4` | CI green; VibeHub build `vibehub-build-f4ee002c-938616` passed every gate (secret-scan 0, SAST 0, SCA and image-scan 0 critical / high / medium). Release notes shown to and approved by the student before deploy. Pod 1/1 ready, 0 restarts, `/healthz` and `/readyz` 200; public web access still off | None new; the known harmless `Control server error … /home/appuser` log line (TD-1) is still there |
| 2026-12-17 | Claude Code | DentEase demo data: idempotent, insert-only seed (`app/demo.py`, `flask seed-demo`, `SEED_DEMO=1`) and the demo scenario `DEMO.md` based on slide 9 | Checked every requirement's expected status against the slide 6 rules in a test; 21 new tests (content, form limits, rules, history, idempotency, archived copy, existing data byte-for-byte unchanged, reproducible, rollback on error, CLI, start-up, every page opens); 270 tests and all gates green. PostgreSQL 16.6: two containers started at the same moment with `SEED_DEMO=1` created exactly one project; the CLI and a restart changed nothing; the rows of an existing project were unchanged; real-CSRF page checks 9/9. Desktop and 375 px browser check | The start-up message was logged at INFO, which the container log does not show; raised to WARNING. Its first fictional treatment name was Turkish, although the data had to be in English; replaced. A test regex took the full stop after an email address as part of it. Long DentEase names showed two mobile layout bugs from earlier phases: a filter menu as wide as its longest sprint name pushed the requirements page sideways, and the sprint list kept names on one line (a `nowrap` added in Phase 5); fixed in CSS without changing the design |
| 2026-12-17 | Claude Code (VibeHub MCP) | Build and deploy the DentEase seed code (commit 207a7d5) as release `20261217.5` | CI green; VibeHub build `vibehub-build-f4ee002c-2bca0c` passed every gate (secret-scan 0, SAST 0, SCA and image-scan 0 critical / high / medium). Release notes shown to and approved by the student before deploy. `SEED_DEMO` not set, so the live database was not changed (no "Demo seed" line in the log). Pod 1/1 ready, 0 restarts, `/healthz` and `/readyz` 200; public web access still off | The VibeHub token was locked and the approval window did not appear at first; a second unlock request worked. Only the known TD-1 log line |
| 2026-12-17 | Claude Code (Claude in Chrome, VibeHub MCP) | Seed the live database with DentEase (configuration release `20261217.5.1`) | With the student's approval: added the plain env var `SEED_DEMO=1` on the VibeHub Configuration page (the MCP token has no `service:env` permission), then deployed the same image. Log: "Demo seed: created 'DentEase – Dental Appointment System' (5 epics, 15 requirements, 25 test cases, 68 steps, 25 test runs, 3 sprints)". Pod 1/1 ready, 0 restarts, `/healthz` and `/readyz` 200; public web access still off | Chrome's password manager filled a saved password into the empty `SECRET_KEY` field of the form, twice. Saving like that would have replaced the app's secret key. Caught before saving: the field was cleared and checked to be empty, so the existing key was kept (no secret value was read) |
| 2026-12-17 | Claude Code | Phase 7: interface redesign (sidebar, breadcrumbs, project overview with verification map, board, forms, empty states, confirmation pages) | Presentation only: no route, form field, schema or dependency change. All overview numbers come from `app/views/stats.py` and are checked against the database in `tests/test_ui.py` (29 new tests, 299 in all). Ran all gates (ruff, pytest, bandit, pip-audit, detect-secrets). In the browser: the slide 9 flow on DentEase (FR-16 added, sprint 29%, failed run moves the card to Failed, passing rerun moves it to Verified, 43%), steps moved, edited and deleted, test copied, sprint closed and started, filters, archive and restore; every page at 1280, 768 and 375 px without sideways scrolling; contrast computed for every colour pair | Five things caught while checking: (1) the status icon first went inside the badge markup and broke a test that reads the badge text, so the icon moved to CSS (an SVG mask); (2) an empty-state example used the word "Payments" and broke a test that checks an archived epic called "Payment" is hidden; (3) on tablets the page grid stretched the header and left a large gap; (4) the step action cell was a flex box and broke the table row borders; (5) the placeholder grey had 3.7:1 contrast and was darkened to 4.97:1. Two tests that read the old "2 verified · 1 failed · …" sentence now read the new colour key |
| 2026-12-17 | Claude Code | Built and deployed Phase 7 on VibeHub as release `20261217.6` (commit b4548dd) | Read the build logs before deploying: secret scan, SAST and SCA had 0 findings, the image scan had no high or critical finding (109 Debian CVEs without a published fix, not gating), build gate passed. Release notes shown to me and approved before the deploy. After the rollout: pod 1/1 ready with 0 restarts, `/healthz` and `/readyz` 200, start-up log says the DentEase data already exists and nothing changed. Public web access stays off | — (the known gunicorn control-server warning, TD-1, is still in the start-up log) |
| 2026-12-17 | Claude Code | Phase 8: technical debt (TD-1 gunicorn control socket off, TD-2 base image digest, N+1 queries, container review) | 307 tests (8 new in `tests/test_queries.py`), all gates green; image built and run locally read-only with dropped capabilities: no start-up error, health 200, clean SIGTERM exit; query counts checked on SQLite and PostgreSQL 16.6; a reverted fix made the new test fail (65 → 129 queries), so the test catches N+1 | The earlier NOFIX plan ("a rebuild picks the fix up") was wrong: the build server reuses the cached `apt-get upgrade` layer. Fixed with a dated refresh line. It also first wrote that Debian had no fix for all 109 after comparing only 4 packages; before the commit it compared every package the log names and corrected the text |
| 2026-12-18 | Claude Code (VibeHub MCP) | Built and deployed Phase 8 as release `20261218.1` (commit 52602d9) | Read the build logs first: base image fetched by the pinned digest, the upgrade layer was built fresh (8 packages updated, not taken from the cache), 0 findings in secret scan, SAST and SCA, build gate passed, 115 NOFIX findings (109 before). I approved the release notes before the deploy. After it: pod 1/1 ready, 0 restarts, `/healthz` and `/readyz` 200, no `/home/appuser` error, DentEase "already exists; nothing changed". Public web access stays off | — |
| 2026-12-18 | Claude Code (Claude in Chrome) | Set `SEED_DEMO` back to `0` on the live service (configuration release `20261218.1.1`, same image) | I approved the change. Chrome had again filled a saved password into the empty `SECRET_KEY` field; it was cleared without being read, and VibeHub listed `SEED_DEMO` as the only change. After the restart: pod 1/1 ready, 0 restarts, `/healthz` and `/readyz` 200, the seed no longer runs | — |
| 2026-12-18 | ChatGPT | Independent audit of the source archive (commit 33214b4) | It reported 6 findings. I had each one reproduced before any change: 2 real bugs, 1 outdated document, 1 open question, 2 that are not bugs today (see the audit section below) | — |
| 2026-12-18 | Claude Code | Reproduced the audit findings and fixed 1, 2 and 5 (row locks, `last_run` in the run form, documents) | Parallel requests on a local PostgreSQL 16.6, before and after; 14 new tests (10 run everywhere, 4 need PostgreSQL): 7 fail on the old code, the other 7 guard behaviour that must stay; all gates green. No migration, live system not touched | Its first version of the sprint edit fix locked the row but kept the old state in memory, so an edit could still change a sprint closed meanwhile. The new test caught it (`populate_existing=True`). It also first called finding 3 a bug, then saw that the same results are possible without parallel requests. The secret scan stopped an example database URL with a password in a test comment; the password was removed, not allowlisted |
| 2026-12-18 | Claude Code (VibeHub MCP) | Built and deployed the audit fixes as release `20261218.2` (commit 2fa290d) | Read the build logs first: 0 findings in secret scan, SAST and SCA, build gate passed, 117 NOFIX findings (115 before; the system and Python layers came from the cache, so the packages are the same and only the vulnerability database is newer). I approved the release notes before the deploy. After it: pod 1/1 ready, 0 restarts, `/healthz` and `/readyz` 200, `SEED_DEMO` still `0`, public web access still off. The fixes themselves were tested on a local PostgreSQL, not on the live data | — |
| 2026-12-19 | Claude Code | View Mode and Edit Mode: public pages are read-only, a password unlocks editing (`app/access.py`) | 35 new tests: all 21 changing routes refuse direct POST, PUT, PATCH and DELETE requests and the database stays the same; 8 of the tests fail when the check is removed. Full suite on SQLite and on PostgreSQL 16.6, all gates green, tried in the browser and with 2 gunicorn workers. No migration, no new dependency, live system not touched | Its first version left editing open to everybody when the password was not set. I asked for the opposite: no password means View Mode only |
| 2026-12-19 | Claude Code (VibeHub MCP) | Built and deployed View Mode / Edit Mode as release `20261219.1` (commit bfe674e) | Read the build logs first: 0 findings in secret scan, SAST and SCA, build gate passed, 123 NOFIX findings (117 before; no package of ours was added, and the log names only 50). I approved the release notes before the deploy, set `EDIT_PASSWORD` as a secret myself and switched the public address on myself; the AI never saw the password | — |
| 2026-12-19 | Claude Code (built-in browser) | Checked the public site and fixed what it found | All 87 pages have the same text as the local DentEase demo, so only fictional data is public. 84 requests to change data without the password: all 403. I tried Edit Mode and Log out myself. Found: the site also answered on `http://`, where a typed password would travel unencrypted. Fixed with a redirect and HSTS; 4 of the 5 new test cases fail on the old code | It had checked the app before publishing but only thought of plain HTTP when it saw the live site |
| 2026-12-19 | Claude Code (VibeHub MCP) | Built and deployed the HTTPS fix as release `20261219.2` (commit b11345f), and updated the Market page (English and Turkish) | 357 tests pass. The 4 PostgreSQL tests were skipped and **not rerun** for this release; they last passed on 19 Dec with the code of `20261219.1`. Build: 0 findings in secret scan, SAST and SCA, gate passed, still 123 NOFIX. Live: `http://` answers 301 to `https://` with no loop, HSTS is sent, the data is unchanged, 5 of 5 changes without the password refused. I approved each step | It had written that the NOFIX findings new since 18 Dec cannot be named; comparing the logs line by line names 4 of them (see "Final release" below) |
| 2026-12-19 | Claude Code | Dark theme with a button in the top bar (`app/static/theme.js`, colours in `style.css`) | 365 tests pass (8 new), 4 PostgreSQL tests skipped. Contrast measured in the browser on every page in both themes; no Python code of the app changed. I asked to see screenshots before anything was committed | On a phone its first version put the button where "Log out" stands, so that text broke into two lines; it moved the button next to the logo |
| 2026-12-19 | Claude Code (VibeHub MCP) | Built and deployed the dark theme as release `20261219.3` (commit fa1ff82), the final release; updated the Market page (English and Turkish) | 365 tests pass, also in GitHub Actions. The 4 PostgreSQL tests were skipped and **not rerun**. Build: 0 findings in secret scan, SAST and SCA, gate passed, still 123 NOFIX. Live: both themes work, the text of 8 main pages is the same as before, 5 of 5 changes without the password refused. I approved each step | It saw only after the deploy that Cloudflare lets browsers keep the old stylesheet for up to 4 hours; a hard reload shows the new one |

## 2026-12-16 — VibeHub build 1: image-scan failure

**Failure.** Build `vibehub-build-f4ee002c-18cb41` (commit `0570cac`, release
`20261216.1`). Clone, secret-scan, SAST, SCA, image build, size check and push
passed. The **image-scan** step stopped the build: `BLOCK: policy enforcement
(16 findings, max=0)`, policy `enforce`, minimum severity `high`.

**Root cause.** The image scan checks the whole container, not only my
`requirements.txt` (which SCA and pip-audit had already passed). Two sources:

1. *Debian packages in the base image* `python:3.13.18-slim-trixie` (Debian 13.8)
   were older than published security fixes. No newer base tag existed on
   16 Dec 2026, so changing the tag alone could not fix it.
2. *pip's vendored libraries.* The base image ships pip, which carries its own
   copies of `msgpack`, `urllib3` and `setuptools` (`pkg_resources`). They are
   not my dependencies and the app never uses pip at runtime.

| Package (installed) | HIGH CVE(s) with a fix | Fixed version | Source |
| --- | --- | --- | --- |
| libc6, libc-bin 2.41-12+deb13u5 | CVE-2026-136270 | 2.41-12+deb13u6 | Debian |
| openssl, libssl3t64, openssl-provider-legacy 3.5.9-1~deb13u1 | CVE-2026-107494, CVE-2026-124709 | 3.5.10-1~deb13u1 | Debian |
| libzstd1 1.5.7+dfsg-1 | CVE-2026-124851 | 1.5.7+dfsg-1+deb13u1 | Debian |
| passwd, login.defs 1:4.17.4-2 | CVE-2026-150246 | 1:4.17.5-0+deb13u1 | Debian |
| msgpack 1.1.2 | CVE-2026-114613, GHSA-6v7p-g79w-8964 | 1.2.3 | pip (vendored) |
| setuptools 70.3.0 | CVE-2025-47273 | 78.1.1 | pip (vendored) |
| urllib3 2.7.0 | CVE-2026-97687, CVE-2026-97689 | 2.8.0 | pip (vendored) |

(16 HIGH findings in total; the same packages also had MEDIUM CVEs that the
same fixes cover.)

**Remediation (Dockerfile only).**

- Kept the pinned base tag `python:3.13.18-slim-trixie`.
- Added `apt-get update && apt-get upgrade -y --no-install-recommends`, then
  cleaned the apt lists. This installs the fixed Debian versions of packages
  the image already has; it adds no new packages.
- After `pip install -r requirements.txt`: `pip uninstall -y pip` and removed
  `/usr/local/lib/python3.13/ensurepip/_bundled`, so the vulnerable vendored
  copies are not in the image at all.
- Non-root user `appuser` (uid 10001) is unchanged. No scanner setting,
  ignore file or severity threshold was changed: nothing was suppressed.

**Verification (local, 16 Dec 2026).**

- `docker build` succeeded.
- Inside the image: `id` gives `uid=10001(appuser)`; no `pip` binary,
  `import pip` fails, `ensurepip/_bundled` is gone; no msgpack, urllib3 or
  setuptools files anywhere in the image.
- Package versions now: libc6/libc-bin 2.41-12+deb13u6, openssl/libssl3t64/
  openssl-provider-legacy 3.5.10-1~deb13u1, libzstd1 1.5.7+dfsg-1+deb13u1,
  passwd/login.defs 1:4.17.5-0+deb13u1, all equal to the fixed versions.
- Ran the image with a PostgreSQL 16.6 container (same major version as the
  VibeHub component): `/healthz` 200, `/readyz` 200 with `database_ok: true`,
  `/` 200, all 9 tables created at start-up, Docker HEALTHCHECK `healthy`.
  Removing pip does not affect start-up.
- `./scripts/check.sh`: ruff passed, 30 tests passed, bandit no issues,
  pip-audit no known vulnerabilities, detect-secrets no secrets.
- Platform confirmation: rebuild `vibehub-build-f4ee002c-6180a4` (release
  `20261216.2`, commit `a4f0d6b`) passed the image scan with no findings at
  or above HIGH that have a fix (`Passed — no findings at/above high`), and
  the build gate passed. Deployed on 16 Dec 2026; the pod is ready and both
  health probes return 200.

### Remaining NOFIX findings (not gating)

The same scan listed **109 findings without a published fix** ("NOFIX"); the
rebuild (release `20261216.2`) still lists the same 109.
The platform does not gate on them because there is no fixed version to move
to; a later rebuild picks a fix up once Debian publishes it. I did not hide
or ignore them. The ones shown in the log:

| Package(s) | CVE(s) | Severity |
| --- | --- | --- |
| util-linux libraries: bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1 (2.41.5-0+deb13u1) | CVE-2026-76642, CVE-2026-78408, CVE-2026-78409, CVE-2026-78410 / CVE-2026-3184 | HIGH / MEDIUM |
| dpkg 1.22.22 | CVE-2026-91094 | HIGH |
| libacl1 2.3.2-2+b1 | CVE-2026-54369 / CVE-2026-54370 | HIGH / MEDIUM |
| libncursesw6 6.5+20250216-2 | CVE-2025-69720 | HIGH |
| gcc-14-base, libgcc-s1 14.2.0-19 | CVE-2026-102010, -114690, -114691, -115455, -125709, -95619 | MEDIUM |
| libc6, libc-bin | CVE-2026-145112, CVE-2026-148716 | MEDIUM |
| libpam0g, libpam-modules, libpam-modules-bin, libpam-runtime 1.7.0-5 | CVE-2026-54411 | MEDIUM |
| libattr1 1:2.5.2-3 | CVE-2026-54371 | MEDIUM |
| libbz2-1.0 1.0.8-6 | CVE-2026-42250 | MEDIUM |

The log shortened the other 59 ("... 59 more without a published fix"); the
full list is on the build page in VibeHub. Plan: check the NOFIX list on
every rebuild and keep the `apt-get upgrade` step, so fixes arrive as soon
as Debian publishes them.

Update 17 Dec 2026 (Phase 8): the plan above did not work as written. The build
log shows `Using caching version of cmd: RUN apt-get update ...`, so rebuilds reused
the old upgrade layer. I ran a fresh upgrade of the pinned amd64 base on 18 Dec: every
package in the table above still has the version it was reported with, so Debian has no
fix for those yet. The 59 findings the log hides could not be compared. The image scan
of release `20261218.1` (18 Dec) lists **115**: the 50 it names are the same packages and
CVEs as above, the 6 new ones are in the part the log hides, so I do not know which they
are. VibeHub lists no fixable vulnerability at its
alert level in the running build. The Dockerfile now has a dated line that changes the
layer on purpose.

## 2026-12-18 — Independent audit by ChatGPT

ChatGPT read the source archive of commit 33214b4. It reported that the core architecture
and the five feature blocks are there, that its own checks of the status rules passed, and
six findings. Each was reproduced before anything was changed.

**1. Two copies of one run form (confirmed bug, fixed).** The one-time key is kept in the
session cookie. Two copies sent at the same moment both carry the cookie from before the
first was saved, so both passed the check; the row lock only put them one after the other.
Fix: the form also sends the id of the latest run it knew. With the test case locked, a run
by the same tester with exactly the same results and notes, saved after the form was opened,
counts as the same run. Opening the form again and repeating the test still saves a new run.
Known limit: if one tester opens the form in two tabs and enters the same results in both,
the second is seen as a copy.

**2. Duplicate requirement codes and sprint names (confirmed bug, fixed).** The app checked
that a code or name was free and then saved it, with no lock in between and no unique
constraint in the database. Fix: creating and editing lock the project row first. A unique
constraint would be a second safety net, but needs a migration of the live database, so it
was not added before the presentation.

**3. Sprint locking (theoretical).** Starting a sprint while its last requirement is removed
can leave an active sprint without requirements, but removing it just after the start does the
same and is allowed. Lock order was reviewed: project, then sprint, everywhere; a test sends
eight different changes at once and PostgreSQL reported no deadlock.

**4. NOFIX 115 instead of 109 (open).** The scan log names 50 findings and hides 65. The
full report is stored in VibeHub, but the VibeHub tools cannot read it. The 6 new ones are
not identified yet. None has a published fix and the build gate passed. The next build, `20261218.2`,
lists 117 with the same system packages, so those 2 come from a newer vulnerability
database; the same may be true for the 6, but that is not proven.

**5. Old numbers in the documents (confirmed, fixed).** DEMO.md said 270 tests; checkboxes in
PLAN.md were ticked only where the repo or the live service shows the work is done.

**6. Full run history (limitation, later).** Numbers are in PLAN.md section 11.

| Two requests at the same moment, 30 rounds each | Before | After |
| --- | --- | --- |
| Same run form: rounds that saved 2 runs | 30 | 0 |
| Requirement code, create + create: duplicates | 30 | 0 |
| Requirement code, edit + edit | 30 | 0 |
| Requirement code, create + edit | 30 | 0 |
| Sprint name, create + create | 30 | 0 |
| Sprint name, edit + edit | 30 | 0 |
| Sprint name, create + edit | 30 | 0 |
| Automated tests | 307 passed | 317 passed, and 4 more with PostgreSQL |

## 2026-12-19 — Final release: NOFIX findings

Release `20261219.3` lists **123** findings without a published fix; none blocks the build.
They are not fixed, and nobody has checked which of them the app is exposed to. The log names
only the first 50 in alphabetical order. Comparing the logs of all builds gives:

| Scan | Findings | What is known about the new ones |
| --- | --- | --- |
| up to 17 Dec | 109 | |
| `20261218.1` | 115 (+6) | Not named: all 6 are in the hidden part |
| `20261218.2` | 117 (+2) | Both named: CVE-2026-146838 in `libc6` and `libc-bin` |
| `20261219.1`, `20261219.2` and `20261219.3` | 123 (+6) | 2 named: CVE-2026-146837 in `libc6` and `libc-bin`; 4 are in the hidden part |

CVE-2026-146838 was rated HIGH on 18 Dec and MEDIUM on 19 Dec. Both CVEs are in packages
whose version did not change, so they come from a newer vulnerability database, not from a
change in the project. 10 findings stay unnamed; the full reports are stored in VibeHub.
