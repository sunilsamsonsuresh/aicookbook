"""Tests for aicookbook.azure.secrets: read a secret from Key Vault.

These tests make no Azure calls. A fake Key Vault keeps the secrets in a dict.
"""

import logging
from types import SimpleNamespace

import pytest
from azure.core.exceptions import ResourceNotFoundError

from aicookbook.azure import secrets


# ---- Part 1: test setup ----

VAULT_URL = "https://example.vault.azure.net/"

# A made-up value. The tests check that it never shows in logs or errors.
SECRET_VALUE = "made-up-value-1234"

# Every fake puts what it got in here. Each test starts with an empty dict.
calls = {}


@pytest.fixture(autouse=True)
def fake_azure(monkeypatch):
    calls.clear()
    calls["clients_made"] = 0
    monkeypatch.setenv("AZURE_KEYVAULT_URL", VAULT_URL)
    monkeypatch.setattr(secrets, "get_credential", fake_get_credential)
    monkeypatch.setattr(secrets, "SecretClient", FakeSecretClient)
    # Start each test with no saved client.
    monkeypatch.setattr(secrets, "_secret_client", None)


def fake_get_credential():
    return "fake-credential"


# ---- Part 2: fake Key Vault ----

class FakeSecretClient:
    def __init__(self, vault_url, credential):
        calls["clients_made"] = calls["clients_made"] + 1
        calls["client"] = {"vault_url": vault_url, "credential": credential}

    def get_secret(self, name):
        if name != "partner-service-token":
            raise ResourceNotFoundError("Secret not found")
        return SimpleNamespace(name=name, value=SECRET_VALUE)


# ---- Part 3: get_secret ----

def test_get_secret_returns_the_value():
    value = secrets.get_secret("partner-service-token")

    assert value == SECRET_VALUE
    assert calls["client"] == {"vault_url": VAULT_URL, "credential": "fake-credential"}


def test_the_value_is_never_logged(caplog):
    caplog.set_level(logging.DEBUG)

    secrets.get_secret("partner-service-token")

    assert SECRET_VALUE not in caplog.text


def test_missing_secret_gives_a_clear_error_with_the_name():
    with pytest.raises(RuntimeError) as error:
        secrets.get_secret("missing-token")

    assert "missing-token" in str(error.value)


def test_bad_secret_name_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        secrets.get_secret("partner_service_token")

    assert "partner_service_token" in str(error.value)


def test_missing_vault_url_gives_a_clear_error(monkeypatch):
    monkeypatch.delenv("AZURE_KEYVAULT_URL")

    with pytest.raises(RuntimeError) as error:
        secrets.get_secret("partner-service-token")

    assert "AZURE_KEYVAULT_URL" in str(error.value)


def test_the_client_is_made_once_and_reused():
    secrets.get_secret("partner-service-token")
    secrets.get_secret("partner-service-token")

    assert calls["clients_made"] == 1
