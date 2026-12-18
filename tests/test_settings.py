"""Tests for aicookbook.settings: clear errors for missing or wrong settings."""

import pytest

from aicookbook.settings import _read_number_setting, _read_setting, check_settings


# ---- Part 1: check_settings ----

def test_check_settings_passes_when_all_are_set(monkeypatch):
    monkeypatch.setenv("AICOOKBOOK_FOUNDRY_ENDPOINT", "https://example.services.ai.azure.com")
    monkeypatch.setenv("AICOOKBOOK_CHAT_DEPLOYMENT", "chat")

    # No error means the check passed.
    check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT", "AICOOKBOOK_CHAT_DEPLOYMENT"])


def test_check_settings_names_the_missing_setting_and_its_example():
    with pytest.raises(RuntimeError) as error:
        check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT"])

    message = str(error.value)
    assert "AICOOKBOOK_FOUNDRY_ENDPOINT" in message
    assert "https://<resource>.services.ai.azure.com" in message


def test_check_settings_lists_all_missing_settings_in_one_error(monkeypatch):
    monkeypatch.setenv("AICOOKBOOK_CHAT_DEPLOYMENT", "chat")

    with pytest.raises(RuntimeError) as error:
        check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT", "AICOOKBOOK_CHAT_DEPLOYMENT", "AZURE_SEARCH_ENDPOINT"])

    message = str(error.value)
    # The two missing settings are in the message.
    assert "AICOOKBOOK_FOUNDRY_ENDPOINT" in message
    assert "AZURE_SEARCH_ENDPOINT" in message
    # The setting that is set is not in the message.
    assert "AICOOKBOOK_CHAT_DEPLOYMENT" not in message


def test_check_settings_counts_empty_text_as_missing(monkeypatch):
    monkeypatch.setenv("AICOOKBOOK_FOUNDRY_ENDPOINT", "   ")

    with pytest.raises(RuntimeError) as error:
        check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT"])

    assert "AICOOKBOOK_FOUNDRY_ENDPOINT" in str(error.value)


def test_check_settings_works_for_a_setting_with_no_example(monkeypatch):
    monkeypatch.delenv("MY_APP_SETTING", raising=False)

    with pytest.raises(RuntimeError) as error:
        check_settings(["MY_APP_SETTING"])

    assert "MY_APP_SETTING" in str(error.value)


def test_check_settings_with_an_empty_list_does_nothing():
    check_settings([])


# ---- Part 2: _read_setting ----

def test_read_setting_returns_the_value_without_spaces(monkeypatch):
    monkeypatch.setenv("AICOOKBOOK_CHAT_DEPLOYMENT", "  chat  ")

    assert _read_setting("AICOOKBOOK_CHAT_DEPLOYMENT") == "chat"


def test_read_setting_gives_a_clear_error_when_missing():
    with pytest.raises(RuntimeError) as error:
        _read_setting("AZURE_SEARCH_ENDPOINT")

    message = str(error.value)
    assert "AZURE_SEARCH_ENDPOINT" in message
    assert "https://<name>.search.windows.net" in message


# ---- Part 3: _read_number_setting ----

def test_read_number_setting_uses_the_default_when_not_set():
    assert _read_number_setting("AICOOKBOOK_TIMEOUT_SECONDS", 60) == 60


def test_read_number_setting_reads_a_whole_number(monkeypatch):
    monkeypatch.setenv("AICOOKBOOK_TIMEOUT_SECONDS", "30")

    assert _read_number_setting("AICOOKBOOK_TIMEOUT_SECONDS", 60) == 30


def test_read_number_setting_refuses_text(monkeypatch):
    monkeypatch.setenv("AICOOKBOOK_MAX_RETRIES", "three")

    with pytest.raises(RuntimeError) as error:
        _read_number_setting("AICOOKBOOK_MAX_RETRIES", 3)

    assert "whole number" in str(error.value)


def test_read_number_setting_refuses_a_decimal(monkeypatch):
    monkeypatch.setenv("AICOOKBOOK_TIMEOUT_SECONDS", "1.5")

    with pytest.raises(RuntimeError):
        _read_number_setting("AICOOKBOOK_TIMEOUT_SECONDS", 60)


def test_read_number_setting_refuses_zero(monkeypatch):
    monkeypatch.setenv("AICOOKBOOK_MAX_RETRIES", "0")

    with pytest.raises(RuntimeError) as error:
        _read_number_setting("AICOOKBOOK_MAX_RETRIES", 3)

    assert "1 or more" in str(error.value)
