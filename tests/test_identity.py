"""Tests for aicookbook.azure.identity: one shared credential for the whole app.

These tests make no Azure calls. Making a DefaultAzureCredential does not sign in.
"""

import threading

import pytest
from azure.identity import DefaultAzureCredential

from aicookbook.azure import identity


# ---- Part 1: test setup ----

# Each test starts with no shared credential, as if the app just started.
@pytest.fixture(autouse=True)
def start_with_no_credential(monkeypatch):
    monkeypatch.setattr(identity, "_shared_credential", None)


# A fake credential maker. It counts how many credentials were made.
credentials_made = []


def make_fake_credential():
    fake_credential = object()
    credentials_made.append(fake_credential)
    return fake_credential


def call_get_credential(results):
    results.append(identity.get_credential())


# ---- Part 2: tests ----

def test_get_credential_returns_a_default_azure_credential():
    credential = identity.get_credential()

    assert isinstance(credential, DefaultAzureCredential)


def test_get_credential_returns_the_same_credential_each_time():
    first = identity.get_credential()
    second = identity.get_credential()

    assert first is second


def test_get_credential_makes_only_one_credential(monkeypatch):
    credentials_made.clear()
    monkeypatch.setattr(identity, "DefaultAzureCredential", make_fake_credential)

    for _ in range(11):
        identity.get_credential()

    # aikit made 11 for one request. aicookbook makes 1.
    assert len(credentials_made) == 1


def test_many_threads_at_once_still_make_only_one_credential(monkeypatch):
    credentials_made.clear()
    monkeypatch.setattr(identity, "DefaultAzureCredential", make_fake_credential)

    # Start 20 threads that all ask for the credential at the same time.
    results = []
    threads = []
    for _ in range(20):
        thread = threading.Thread(target=call_get_credential, args=(results,))
        threads.append(thread)
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(credentials_made) == 1
    assert len(results) == 20
    for credential in results:
        assert credential is credentials_made[0]


def test_get_credential_needs_no_settings():
    # conftest.py removed every aicookbook setting. This must still work.
    credential = identity.get_credential()

    assert credential is not None
