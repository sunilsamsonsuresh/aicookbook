"""Tests for aicookbook.prompts: load a prompt from Phoenix by name and version.

These tests make no network calls. A fake Phoenix client returns the library's real
PromptVersion objects, so the variable filling is the real Phoenix code.
"""

import httpx
import pytest
from phoenix.client.types import PromptVersion

from aicookbook import phoenix_client, prompts


# ---- Part 1: test setup ----

# Every fake puts what it got in here. Each test starts with an empty dict.
calls = {}

# The fake Phoenix: prompt name -> the newest saved version.
saved_prompts = {}


def make_prompt_version(version_id, messages):
    """Make one real PromptVersion with an ID, the same shape Phoenix returns."""
    return PromptVersion._loads({
        "id": version_id,
        "model_name": "chat",
        "model_provider": "OPENAI",
        "template_format": "MUSTACHE",
        "template_type": "CHAT",
        "template": {"type": "chat", "messages": messages},
        "invocation_parameters": {"type": "openai", "openai": {}},
    })


class FakePrompts:
    def get(self, prompt_identifier=None, prompt_version_id=None, tag=None):
        calls["prompt_gets"].append({"prompt_identifier": prompt_identifier, "prompt_version_id": prompt_version_id, "tag": tag})
        # Like the real client: other HTTP errors (here 401, no sign-in) come out as they are.
        if prompt_identifier == "needs-sign-in":
            request = httpx.Request("GET", "http://localhost:6006/v1/prompts/x")
            response = httpx.Response(401, request=request)
            raise httpx.HTTPStatusError("Unauthorized", request=request, response=response)
        # Like the real client: it turns a 404 into this ValueError itself (found in the real check, C1).
        if prompt_identifier not in saved_prompts:
            raise ValueError(f"Prompt not found: {prompt_version_id or prompt_identifier}")
        return saved_prompts[prompt_identifier]


class FakePhoenixClient:
    def __init__(self):
        calls["clients_made"] = calls["clients_made"] + 1
        self.prompts = FakePrompts()


@pytest.fixture(autouse=True)
def fake_phoenix(monkeypatch):
    calls.clear()
    calls["clients_made"] = 0
    calls["prompt_gets"] = []
    saved_prompts.clear()
    saved_prompts["repair-helper"] = make_prompt_version("version-3", [
        {"role": "system", "content": "You help people fix {{ item }}. Keep answers short."},
        {"role": "user", "content": "{{ question }}"},
    ])
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "http://localhost:6006")
    monkeypatch.setattr(phoenix_client, "Client", FakePhoenixClient)
    # Start each test with no saved client.
    monkeypatch.setattr(phoenix_client, "_phoenix_client", None)


# ---- Part 2: get_prompt ----

def test_get_prompt_fills_in_the_variables_and_gives_the_version():
    result = prompts.get_prompt("repair-helper", variables={"item": "taps", "question": "How do I stop a drip?"})

    assert result == {
        "messages": [
            {"role": "system", "content": "You help people fix taps. Keep answers short."},
            {"role": "user", "content": "How do I stop a drip?"},
        ],
        "version": "version-3",
    }


def test_get_prompt_without_a_version_asks_for_the_newest():
    prompts.get_prompt("repair-helper", variables={"item": "taps", "question": "Hi"})

    assert calls["prompt_gets"] == [{"prompt_identifier": "repair-helper", "prompt_version_id": None, "tag": None}]


def test_get_prompt_with_a_version_asks_for_that_version():
    prompts.get_prompt("repair-helper", version="version-2", variables={"item": "taps", "question": "Hi"})

    assert calls["prompt_gets"][0]["prompt_version_id"] == "version-2"


def test_a_missing_variable_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        prompts.get_prompt("repair-helper", variables={"item": "taps"})

    assert "question" in str(error.value)
    assert "repair-helper" in str(error.value)


def test_a_prompt_that_does_not_exist_gives_a_clear_error():
    with pytest.raises(RuntimeError) as error:
        prompts.get_prompt("no-such-prompt")

    assert "no-such-prompt" in str(error.value)
    assert "Prompts" in str(error.value)


def test_other_phoenix_errors_keep_their_own_message():
    with pytest.raises(httpx.HTTPStatusError) as error:
        prompts.get_prompt("needs-sign-in")

    assert error.value.response.status_code == 401


def test_an_empty_name_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        prompts.get_prompt("")

    assert "name" in str(error.value)


def test_the_phoenix_client_is_made_once_and_reused():
    prompts.get_prompt("repair-helper", variables={"item": "taps", "question": "Hi"})
    prompts.get_prompt("repair-helper", variables={"item": "pipes", "question": "Hi"})

    assert calls["clients_made"] == 1


def test_without_the_phoenix_endpoint_gives_a_clear_error(monkeypatch):
    monkeypatch.delenv("PHOENIX_COLLECTOR_ENDPOINT")

    with pytest.raises(RuntimeError) as error:
        prompts.get_prompt("repair-helper")

    assert "PHOENIX_COLLECTOR_ENDPOINT" in str(error.value)


def test_without_the_library_gives_the_install_command(monkeypatch):
    monkeypatch.setattr(phoenix_client, "Client", None)

    with pytest.raises(ImportError) as error:
        prompts.get_prompt("repair-helper")

    assert 'pip install "aicookbook[llmops]"' in str(error.value)
