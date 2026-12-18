"""Tests for aicookbook.azure.models: models from any provider in Microsoft Foundry.

These tests make no Azure calls. Fake clients stand in for the real ones.
Each fake records the arguments it got, so a test can check them.
"""

from types import SimpleNamespace

import anthropic
import openai
import pytest
from azure.identity import DefaultAzureCredential
from pydantic import BaseModel

from aicookbook.azure import identity, models


# ---- Part 1: test setup ----

ENDPOINT = "https://example.services.ai.azure.com"

# Every fake puts what it got in here. Each test starts with an empty dict.
calls = {}


class CityAnswer(BaseModel):
    city: str
    country: str


@pytest.fixture(autouse=True)
def fake_sign_in_and_settings(monkeypatch):
    calls.clear()
    # The basic settings every model function needs.
    monkeypatch.setenv("AICOOKBOOK_FOUNDRY_ENDPOINT", ENDPOINT)
    monkeypatch.setenv("AICOOKBOOK_CHAT_DEPLOYMENT", "chat")
    monkeypatch.setenv("AICOOKBOOK_EMBEDDING_DEPLOYMENT", "embedding")
    # A fake shared credential and a fake token provider, so nothing signs in.
    monkeypatch.setattr(models, "get_credential", fake_get_credential)
    monkeypatch.setattr(models, "get_bearer_token_provider", fake_get_bearer_token_provider)
    # Start each test with no saved clients.
    monkeypatch.setattr(models, "_openai_client", None)
    monkeypatch.setattr(models, "_anthropic_client", None)


def fake_get_credential():
    return "fake-credential"


def fake_get_bearer_token_provider(credential, scope):
    calls["token_provider"] = {"credential": credential, "scope": scope}
    return "fake-token-provider"


# ---- Part 2: fake clients ----

def fake_openai_client(base_url, api_key, timeout, max_retries):
    calls["openai_clients_made"] = calls.get("openai_clients_made", 0) + 1
    calls["openai_client"] = {"base_url": base_url, "api_key": api_key, "timeout": timeout, "max_retries": max_retries}
    completions = SimpleNamespace(parse=fake_openai_parse)
    embeddings = SimpleNamespace(create=fake_openai_embeddings)
    return SimpleNamespace(chat=SimpleNamespace(completions=completions), embeddings=embeddings)


def fake_openai_parse(model, messages, response_format, reasoning_effort):
    calls["openai_parse"] = {"model": model, "messages": messages, "response_format": response_format, "reasoning_effort": reasoning_effort}
    message = SimpleNamespace(parsed=CityAnswer(city="Paris", country="France"), refusal=None)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def fake_openai_parse_that_refuses(model, messages, response_format, reasoning_effort):
    message = SimpleNamespace(parsed=None, refusal="I cannot help with that.")
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def fake_openai_client_that_refuses(base_url, api_key, timeout, max_retries):
    completions = SimpleNamespace(parse=fake_openai_parse_that_refuses)
    return SimpleNamespace(chat=SimpleNamespace(completions=completions))


def fake_openai_embeddings(model, input):
    calls["openai_embeddings"] = {"model": model, "input": input}
    data = []
    for position in range(len(input)):
        data.append(SimpleNamespace(embedding=[float(position), 0.5]))
    return SimpleNamespace(data=data)


def fake_anthropic_client(base_url, azure_ad_token_provider, timeout, max_retries):
    calls["anthropic_clients_made"] = calls.get("anthropic_clients_made", 0) + 1
    calls["anthropic_client"] = {"base_url": base_url, "azure_ad_token_provider": azure_ad_token_provider, "timeout": timeout, "max_retries": max_retries}
    return SimpleNamespace(messages=SimpleNamespace(parse=fake_anthropic_parse))


def fake_anthropic_parse(model, max_tokens, system, messages, output_format, output_config):
    calls["anthropic_parse"] = {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages, "output_format": output_format, "output_config": output_config}
    return SimpleNamespace(parsed_output=CityAnswer(city="Paris", country="France"), stop_reason="end_turn")


def fake_anthropic_parse_that_refuses(model, max_tokens, system, messages, output_format, output_config):
    return SimpleNamespace(parsed_output=None, stop_reason="refusal")


def fake_anthropic_client_that_refuses(base_url, azure_ad_token_provider, timeout, max_retries):
    return SimpleNamespace(messages=SimpleNamespace(parse=fake_anthropic_parse_that_refuses))


def fake_openai_chat_model(endpoint, credential, model, use_responses_api, reasoning_effort, timeout, max_retries):
    calls["openai_chat_model"] = {"endpoint": endpoint, "credential": credential, "model": model, "use_responses_api": use_responses_api, "reasoning_effort": reasoning_effort, "timeout": timeout, "max_retries": max_retries}
    return "openai-chat-model"


def fake_anthropic_chat_model(endpoint, credential, model, max_tokens, reasoning_effort, timeout, max_retries):
    calls["anthropic_chat_model"] = {"endpoint": endpoint, "credential": credential, "model": model, "max_tokens": max_tokens, "reasoning_effort": reasoning_effort, "timeout": timeout, "max_retries": max_retries}
    return "anthropic-chat-model"


def use_fake_langchain_models(monkeypatch):
    import langchain_azure_ai.chat_models

    monkeypatch.setattr(langchain_azure_ai.chat_models, "AzureAIOpenAIApiChatModel", fake_openai_chat_model)
    monkeypatch.setattr(langchain_azure_ai.chat_models, "AzureAIAnthropicChatModel", fake_anthropic_chat_model)


# ---- Part 3: get_openai_client and get_anthropic_client ----

def test_openai_client_uses_the_v1_endpoint_and_entra_id(monkeypatch):
    monkeypatch.setattr(models, "OpenAI", fake_openai_client)

    models.get_openai_client()

    assert calls["openai_client"]["base_url"] == "https://example.services.ai.azure.com/openai/v1/"
    assert calls["openai_client"]["api_key"] == "fake-token-provider"
    assert calls["token_provider"] == {"credential": "fake-credential", "scope": "https://ai.azure.com/.default"}


def test_openai_client_has_default_time_limit_and_retries(monkeypatch):
    monkeypatch.setattr(models, "OpenAI", fake_openai_client)

    models.get_openai_client()

    assert calls["openai_client"]["timeout"] == 60
    assert calls["openai_client"]["max_retries"] == 3


def test_time_limit_and_retries_come_from_the_settings(monkeypatch):
    monkeypatch.setattr(models, "OpenAI", fake_openai_client)
    monkeypatch.setenv("AICOOKBOOK_TIMEOUT_SECONDS", "30")
    monkeypatch.setenv("AICOOKBOOK_MAX_RETRIES", "5")

    models.get_openai_client()

    assert calls["openai_client"]["timeout"] == 30
    assert calls["openai_client"]["max_retries"] == 5


def test_endpoint_with_a_slash_at_the_end_still_works(monkeypatch):
    monkeypatch.setattr(models, "OpenAI", fake_openai_client)
    monkeypatch.setenv("AICOOKBOOK_FOUNDRY_ENDPOINT", ENDPOINT + "/")

    models.get_openai_client()

    assert calls["openai_client"]["base_url"] == "https://example.services.ai.azure.com/openai/v1/"


def test_missing_endpoint_gives_a_clear_error(monkeypatch):
    monkeypatch.delenv("AICOOKBOOK_FOUNDRY_ENDPOINT")

    with pytest.raises(RuntimeError) as error:
        models.get_openai_client()

    assert "AICOOKBOOK_FOUNDRY_ENDPOINT" in str(error.value)


def test_anthropic_client_uses_the_anthropic_endpoint_and_entra_id(monkeypatch):
    monkeypatch.setattr(models, "AnthropicFoundry", fake_anthropic_client)

    models.get_anthropic_client()

    assert calls["anthropic_client"]["base_url"] == "https://example.services.ai.azure.com/anthropic/"
    assert calls["anthropic_client"]["azure_ad_token_provider"] == "fake-token-provider"
    assert calls["anthropic_client"]["timeout"] == 60
    assert calls["anthropic_client"]["max_retries"] == 3


def test_openai_client_is_made_once_and_reused(monkeypatch):
    monkeypatch.setattr(models, "OpenAI", fake_openai_client)

    first = models.get_openai_client()
    second = models.get_openai_client()
    models.make_embeddings(["text"])

    assert first is second
    assert calls["openai_clients_made"] == 1


def test_anthropic_client_is_made_once_and_reused(monkeypatch):
    monkeypatch.setattr(models, "AnthropicFoundry", fake_anthropic_client)

    first = models.get_anthropic_client()
    second = models.get_anthropic_client()

    assert first is second
    assert calls["anthropic_clients_made"] == 1


# ---- Part 4: choosing the API style ----

def test_api_style_is_openai_by_default():
    assert models._choose_api(None) == "openai"


def test_api_style_comes_from_the_setting(monkeypatch):
    monkeypatch.setenv("AICOOKBOOK_CHAT_API", "Anthropic")

    assert models._choose_api(None) == "anthropic"


def test_api_style_argument_wins_over_the_setting(monkeypatch):
    monkeypatch.setenv("AICOOKBOOK_CHAT_API", "anthropic")

    assert models._choose_api("openai") == "openai"


def test_unknown_api_style_gives_a_clear_error():
    with pytest.raises(RuntimeError) as error:
        models._choose_api("gemini")

    message = str(error.value)
    assert "gemini" in message
    assert "openai" in message
    assert "anthropic" in message


# ---- Part 5: get_chat_model ----

def test_chat_model_for_an_openai_style_deployment(monkeypatch):
    use_fake_langchain_models(monkeypatch)

    chat_model = models.get_chat_model(deployment="deepseek-v3", reasoning_effort="low")

    assert chat_model == "openai-chat-model"
    settings = calls["openai_chat_model"]
    assert settings["endpoint"] == "https://example.services.ai.azure.com/openai/v1"
    assert settings["credential"] == "fake-credential"
    assert settings["model"] == "deepseek-v3"
    assert settings["use_responses_api"] is False
    assert settings["reasoning_effort"] == "low"


def test_chat_model_for_a_claude_deployment(monkeypatch):
    use_fake_langchain_models(monkeypatch)

    chat_model = models.get_chat_model(deployment="claude-sonnet-5-5", api="anthropic")

    assert chat_model == "anthropic-chat-model"
    settings = calls["anthropic_chat_model"]
    assert settings["endpoint"] == "https://example.services.ai.azure.com"
    assert settings["credential"] == "fake-credential"
    assert settings["model"] == "claude-sonnet-5-5"
    assert settings["max_tokens"] == 16000
    assert settings["reasoning_effort"] is None


def test_chat_model_reads_the_deployment_from_the_setting(monkeypatch):
    use_fake_langchain_models(monkeypatch)

    models.get_chat_model()

    assert calls["openai_chat_model"]["model"] == "chat"


def test_chat_model_with_no_deployment_gives_a_clear_error(monkeypatch):
    use_fake_langchain_models(monkeypatch)
    monkeypatch.delenv("AICOOKBOOK_CHAT_DEPLOYMENT")

    with pytest.raises(RuntimeError) as error:
        models.get_chat_model()

    assert "AICOOKBOOK_CHAT_DEPLOYMENT" in str(error.value)


def test_real_langchain_classes_accept_our_arguments(monkeypatch):
    # Use the real LangChain classes and a real (not signed-in) credential.
    # Making the models does not call Azure. This checks our argument names.
    monkeypatch.setattr(models, "get_credential", identity.get_credential)
    monkeypatch.setattr(identity, "_shared_credential", None)

    openai_style = models.get_chat_model(deployment="deepseek-v3", reasoning_effort="low")
    claude = models.get_chat_model(deployment="claude-sonnet-5-5", api="anthropic", reasoning_effort="low")

    assert type(openai_style).__name__ == "AzureAIOpenAIApiChatModel"
    assert openai_style.model_name == "deepseek-v3"
    assert openai_style.reasoning_effort == "low"
    assert type(claude).__name__ == "AzureAIAnthropicChatModel"
    assert claude.model == "claude-sonnet-5-5"
    assert claude.reasoning_effort == "low"
    assert isinstance(identity.get_credential(), DefaultAzureCredential)


# ---- Part 6: get_structured_answer ----

def test_structured_answer_from_an_openai_style_model(monkeypatch):
    monkeypatch.setattr(models, "OpenAI", fake_openai_client)

    answer = models.get_structured_answer("Which city is the Eiffel Tower in?", CityAnswer, instructions="Answer briefly.")

    assert answer == CityAnswer(city="Paris", country="France")
    request = calls["openai_parse"]
    assert request["model"] == "chat"
    assert request["response_format"] is CityAnswer
    assert request["messages"] == [
        {"role": "system", "content": "Answer briefly."},
        {"role": "user", "content": "Which city is the Eiffel Tower in?"},
    ]


def test_structured_answer_without_instructions_sends_only_the_question(monkeypatch):
    monkeypatch.setattr(models, "OpenAI", fake_openai_client)

    models.get_structured_answer("Which city is the Eiffel Tower in?", CityAnswer)

    assert calls["openai_parse"]["messages"] == [{"role": "user", "content": "Which city is the Eiffel Tower in?"}]


def test_structured_answer_sends_reasoning_effort_only_when_set(monkeypatch):
    monkeypatch.setattr(models, "OpenAI", fake_openai_client)

    models.get_structured_answer("Question", CityAnswer)
    assert calls["openai_parse"]["reasoning_effort"] is openai.omit

    models.get_structured_answer("Question", CityAnswer, reasoning_effort="low")
    assert calls["openai_parse"]["reasoning_effort"] == "low"


def test_structured_answer_refusal_gives_a_clear_error(monkeypatch):
    monkeypatch.setattr(models, "OpenAI", fake_openai_client_that_refuses)

    with pytest.raises(RuntimeError) as error:
        models.get_structured_answer("Question", CityAnswer)

    assert "I cannot help with that." in str(error.value)


def test_claude_refusal_gives_a_clear_error(monkeypatch):
    monkeypatch.setattr(models, "AnthropicFoundry", fake_anthropic_client_that_refuses)

    with pytest.raises(RuntimeError) as error:
        models.get_structured_answer("Question", CityAnswer, api="anthropic")

    assert "refusal" in str(error.value)


def test_structured_answer_from_a_claude_model(monkeypatch):
    monkeypatch.setattr(models, "AnthropicFoundry", fake_anthropic_client)

    answer = models.get_structured_answer(
        "Which city is the Eiffel Tower in?",
        CityAnswer,
        instructions="Answer briefly.",
        deployment="claude-sonnet-5-5",
        api="anthropic",
        reasoning_effort="low",
    )

    assert answer == CityAnswer(city="Paris", country="France")
    request = calls["anthropic_parse"]
    assert request["model"] == "claude-sonnet-5-5"
    assert request["max_tokens"] == 16000
    assert request["system"] == "Answer briefly."
    assert request["messages"] == [{"role": "user", "content": "Which city is the Eiffel Tower in?"}]
    assert request["output_format"] is CityAnswer
    assert request["output_config"] == {"effort": "low"}


def test_claude_structured_answer_leaves_out_unset_options(monkeypatch):
    monkeypatch.setattr(models, "AnthropicFoundry", fake_anthropic_client)

    models.get_structured_answer("Question", CityAnswer, api="anthropic")

    assert calls["anthropic_parse"]["system"] is anthropic.omit
    assert calls["anthropic_parse"]["output_config"] is anthropic.omit


# ---- Part 7: make_embeddings ----

def test_make_embeddings_returns_one_vector_per_text_in_order(monkeypatch):
    monkeypatch.setattr(models, "OpenAI", fake_openai_client)

    vectors = models.make_embeddings(["first text", "second text"])

    assert vectors == [[0.0, 0.5], [1.0, 0.5]]
    assert calls["openai_embeddings"] == {"model": "embedding", "input": ["first text", "second text"]}


def test_make_embeddings_with_no_texts_calls_nothing(monkeypatch):
    monkeypatch.setattr(models, "OpenAI", fake_openai_client)

    assert models.make_embeddings([]) == []
    assert "openai_embeddings" not in calls
