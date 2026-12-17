"""DentEase demo data: a fictional sample project inside QualityTrack.

`seed_demo()` adds the project "DentEase – Dental Appointment System" with its epics,
requirements, test cases, steps, sprints and test runs.

- Idempotent: if a project with that exact name exists (active or archived), nothing is
  written. Running it again never creates a second copy.
- Insert only: it never updates or deletes a row, so existing user data is safe.
- Reproducible: every value, including dates, is fixed below, so each seed is identical.
- One transaction: either the whole project is created or nothing is.
- On PostgreSQL a transaction-level advisory lock makes two seeds started at the same
  moment run one after the other, so only the first one creates the project.

Run it with `flask --app wsgi seed-demo`, or set SEED_DEMO=1 to run it at start-up.
All names, emails, phone numbers and defect ids are fictional.
"""

import logging
from datetime import UTC, date, datetime

import click
from flask import Flask
from sqlalchemy import select, text

from .db import db
from .models import Epic, Project, Requirement, Sprint, StepResult, TestCase, TestRun, TestStep
from .status import FAIL, PASS

log = logging.getLogger(__name__)

PROJECT_NAME = "DentEase – Dental Appointment System"
PROJECT_DESCRIPTION = (
    "Fictional demo project. DentEase is a web application for a dental clinic with "
    "two branches: patients register, book and pay for appointments, and get reminders; "
    "dentists see their daily schedule. All people, emails and defect ids are made up."
)
ADVISORY_LOCK_KEY = 4132026  # any fixed number; only this seed uses it

# QA analysts who "ran" the historical tests (fictional).
ELIF, DANIEL, MINA = "Elif Kaya (QA)", "Daniel Brooks (QA)", "Mina Sato (QA)"

# Each run: (time in UTC, run by, one letter per step, notes by step number).
# P = pass, F = fail, - = not run.
RESULT_CODES = {"P": PASS, "F": FAIL, "-": None}

EPICS = [
    {
        "title": "User Management",
        "priority": "High",
        "description": "Patient accounts: registration, sign-in and password recovery.",
        "requirements": [
            {
                "code": "FR-01",
                "title": "Patient registration",
                "description": "A new patient creates an account to book appointments online.",
                "acceptance_criteria": (
                    "- The form requires full name, email address, mobile number and password.\n"
                    "- The password has at least 10 characters, including a letter and a digit.\n"
                    "- An email address can be registered only once.\n"
                    "- After registration the patient is signed in and sees the dashboard."
                ),
                "tests": [
                    {
                        "title": "Register a new patient with valid details",
                        "preconditions": "No account exists for jane.doe@example.com.",
                        "steps": [
                            ("Open the registration page.",
                             "The registration form is shown with all required fields."),
                            ("Enter the full name Jane Doe, the email jane.doe@example.com, "
                             "the mobile number +90 555 010 0101 and a valid password.",
                             "No validation errors are shown."),
                            ("Select \"Create account\".",
                             "The account is created and the patient dashboard opens."),
                        ],
                        "runs": [("2026-12-02 09:40", ELIF, "PPP", {})],
                    },
                    {
                        "title": "Reject a duplicate email address",
                        "preconditions": "An account exists for jane.doe@example.com.",
                        "steps": [
                            ("Open the registration page and enter jane.doe@example.com "
                             "with otherwise valid details.",
                             "The form accepts the input."),
                            ("Select \"Create account\".",
                             "The message \"This email address is already registered\" is "
                             "shown and no new account is created."),
                        ],
                        "runs": [("2026-12-02 10:05", ELIF, "PP", {})],
                    },
                ],
            },
            {
                "code": "FR-02",
                "title": "Patient sign-in",
                "description": "A registered patient signs in with email and password.",
                "acceptance_criteria": (
                    "- A patient signs in with a registered email address and password.\n"
                    "- A wrong password shows a generic error that does not reveal whether "
                    "the email address is registered.\n"
                    "- After five failed attempts within 15 minutes the account is locked "
                    "for 15 minutes."
                ),
                "tests": [
                    {
                        "title": "Sign in with valid credentials",
                        "preconditions": "The patient account jane.doe@example.com exists.",
                        "steps": [
                            ("Open the sign-in page.", "The sign-in form is shown."),
                            ("Enter jane.doe@example.com and the correct password.",
                             "No validation errors are shown."),
                            ("Select \"Sign in\".",
                             "The dashboard opens and greets the patient by name."),
                        ],
                        "runs": [("2026-12-03 11:15", DANIEL, "PPP", {})],
                    },
                    {
                        "title": "Lock the account after five failed attempts",
                        "preconditions": "The patient account jane.doe@example.com exists "
                        "and is not locked.",
                        "steps": [
                            ("Open the sign-in page.", "The sign-in form is shown."),
                            ("Enter jane.doe@example.com with a wrong password five times.",
                             "A generic error message is shown after each attempt."),
                            ("Enter the correct password.",
                             "The message \"Account locked. Try again in 15 minutes.\" is "
                             "shown and the patient is not signed in."),
                        ],
                        "runs": [
                            ("2026-12-03 11:40", DANIEL, "PPF",
                             {3: "The patient was signed in after the fifth failed attempt; "
                                 "the account was not locked. Reported as defect DE-112."}),
                            ("2026-12-07 14:20", DANIEL, "PPP",
                             {3: "Retest after the fix for DE-112: the account is locked "
                                 "as expected."}),
                        ],
                    },
                ],
            },
            {
                "code": "FR-03",
                "title": "Password reset",
                "description": "A patient who forgot the password sets a new one by email.",
                "acceptance_criteria": (
                    "- A patient can request a reset link from the sign-in page.\n"
                    "- The link is valid for 30 minutes and can be used only once.\n"
                    "- The response does not reveal whether the email address is registered."
                ),
                "tests": [
                    {
                        "title": "Reset the password with an emailed link",
                        "preconditions": "The patient account jane.doe@example.com exists; "
                        "the test mailbox is empty.",
                        "steps": [
                            ("Select \"Forgot password\" and enter jane.doe@example.com.",
                             "The message \"If the address is registered, a reset link has "
                             "been sent\" is shown."),
                            ("Open the reset link from the test mailbox.",
                             "The new password form is shown."),
                            ("Enter and confirm a new valid password.",
                             "The password is changed and the sign-in page is shown."),
                            ("Open the same reset link again.",
                             "The message \"This link has already been used\" is shown."),
                        ],
                        "runs": [("2026-12-04 10:30", ELIF, "PPPP", {})],
                    },
                ],
            },
        ],
    },
    {
        "title": "Appointment Booking",
        "priority": "High",
        "description": "Finding a free slot and booking it online.",
        "requirements": [
            {
                "code": "FR-04",
                "title": "Search available appointment slots",
                "description": "Patients look for free slots before booking.",
                "acceptance_criteria": (
                    "- Patients can filter free slots by branch, dentist and date.\n"
                    "- Only future slots that are not booked are listed, in time order.\n"
                    "- No slots are listed on clinic holidays."
                ),
                "tests": [
                    {
                        "title": "Search free slots by dentist and date",
                        "preconditions": "Dr. Selin Arslan works at the Moda branch on "
                        "15 December 2026; the 10:00 slot is already booked.",
                        "steps": [
                            ("Open \"Book an appointment\".", "The search form is shown."),
                            ("Select the Moda branch, Dr. Selin Arslan and 15 December 2026, "
                             "then select \"Search\".",
                             "Free 30-minute slots are listed in time order."),
                            ("Look for the 10:00 slot in the list.",
                             "The booked 10:00 slot is not listed."),
                        ],
                        "runs": [("2026-12-04 13:10", MINA, "PPP", {})],
                    },
                    {
                        "title": "Show no slots on a clinic holiday",
                        "preconditions": "1 January 2027 is set as a clinic holiday.",
                        "steps": [
                            ("Open \"Book an appointment\" and search for any dentist on "
                             "1 January 2027.",
                             "The message \"The clinic is closed on this day\" is shown."),
                            ("Check the result list.", "No slots are listed."),
                        ],
                        "runs": [("2026-12-04 13:35", MINA, "PP", {})],
                    },
                ],
            },
            {
                "code": "FR-05",
                "title": "Book an appointment",
                "description": "A signed-in patient books a free slot for a treatment.",
                "acceptance_criteria": (
                    "- A signed-in patient can book one free slot and choose a treatment type.\n"
                    "- A slot can be booked by one patient only; a second attempt is refused.\n"
                    "- A patient can hold at most three upcoming appointments."
                ),
                "tests": [
                    {
                        "title": "Book a free slot",
                        "preconditions": "The patient is signed in and has no upcoming "
                        "appointments; the 10:30 slot on 15 December 2026 is free.",
                        "steps": [
                            ("Open \"Book an appointment\" and search for Dr. Selin Arslan "
                             "on 15 December 2026.", "The 10:30 slot is listed."),
                            ("Select the 10:30 slot.",
                             "A booking summary shows the dentist, branch, date and time."),
                            ("Choose the treatment \"Scaling and polishing\" and select "
                             "\"Confirm booking\".",
                             "The confirmation page is shown."),
                            ("Open \"My appointments\".",
                             "The appointment is listed as Upcoming."),
                        ],
                        "runs": [
                            ("2026-12-05 09:50", MINA, "PPF-",
                             {3: "\"Confirm booking\" returned HTTP 500 for the selected "
                                 "treatment type. Reported as defect DE-118.",
                              4: "Not run: blocked by DE-118."}),
                            ("2026-12-09 10:05", MINA, "PPPP",
                             {3: "Retest after the fix for DE-118: booking confirmed."}),
                        ],
                    },
                    {
                        "title": "Prevent double booking of the same slot",
                        "preconditions": "Two patients are signed in on two browsers; the "
                        "11:00 slot on 15 December 2026 is free.",
                        "steps": [
                            ("Both patients select the 11:00 slot.",
                             "Both see the booking summary."),
                            ("Patient A selects \"Confirm booking\".",
                             "Patient A's booking is confirmed."),
                            ("Patient B selects \"Confirm booking\".",
                             "The message \"This slot is no longer available\" is shown and "
                             "no booking is created for patient B."),
                        ],
                        "runs": [("2026-12-09 10:40", MINA, "PPP", {})],
                    },
                ],
            },
            {
                "code": "FR-06",
                "title": "Booking confirmation",
                "description": "The patient gets clear proof of the booking.",
                "acceptance_criteria": (
                    "- After booking, a confirmation page shows a unique booking reference, "
                    "the dentist, branch, date and time.\n"
                    "- The patient can add the appointment to a calendar (.ics file) in the "
                    "clinic's time zone (Europe/Istanbul)."
                ),
                "tests": [
                    {
                        "title": "Show the booking reference on the confirmation page",
                        "preconditions": "The patient has just booked an appointment.",
                        "steps": [
                            ("Look at the confirmation page.",
                             "A booking reference in the form DE-YYYYMMDD-NNNN is shown."),
                            ("Compare the dentist, branch, date and time with the booking.",
                             "All details match the booked slot."),
                        ],
                        "runs": [("2026-12-09 11:20", ELIF, "PP", {})],
                    },
                    {
                        "title": "Download the appointment as a calendar file",
                        "preconditions": "The patient has an upcoming appointment on "
                        "15 December 2026 at 10:30.",
                        "steps": [
                            ("Select \"Add to calendar\" on the confirmation page.",
                             "An .ics file is downloaded."),
                            ("Open the file in a calendar application.",
                             "The event starts on 15 December 2026 at 10:30 Istanbul time "
                             "and shows the branch address."),
                        ],
                        "runs": [
                            ("2026-12-09 11:45", ELIF, "PF",
                             {2: "The event was saved in UTC and appeared three hours "
                                 "early. Reported as defect DE-121."}),
                            ("2026-12-11 09:30", ELIF, "PP",
                             {2: "Retest after the fix for DE-121: correct local time."}),
                        ],
                    },
                ],
            },
        ],
    },
    {
        "title": "Payment System",
        "priority": "High",
        "description": "Deposits, refunds and receipts. Card data is handled only by the "
        "payment provider.",
        "requirements": [
            {
                "code": "FR-07",
                "title": "Pay a booking deposit by card",
                "description": "Expensive treatments need a deposit when they are booked.",
                "acceptance_criteria": (
                    "- Treatments over 1,000 TRY require a 20% deposit paid by card.\n"
                    "- Card details are entered only on the payment provider's page; "
                    "DentEase never stores card numbers.\n"
                    "- A declined card shows a clear message and the slot stays reserved "
                    "for 10 minutes."
                ),
                "tests": [
                    {
                        "title": "Pay the deposit with a valid test card",
                        "preconditions": "The payment provider is in test mode; the patient "
                        "is booking a root canal treatment (4,000 TRY).",
                        "steps": [
                            ("Confirm the booking.",
                             "The payment page asks for a deposit of 800 TRY."),
                            ("Pay with the provider's \"success\" test card.",
                             "The payment is accepted."),
                            ("Return to \"My appointments\".",
                             "The appointment shows \"Deposit paid\"."),
                        ],
                        "runs": [("2026-12-15 10:10", DANIEL, "PPP", {})],
                    },
                    {
                        "title": "Show a clear message for a declined card",
                        "preconditions": "The payment provider is in test mode; the patient "
                        "is booking a root canal treatment (4,000 TRY).",
                        "steps": [
                            ("Confirm the booking.", "The payment page is shown."),
                            ("Pay with the provider's \"declined\" test card.",
                             "The message \"Your card was declined. Please try another "
                             "card.\" is shown."),
                            ("Search for the same slot as another patient.",
                             "The slot is not listed for 10 minutes."),
                        ],
                        "runs": [
                            ("2026-12-15 10:35", DANIEL, "PFF",
                             {2: "A blank page was shown; the provider answered "
                                 "\"card_declined\". Reported as defect DE-131.",
                              3: "The slot was released immediately."}),
                            ("2026-12-16 15:05", DANIEL, "PPF",
                             {2: "Message fixed (DE-131).",
                              3: "The slot is still released immediately. Reported as "
                                 "defect DE-134."}),
                        ],
                    },
                ],
            },
            {
                "code": "FR-08",
                "title": "Refund the deposit on cancellation",
                "description": "Deposits are refunded depending on how early the patient "
                "cancels.",
                "acceptance_criteria": (
                    "- A cancellation 24 hours or more before the appointment refunds the "
                    "full deposit within 5 working days.\n"
                    "- A cancellation less than 24 hours before keeps the deposit, and the "
                    "patient is warned before confirming."
                ),
                "tests": [
                    {
                        "title": "Refund the full deposit for an early cancellation",
                        "preconditions": "The patient has paid a deposit for an appointment "
                        "that starts in 3 days.",
                        "steps": [
                            ("Open the appointment in \"My appointments\" and select "
                             "\"Cancel\".",
                             "A message says the full deposit will be refunded."),
                            ("Confirm the cancellation.", "The appointment is cancelled."),
                            ("Check the payment provider's test dashboard.",
                             "A full refund of the deposit is recorded."),
                        ],
                        "runs": [("2026-12-16 09:45", ELIF, "PPP", {})],
                    },
                    {
                        "title": "Keep the deposit for a late cancellation",
                        "preconditions": "The patient has paid a deposit for an appointment "
                        "that starts in 12 hours.",
                        "steps": [
                            ("Open the appointment in \"My appointments\".",
                             "The appointment details are shown."),
                            ("Select \"Cancel\".",
                             "A warning says the deposit will not be refunded."),
                            ("Confirm the cancellation.",
                             "The appointment is cancelled and no refund is recorded."),
                        ],
                        "runs": [
                            ("2026-12-16 10:20", ELIF, "P--",
                             {2: "Not run: the test environment cannot yet create an "
                                 "appointment 12 hours ahead. Waiting for the test data tool."}),
                        ],
                    },
                ],
            },
            {
                "code": "FR-09",
                "title": "Payment receipt",
                "description": "Every payment produces a receipt for the patient.",
                "acceptance_criteria": (
                    "- After a successful payment the patient receives a receipt by email "
                    "within 5 minutes and can download it as a PDF.\n"
                    "- The receipt shows the clinic's tax number, the amount, the VAT and "
                    "the payment date."
                ),
                "tests": [
                    {
                        "title": "Receive and download a payment receipt",
                        "preconditions": "The patient has just paid a deposit of 800 TRY.",
                        "steps": [
                            ("Open the test mailbox.",
                             "A receipt email arrived within 5 minutes."),
                            ("Download the PDF receipt from \"My appointments\".",
                             "The PDF shows the tax number, the amount, the VAT and the date."),
                            ("Compare the amount with the payment provider's dashboard.",
                             "The amounts match."),
                        ],
                        "runs": [
                            ("2026-12-15 14:00", MINA, "PFP",
                             {2: "The VAT line is missing from the PDF. Reported as defect "
                                 "DE-129."}),
                            ("2026-12-16 11:30", MINA, "PPP",
                             {2: "Retest after the fix for DE-129: VAT shown."}),
                        ],
                    },
                ],
            },
        ],
    },
    {
        "title": "Appointment Management",
        "priority": "Medium",
        "description": "Changing and cancelling appointments; the dentist's daily view.",
        "requirements": [
            {
                "code": "FR-10",
                "title": "Reschedule an appointment",
                "description": "A patient moves an appointment without cancelling it.",
                "acceptance_criteria": (
                    "- A patient can move an upcoming appointment to another free slot of "
                    "the same dentist.\n"
                    "- Rescheduling is not possible less than 2 hours before the start time.\n"
                    "- A paid deposit moves with the appointment."
                ),
                "tests": [
                    {
                        "title": "Move an appointment to another free slot",
                        "preconditions": "The patient has an upcoming appointment with a "
                        "paid deposit; the dentist has a free slot the next day.",
                        "steps": [
                            ("Open the appointment and select \"Reschedule\".",
                             "Free slots of the same dentist are listed."),
                            ("Select a slot on the next day and confirm.",
                             "The appointment shows the new date and time."),
                            ("Check the payment status.",
                             "The appointment still shows \"Deposit paid\"."),
                        ],
                        "runs": [("2026-12-15 15:20", DANIEL, "PPP", {})],
                    },
                    {
                        "title": "Block rescheduling less than two hours before the start",
                        "preconditions": "The patient has an appointment that starts in "
                        "90 minutes.",
                        "steps": [
                            ("Open the appointment.", "The appointment details are shown."),
                            ("Look for the \"Reschedule\" button.",
                             "The button is disabled and explains that changes are possible "
                             "until 2 hours before the start."),
                        ],
                        "runs": [("2026-12-15 15:45", DANIEL, "PP", {})],
                    },
                ],
            },
            {
                "code": "FR-11",
                "title": "Cancel an appointment",
                "description": "A patient cancels an appointment online.",
                "acceptance_criteria": (
                    "- A patient can cancel an upcoming appointment from \"My appointments\".\n"
                    "- The slot becomes free for other patients immediately.\n"
                    "- The cancellation is shown in the patient's appointment history."
                ),
                "tests": [
                    {
                        "title": "Cancel an upcoming appointment",
                        "preconditions": "The patient has an upcoming appointment without "
                        "a deposit.",
                        "steps": [
                            ("Open the appointment and select \"Cancel\".",
                             "A confirmation question is shown."),
                            ("Confirm the cancellation.",
                             "The appointment is shown as Cancelled."),
                            ("Open the appointment history.",
                             "The cancellation is listed with its date and time."),
                        ],
                        "runs": [("2026-12-16 13:10", DANIEL, "PPP", {})],
                    },
                    {
                        "title": "Release the slot after a cancellation",
                        "preconditions": "Patient A has booked the 14:00 slot; patient B is "
                        "signed in on another browser.",
                        "steps": [
                            ("Patient A cancels the 14:00 appointment.",
                             "The appointment is shown as Cancelled."),
                            ("Patient B searches the same dentist and date.",
                             "The 14:00 slot is listed as free."),
                        ],
                        "runs": [
                            ("2026-12-16 13:35", DANIEL, "PF",
                             {2: "The slot stayed hidden for 15 minutes because of the "
                                 "search cache. Reported as defect DE-137."}),
                        ],
                    },
                ],
            },
            {
                "code": "FR-12",
                "title": "Dentist daily schedule",
                "description": "Dentists see their appointments for the day.",
                "acceptance_criteria": (
                    "- A dentist sees the day's appointments in time order with the patient "
                    "name and treatment.\n"
                    "- Cancelled appointments are not shown.\n"
                    "- The schedule can be printed on one A4 page."
                ),
                "tests": [
                    {
                        "title": "View today's schedule as a dentist",
                        "preconditions": "Dr. Selin Arslan has four appointments today.",
                        "steps": [
                            ("Sign in as Dr. Selin Arslan and open \"Today\".",
                             "Four appointments are listed in time order."),
                            ("Check one appointment.",
                             "The patient name and treatment are shown."),
                            ("Select \"Print\".", "The print preview fits on one A4 page."),
                        ],
                        "runs": [],
                    },
                    {
                        "title": "Hide cancelled appointments from the schedule",
                        "preconditions": "One of today's appointments of Dr. Selin Arslan "
                        "is cancelled.",
                        "steps": [
                            ("Sign in as Dr. Selin Arslan and open \"Today\".",
                             "The schedule is shown."),
                            ("Look for the cancelled appointment.", "It is not listed."),
                        ],
                        "runs": [],
                    },
                ],
            },
        ],
    },
    {
        "title": "Notifications",
        "priority": "Medium",
        "description": "Emails and text messages that keep patients informed.",
        "requirements": [
            {
                "code": "FR-13",
                "title": "Booking confirmation email",
                "description": "Patients receive the booking details by email.",
                "acceptance_criteria": (
                    "- An email is sent within 2 minutes of a booking.\n"
                    "- It contains the booking reference, date, time, branch address and a "
                    "link to cancel."
                ),
                "tests": [
                    {
                        "title": "Send a confirmation email after booking",
                        "preconditions": "The test mailbox is empty.",
                        "steps": [
                            ("Book an appointment as jane.doe@example.com.",
                             "The confirmation page is shown."),
                            ("Open the test mailbox within 2 minutes.",
                             "One confirmation email has arrived."),
                            ("Check the email content.",
                             "It shows the booking reference, date, time, branch address and "
                             "a cancel link."),
                        ],
                        "runs": [],
                    },
                ],
            },
            {
                "code": "FR-14",
                "title": "Appointment reminder by SMS",
                "description": "Patients are reminded the day before their appointment.",
                "acceptance_criteria": (
                    "- An SMS reminder is sent 24 hours before the appointment.\n"
                    "- No reminder is sent for a cancelled appointment.\n"
                    "- Patients who turned SMS off receive no reminder."
                ),
                "tests": [
                    {
                        "title": "Send a reminder 24 hours before the appointment",
                        "preconditions": "The SMS gateway is in test mode; the patient has an "
                        "appointment in 24 hours.",
                        "steps": [
                            ("Run the hourly reminder job.", "The job finishes without errors."),
                            ("Check the SMS gateway's test log.",
                             "One reminder to +90 555 010 0101 is listed with the date, time "
                             "and branch."),
                        ],
                        "runs": [],
                    },
                    {
                        "title": "Send no reminder after a cancellation",
                        "preconditions": "The SMS gateway is in test mode; the patient "
                        "cancelled an appointment that would start in 24 hours.",
                        "steps": [
                            ("Run the hourly reminder job.", "The job finishes without errors."),
                            ("Check the SMS gateway's test log.",
                             "No reminder for the cancelled appointment is listed."),
                        ],
                        "runs": [],
                    },
                ],
            },
            {
                "code": "FR-15",
                "title": "Notification preferences",
                "description": "Patients choose how they want to be contacted. No test "
                "cases are written yet, so it cannot be verified.",
                "acceptance_criteria": (
                    "- A patient can turn email and SMS notifications on or off separately.\n"
                    "- Booking confirmations are always sent by email, whatever the setting."
                ),
                "tests": [],
            },
        ],
    },
]

SPRINTS = [
    {
        "name": "Sprint 1 – Accounts and Booking",
        "state": "Closed",
        "start": date(2026, 11, 30),
        "end": date(2026, 12, 11),
        "requirements": ["FR-01", "FR-02", "FR-03", "FR-04", "FR-05", "FR-06"],
    },
    {
        "name": "Sprint 2 – Payments and Appointment Management",
        "state": "Active",
        "start": date(2026, 12, 14),
        "end": date(2026, 12, 25),
        "requirements": ["FR-07", "FR-08", "FR-09", "FR-10", "FR-11", "FR-12"],
    },
    {
        "name": "Sprint 3 – Notifications",
        "state": "Planned",
        "start": date(2026, 12, 28),
        "end": date(2027, 1, 8),
        "requirements": ["FR-13", "FR-14", "FR-15"],
    },
]


def _moment(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)


def _build_project() -> Project:
    """Build the whole demo project in memory (nothing is written yet)."""
    project = Project(name=PROJECT_NAME, description=PROJECT_DESCRIPTION)
    by_code: dict[str, Requirement] = {}
    for epic_data in EPICS:
        epic = Epic(
            title=epic_data["title"],
            priority=epic_data["priority"],
            description=epic_data["description"],
        )
        project.epics.append(epic)
        for req_data in epic_data["requirements"]:
            req = Requirement(
                code=req_data["code"],
                title=req_data["title"],
                description=req_data["description"],
                acceptance_criteria=req_data["acceptance_criteria"],
            )
            epic.requirements.append(req)
            by_code[req.code] = req
            for test_data in req_data["tests"]:
                req.test_cases.append(_build_test_case(test_data))
    for sprint_data in SPRINTS:
        project.sprints.append(
            Sprint(
                name=sprint_data["name"],
                state=sprint_data["state"],
                start_date=sprint_data["start"],
                end_date=sprint_data["end"],
                requirements=[by_code[code] for code in sprint_data["requirements"]],
            )
        )
    return project


def _build_test_case(data: dict) -> TestCase:
    case = TestCase(title=data["title"], preconditions=data["preconditions"])
    case.steps = [
        TestStep(position=number, action=action, expected=expected)
        for number, (action, expected) in enumerate(data["steps"], start=1)
    ]
    return case


def _add_runs(case: TestCase, runs: list) -> None:
    """Add the runs oldest first, one flush each, so the newest run has the highest id."""
    for moment, run_by, codes, notes in runs:
        run = TestRun(test_case=case, run_by=run_by, created_at=_moment(moment))
        run.results = [
            StepResult(
                position=step.position,
                action=step.action,
                expected=step.expected,
                result=RESULT_CODES[code],
                note=notes.get(step.position, ""),
            )
            for step, code in zip(case.steps, codes, strict=True)
        ]
        db.session.add(run)
        db.session.flush()


def seed_demo() -> Project | None:
    """Create the DentEase project. Returns it, or None when it already exists."""
    try:
        if db.engine.dialect.name == "postgresql":
            # Held until commit or rollback: parallel seeds wait here.
            db.session.execute(
                text("SELECT pg_advisory_xact_lock(:key)"), {"key": ADVISORY_LOCK_KEY}
            )
        exists = db.session.scalar(
            select(Project.id).where(Project.name == PROJECT_NAME).limit(1)
        )
        if exists is not None:
            db.session.rollback()
            return None
        project = _build_project()
        db.session.add(project)
        db.session.flush()
        runs_by_title = {
            (req["code"], test["title"]): test["runs"]
            for epic in EPICS
            for req in epic["requirements"]
            for test in req["tests"]
        }
        for req in project.requirements:
            for case in req.test_cases:
                _add_runs(case, runs_by_title[(req.code, case.title)])
        db.session.commit()
        return project
    except Exception:
        db.session.rollback()
        raise


def summary(project: Project) -> str:
    cases = [case for req in project.requirements for case in req.test_cases]
    return (
        f"{len(project.epics)} epics, {len(project.requirements)} requirements, "
        f"{len(cases)} test cases, {sum(len(c.steps) for c in cases)} steps, "
        f"{sum(len(c.runs) for c in cases)} test runs, {len(project.sprints)} sprints"
    )


def seed_on_startup() -> None:
    """SEED_DEMO=1: seed once at start-up. A failure is logged; the app still starts."""
    try:
        project = seed_demo()
    except Exception:
        log.exception("Demo seed failed; nothing was written.")
        return
    # WARNING level so the line shows in the container log (INFO is not printed there).
    if project is None:
        log.warning("Demo seed: %r already exists; nothing changed.", PROJECT_NAME)
    else:
        log.warning("Demo seed: created %r (%s).", PROJECT_NAME, summary(project))


def register_cli(app: Flask) -> None:
    @app.cli.command("seed-demo")
    def seed_demo_command():
        """Add the fictional DentEase demo project (safe to run more than once)."""
        project = seed_demo()
        if project is None:
            click.echo(f"{PROJECT_NAME} already exists; nothing changed.")
        else:
            click.echo(f"Created {PROJECT_NAME} (project {project.id}): {summary(project)}.")
