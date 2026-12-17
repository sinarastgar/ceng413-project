"""The core logic: how step results become test, requirement and sprint statuses.

These are pure functions (no database, no Flask), so they are easy to unit test.
"""

from collections import Counter

# Step results a QA analyst can set
PASS = "pass"
FAIL = "fail"

# Test case statuses
TEST_PASSED = "passed"
TEST_FAILED = "failed"
TEST_NOT_RUN = "not_run"

# Requirement statuses
REQ_VERIFIED = "verified"
REQ_FAILED = "failed"
REQ_WAITING = "waiting"

STEP_RESULTS = (PASS, FAIL)  # a step left empty (None) was not run

# How each value is shown on the pages.
LABELS = {
    PASS: "Pass",
    FAIL: "Fail",
    None: "Not run",
    TEST_PASSED: "Passed",
    TEST_FAILED: "Failed",
    TEST_NOT_RUN: "Not run",
    REQ_VERIFIED: "Verified",
    REQ_WAITING: "Waiting for tests",
}


def case_status(step_results: list[str | None]) -> str:
    """Status of one test run, from the results of its steps.

    Any step failed -> failed. All steps passed -> passed. Otherwise -> not run.
    """
    if any(result == FAIL for result in step_results):
        return TEST_FAILED
    if step_results and all(result == PASS for result in step_results):
        return TEST_PASSED
    return TEST_NOT_RUN


def requirement_status(test_statuses: list[str]) -> str:
    """Status of a requirement, from the latest status of each linked test.

    Any test failed -> failed. All tests passed -> verified.
    Some tests not run yet, or no tests at all -> waiting for tests.
    """
    if any(status == TEST_FAILED for status in test_statuses):
        return REQ_FAILED
    if test_statuses and all(status == TEST_PASSED for status in test_statuses):
        return REQ_VERIFIED
    return REQ_WAITING


def sprint_progress(requirement_statuses: list[str]) -> dict:
    """Counts per requirement status in a sprint, plus the percent verified."""
    counts = Counter(requirement_statuses)
    total = len(requirement_statuses)
    verified = counts[REQ_VERIFIED]
    return {
        "total": total,
        REQ_VERIFIED: verified,
        REQ_FAILED: counts[REQ_FAILED],
        REQ_WAITING: counts[REQ_WAITING],
        "percent_verified": round(100 * verified / total) if total else 0,
    }


def result_counts(step_results: list[str | None]) -> dict:
    """How many steps of one run passed, failed or were not run."""
    counts = Counter(step_results)
    return {
        PASS: counts[PASS],
        FAIL: counts[FAIL],
        "not_run": len(step_results) - counts[PASS] - counts[FAIL],
    }
