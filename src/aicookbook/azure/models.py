"""aicookbook.azure.models: use models from any provider in Microsoft Foundry.

Foundry models use one of two API styles (see ADR-011):
    "openai"     OpenAI, DeepSeek, Llama, Grok, Mistral and other OpenAI-compatible models
    "anthropic"  Claude models

Public functions:
    get_openai_client()        an openai.OpenAI client for OpenAI-style models
    get_anthropic_client()     an anthropic.AnthropicFoundry client for Claude models
    get_chat_model(...)        a LangChain chat model for any deployment (needs the [agents] extra)
    get_structured_answer(...) ask one question, get the answer as a Pydantic object
    make_embeddings(texts)     turn texts into vectors

All of them sign in with Entra ID (no API keys) and use one shared credential.

Example:
    from aicookbook.azure.models import get_chat_model

    deepseek = get_chat_model(deployment="deepseek-v3-0324")
    claude = get_chat_model(deployment="claude-sonnet-5-5", api="anthropic")
"""

import os
import threading

import anthropic
import openai
from anthropic import AnthropicFoundry
from azure.identity import get_bearer_token_provider
from openai import OpenAI

from aicookbook.azure.identity import get_credential
from aicookbook.settings import _read_number_setting, _read_setting


# ---- Part 1: fixed values ----

# Entra ID tokens for Foundry models must have this scope.
TOKEN_SCOPE = "https://ai.azure.com/.default"

# The two API styles that Foundry models use.
ALLOWED_APIS = ["openai", "anthropic"]

# Claude needs a limit on answer length in every request. 16,000 tokens fits most answers.
ANTHROPIC_MAX_TOKENS = 16000

# Defaults for the time limit (seconds) and the number of retries.
DEFAULT_TIMEOUT_SECONDS = 60
DEFAULT_MAX_RETRIES = 3

# The two raw clients, made once and reused.
# Each client keeps its own sign-in token. The Azure CLI sign-in does not keep tokens,
# so a new client for each call would mean a new sign-in (about 1 second) for each call.
_openai_client = None
_anthropic_client = None

# Only one thread at a time may make a client (the same idea as in identity.py).
_client_lock = threading.Lock()


# ---- Part 2: small helpers ----

def _foundry_endpoint():
    """Return the Foundry endpoint without a "/" at the end, for example https://<resource>.services.ai.azure.com"""
    endpoint = _read_setting("AICOOKBOOK_FOUNDRY_ENDPOINT")
    return endpoint.rstrip("/")


def _get_token_provider():
    """Return a function that gives a fresh Entra ID token. It uses the one shared credential."""
    return get_bearer_token_provider(get_credential(), TOKEN_SCOPE)


def _timeout_seconds():
    return _read_number_setting("AICOOKBOOK_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS)


def _max_retries():
    return _read_number_setting("AICOOKBOOK_MAX_RETRIES", DEFAULT_MAX_RETRIES)


def _choose_api(api):
    """Return "openai" or "anthropic".

    Order: the `api` argument, then the AICOOKBOOK_CHAT_API setting, then "openai".
    """
    # No argument: use the setting, or "openai" if the setting is empty.
    if api is None:
        api = os.environ.get("AICOOKBOOK_CHAT_API", "").strip()
        if api == "":
            api = "openai"

    # Accept "Anthropic" and "ANTHROPIC" too.
    api = api.lower()

    if api not in ALLOWED_APIS:
        raise RuntimeError(
            f"Unknown API style: {api!r}. Use \"openai\" (OpenAI, DeepSeek, Llama, Grok, Mistral "
            f"and other OpenAI-compatible models) or \"anthropic\" (Claude models)."
        )
    return api


def _choose_deployment(deployment):
    """Return the deployment name: the argument, or the AICOOKBOOK_CHAT_DEPLOYMENT setting."""
    if deployment is None:
        deployment = _read_setting("AICOOKBOOK_CHAT_DEPLOYMENT")
    return deployment


# ---- Part 3: raw clients ----

def get_openai_client():
    """Return an openai.OpenAI client for every OpenAI-style model in Foundry.

    OpenAI-style models: OpenAI, DeepSeek, Llama, Grok, Mistral and others.
    Pass the deployment name as `model` in each request.
    The client is made on the first call and reused after that, so settings
    changed after the first call have no effect.

    Example:
        client = get_openai_client()
        reply = client.chat.completions.create(
            model="deepseek-v3-0324",
            messages=[{"role": "user", "content": "Hello"}],
        )
    """
    global _openai_client

    with _client_lock:
        if _openai_client is None:
            base_url = _foundry_endpoint() + "/openai/v1/"

            # api_key gets a token provider, not a key. The client asks it for a fresh token when needed.
            _openai_client = OpenAI(
                base_url=base_url,
                api_key=_get_token_provider(),
                timeout=_timeout_seconds(),
                max_retries=_max_retries(),
            )
    return _openai_client


def get_anthropic_client():
    """Return an anthropic.AnthropicFoundry client for Claude models in Foundry.

    Pass the deployment name as `model` in each request.
    The client is made on the first call and reused after that.

    Example:
        client = get_anthropic_client()
        reply = client.messages.create(
            model="claude-sonnet-5-5",
            max_tokens=1000,
            messages=[{"role": "user", "content": "Hello"}],
        )
    """
    global _anthropic_client

    with _client_lock:
        if _anthropic_client is None:
            base_url = _foundry_endpoint() + "/anthropic/"

            _anthropic_client = AnthropicFoundry(
                base_url=base_url,
                azure_ad_token_provider=_get_token_provider(),
                timeout=_timeout_seconds(),
                max_retries=_max_retries(),
            )
    return _anthropic_client


# ---- Part 4: LangChain chat model ----

def get_chat_model(deployment=None, api=None, reasoning_effort=None):
    """Return a LangChain chat model for any Foundry deployment. Needs the [agents] extra.

    deployment:        the deployment name in Foundry (default: AICOOKBOOK_CHAT_DEPLOYMENT)
    api:               "openai" or "anthropic" (default: AICOOKBOOK_CHAT_API, then "openai")
    reasoning_effort:  None (the model's own default), "low", "medium" or "high"

    Example:
        claude = get_chat_model(deployment="claude-sonnet-5-5", api="anthropic", reasoning_effort="low")
        reply = claude.invoke("Hello")
    """
    # The LangChain classes come from an extra. Give the install command if it is missing.
    try:
        from langchain_azure_ai import chat_models
    except ImportError as error:
        raise ImportError(
            'get_chat_model() needs extra libraries. Install them with: pip install "aicookbook[agents]"'
        ) from error

    api = _choose_api(api)
    deployment = _choose_deployment(deployment)
    endpoint = _foundry_endpoint()

    # OpenAI-style models. We use Chat Completions (use_responses_api=False),
    # because some non-OpenAI models do not support the Responses API.
    if api == "openai":
        chat_model = chat_models.AzureAIOpenAIApiChatModel(
            endpoint=endpoint + "/openai/v1",
            credential=get_credential(),
            model=deployment,
            use_responses_api=False,
            reasoning_effort=reasoning_effort,
            timeout=_timeout_seconds(),
            max_retries=_max_retries(),
        )
        return chat_model

    # Claude models. The class adds "/anthropic" to the endpoint itself.
    chat_model = chat_models.AzureAIAnthropicChatModel(
        endpoint=endpoint,
        credential=get_credential(),
        model=deployment,
        max_tokens=ANTHROPIC_MAX_TOKENS,
        reasoning_effort=reasoning_effort,
        timeout=_timeout_seconds(),
        max_retries=_max_retries(),
    )
    return chat_model


# ---- Part 5: structured answers ----

def get_structured_answer(question, answer_shape, instructions=None, deployment=None, api=None, reasoning_effort=None):
    """Ask a model one question and return its answer as an `answer_shape` object (a Pydantic model).

    instructions:  optional text that tells the model how to answer
    deployment, api, reasoning_effort: the same as in get_chat_model()

    Example:
        class CityAnswer(BaseModel):
            city: str
            country: str

        answer = get_structured_answer("Which city is the Eiffel Tower in?", CityAnswer)
        print(answer.city)   # Paris
    """
    api = _choose_api(api)
    deployment = _choose_deployment(deployment)

    if api == "openai":
        return _structured_answer_from_openai_style(question, answer_shape, instructions, deployment, reasoning_effort)
    return _structured_answer_from_claude(question, answer_shape, instructions, deployment, reasoning_effort)


def _structured_answer_from_openai_style(question, answer_shape, instructions, deployment, reasoning_effort):
    """Ask an OpenAI-style model. Instructions go in a "system" message before the question."""
    messages = []
    if instructions is not None:
        messages.append({"role": "system", "content": instructions})
    messages.append({"role": "user", "content": question})

    # openai.omit means "do not send this option", so the model uses its own default.
    effort = openai.omit
    if reasoning_effort is not None:
        effort = reasoning_effort

    client = get_openai_client()
    completion = client.chat.completions.parse(
        model=deployment,
        messages=messages,
        response_format=answer_shape,
        reasoning_effort=effort,
    )

    # The library fills in .parsed when the answer matches the shape.
    message = completion.choices[0].message
    if message.parsed is None:
        raise RuntimeError(f"The model gave no structured answer. Its refusal: {message.refusal}")
    return message.parsed


def _structured_answer_from_claude(question, answer_shape, instructions, deployment, reasoning_effort):
    """Ask a Claude model. Instructions go in the separate "system" field."""
    messages = [{"role": "user", "content": question}]

    # anthropic.omit means "do not send this option".
    system = anthropic.omit
    if instructions is not None:
        system = instructions

    output_config = anthropic.omit
    if reasoning_effort is not None:
        output_config = {"effort": reasoning_effort}

    client = get_anthropic_client()
    response = client.messages.parse(
        model=deployment,
        max_tokens=ANTHROPIC_MAX_TOKENS,
        system=system,
        messages=messages,
        output_format=answer_shape,
        output_config=output_config,
    )

    # The library fills in .parsed_output when the answer matches the shape.
    if response.parsed_output is None:
        raise RuntimeError(f"The model gave no structured answer (stop reason: {response.stop_reason}).")
    return response.parsed_output


# ---- Part 6: embeddings ----

def make_embeddings(texts):
    """Turn a list of texts into a list of vectors, in the same order.

    Uses the AICOOKBOOK_EMBEDDING_DEPLOYMENT deployment (an OpenAI-style embedding model,
    for example text-embedding-3-small: 1,536 numbers per text).

    Example:
        vectors = make_embeddings(["house near forest fires", "flood risk"])
    """
    # Nothing to do: do not call Azure.
    if len(texts) == 0:
        return []

    deployment = _read_setting("AICOOKBOOK_EMBEDDING_DEPLOYMENT")
    client = get_openai_client()
    response = client.embeddings.create(model=deployment, input=texts)

    # The response has one item per text, in the same order.
    vectors = []
    for item in response.data:
        vectors.append(item.embedding)
    return vectors
