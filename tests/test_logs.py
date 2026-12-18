"""Tests for aicookbook.logs: every log line shows the app name and the request ID."""

import logging
import threading

import pytest

from aicookbook.logs import _get_request_id, setup_logging, start_request


# ---- Part 1: test setup ----

# Each test changes the logging setup of the whole Python process.
# This fixture puts the old setup back after each test.
@pytest.fixture(autouse=True)
def restore_logging():
    root_logger = logging.getLogger()
    old_handlers = root_logger.handlers[:]
    old_level = root_logger.level
    yield
    root_logger.handlers = old_handlers
    root_logger.setLevel(old_level)


# ---- Part 2: small helpers that run in a new thread ----
# A new thread starts with no request ID, like a new request.

def read_id_in_thread(ids_seen):
    ids_seen.append(_get_request_id())


def log_in_thread():
    logging.getLogger("my_module").info("Starting")


# ---- Part 3: start_request ----

def test_start_request_keeps_the_given_id():
    request_id = start_request("request-42")

    assert request_id == "request-42"
    assert _get_request_id() == "request-42"


def test_start_request_makes_a_new_id_each_time():
    first_id = start_request()
    second_id = start_request()

    assert first_id != second_id
    assert _get_request_id() == second_id


def test_each_thread_has_its_own_request_id():
    start_request("main-request")

    # A new thread starts with no request ID ("-"), not the main thread's ID.
    ids_seen_in_thread = []
    thread = threading.Thread(target=read_id_in_thread, args=(ids_seen_in_thread,))
    thread.start()
    thread.join()

    assert ids_seen_in_thread == ["-"]
    assert _get_request_id() == "main-request"


# ---- Part 4: setup_logging ----

def test_log_line_shows_app_name_request_id_and_message(capsys):
    setup_logging("test-app")
    start_request("request-7")

    logging.getLogger("my_module").info("Searching documents")

    output = capsys.readouterr().err
    assert "INFO [test-app] [request-7] my_module: Searching documents" in output


def test_log_line_before_any_request_shows_a_dash(capsys):
    # Run in a new thread, which has no request ID yet.
    setup_logging("test-app")

    thread = threading.Thread(target=log_in_thread)
    thread.start()
    thread.join()

    output = capsys.readouterr().err
    assert "[test-app] [-] my_module: Starting" in output


def test_setup_twice_prints_each_line_once(capsys):
    setup_logging("test-app")
    setup_logging("test-app")

    logging.getLogger("my_module").info("Only once")

    output = capsys.readouterr().err
    assert output.count("Only once") == 1


def test_level_hides_lower_lines(capsys):
    setup_logging("test-app", level="WARNING")

    logging.getLogger("my_module").info("Hidden line")
    logging.getLogger("my_module").warning("Shown line")

    output = capsys.readouterr().err
    assert "Hidden line" not in output
    assert "Shown line" in output
