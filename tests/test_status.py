"""Unit tests for the status rules from the term project briefing."""

from app.status import (
    FAIL,
    PASS,
    REQ_FAILED,
    REQ_VERIFIED,
    REQ_WAITING,
    TEST_FAILED,
    TEST_NOT_RUN,
    TEST_PASSED,
    case_status,
    requirement_status,
    sprint_progress,
)

# --- Test case status from step results ---


def test_any_failed_step_fails_the_test():
    assert case_status([PASS, FAIL, PASS]) == TEST_FAILED


def test_all_steps_passed_passes_the_test():
    assert case_status([PASS, PASS, PASS]) == TEST_PASSED


def test_a_step_without_result_means_not_run():
    assert case_status([PASS, None, PASS]) == TEST_NOT_RUN


def test_fail_wins_over_missing_results():
    assert case_status([None, FAIL]) == TEST_FAILED


def test_no_steps_means_not_run():
    assert case_status([]) == TEST_NOT_RUN


# --- Requirement status from test statuses ---


def test_all_tests_passed_verifies_the_requirement():
    assert requirement_status([TEST_PASSED, TEST_PASSED]) == REQ_VERIFIED


def test_any_failed_test_fails_the_requirement():
    assert requirement_status([TEST_PASSED, TEST_FAILED, TEST_NOT_RUN]) == REQ_FAILED


def test_some_tests_not_run_means_waiting():
    assert requirement_status([TEST_PASSED, TEST_NOT_RUN]) == REQ_WAITING


def test_requirement_without_tests_is_waiting():
    assert requirement_status([]) == REQ_WAITING


# --- Sprint progress ---


def test_sprint_progress_counts_and_percent():
    progress = sprint_progress([REQ_VERIFIED, REQ_VERIFIED, REQ_FAILED, REQ_WAITING])
    assert progress == {
        "total": 4,
        REQ_VERIFIED: 2,
        REQ_FAILED: 1,
        REQ_WAITING: 1,
        "percent_verified": 50,
    }


def test_empty_sprint_has_zero_percent():
    assert sprint_progress([])["percent_verified"] == 0
