# Demo scenario (about 6 minutes)

Based on slide 9 of the term project briefing:

> *Create a project, write a requirement and a test, put it in a sprint, run the test,
> fail one step, show the board change.*

The demo uses the fictional sample project **DentEase – Dental Appointment System**
(see [Demo data](README.md#demo-data-dentease)). It already holds realistic history, so the
board shows all three columns before anything is changed. All people, emails and defect ids
in it are made up.

## Before the demo

1. Make sure the DentEase project exists: `flask --app wsgi seed-demo` (local) or start the
   app once with `SEED_DEMO=1`. Running it again is safe: it never creates a second copy.
2. Open two browser tabs:
   - **Tab A** for the work (requirement, test, run).
   - **Tab B** on the DentEase board (Projects → DentEase → **Board**). It refreshes itself
     every 5 seconds.
   Live app: <https://ceng413-230212320.okan-uni.atptech.services>
3. Switch tab A to **Edit Mode**: **Edit** at the top right, then the edit password. Do it
   before sharing the screen. It lasts 4 hours. Tab B can show View Mode if it is opened in a
   private window, which is what visitors see.
4. Rehearse on a local copy. The live demo adds `FR-16` to DentEase; if `FR-16` already
   exists from a rehearsal on the same database, use the next free code (the form suggests it).

## Part 1 · The picture so far (1 minute)

| # | Role | Do | Show |
| --- | --- | --- | --- |
| 1 | Manager | Projects → **DentEase – Dental Appointment System** | 5 epics: User Management, Appointment Booking, Payment System, Appointment Management, Notifications |
| 2 | Manager | **Sprints** | Sprint 1 *Closed* (100% verified), Sprint 2 *Active* (33%), Sprint 3 *Planned* (0%) |
| 3 | Manager | Tab B: the board of Sprint 2 | **Waiting for tests**: FR-08, FR-12 · **Failed**: FR-07, FR-11 · **Verified**: FR-09, FR-10 |
| 4 | QA | Click **FR-07** → the test *Show a clear message for a declined card* → **Run history** | Run #1 failed (DE-131), run #2 still failed (DE-134): a retest that did not fix everything |
| 5 | QA | Back, **FR-09** → *Receive and download a payment receipt* → **Run history** | Failed once (DE-129), passed on retest → the requirement is verified. Open run #1: the note and the step text as they were at run time |

## Part 2 · Slide 9, live (3 minutes)

| # | Role | Do in tab A | Show |
| --- | --- | --- | --- |
| 1 | Manager | **Projects → New project**: show the form (name, description), then Cancel. DentEase itself was created the same way | Creating a project |
| 2 | Business analyst | DentEase → **Requirements → New requirement**. Epic *Appointment Booking*, code **FR-16**, title *Join a waiting list for a fully booked day*, acceptance criteria: *A patient can join the waiting list of a fully booked day. When a slot on that day becomes free, the first patient on the list is offered it by email.* → Save | The requirement is **Waiting for tests** (no tests yet, so it can never be verified) |
| 3 | QA analyst | On FR-16: **New test case** *Join the waiting list when no slots are free*. Add 3 steps: (1) *Search a fully booked day* → *"No free slots" and a "Join waiting list" button*; (2) *Select "Join waiting list"* → *The patient is on the list*; (3) *Cancel another patient's booking on that day* → *The first patient on the list gets an offer email* | Steps numbered 1–3 |
| 4 | Manager | Sprints → **Sprint 2** → add **FR-16** to the sprint | Tab B: FR-16 appears under **Waiting for tests** (7 requirements, 29% verified) |
| 5 | QA analyst | On the test case: **Run test**. Run by *your name*. Step 1 Pass, step 2 Pass, step 3 **Fail** with the note *No email was sent to the first patient on the list* → Save | Run page: test **Failed**, requirement FR-16 **Failed** |
| 6 | — | Look at tab B, without reloading | Within 5 seconds FR-16 moves to **Failed**; counts change to 2 verified · 3 failed · 2 waiting |
| 7 | QA analyst | **Run again**, all three steps Pass, note *Retest after the fix* → Save | Tab B: FR-16 moves to **Verified**, progress 29% → **43%** |
| 8 | QA analyst | The test case page → **Run history** | Both runs are kept: #1 Failed, #2 Passed (latest) |
| 9 | Manager | DentEase → **Traceability** | Epic → FR-16 → its test → the latest run's step results |

## Part 3 · Quality (1–2 minutes)

1. The status rules (slide 6) are pure functions in `app/status.py` with unit tests in
   `tests/test_status.py`. FR-15 *Notification preferences* has no tests, so it stays
   *Waiting for tests*: a requirement without tests is never verified.
2. The GitHub Actions run and the VibeHub build: secret scan, SAST, dependency scan, image
   scan, all green. 357 automated tests run in the pipeline, including the demo seed
   (`tests/test_demo.py`); 4 more send parallel requests to a local PostgreSQL
   (`tests/test_concurrency.py`).
3. Safety: editing steps never changes earlier runs; a run is refused (409) if its steps changed
   while it was being filled in; CSRF protection on every form.
4. Access: in a private window the pages say **View Mode** and have no edit buttons. The server
   itself refuses changes without the edit password (`tests/test_access.py` sends every POST
   route directly and compares the database before and after).

## If something goes wrong

- The buttons are gone, or "You are in View Mode": Edit Mode has ended. Choose **Edit** and
  enter the password again.
- The board does not change: wait 5 seconds or reload tab B (it also refreshes when the tab
  becomes visible again).
- "This run was already saved": the Save button was pressed twice; only one run was stored.
- "The steps were changed while you were running the test": reopen **Run test** and enter
  the results again.
