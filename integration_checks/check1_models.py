"""integration_checks/check1_models.py: the real check of aicookbook.azure.models on Azure.

It checks, on one OpenAI model (gpt-5-mini) and one Claude model (claude-haiku-5-5):
    1. the raw clients answer
    2. the LangChain chat models answer
    3. structured answers come back in the right shape
    4. embeddings have 1,536 numbers
    5. reasoning effort "low" is faster than "medium"
    6. the app signs in a few times, not 11 times (aikit made 11 sign-ins)
    7. both model calls show in Phoenix with their tokens

Before you run it:
    - Deploy the test resources (see azure_resources/README.md) and wait 10 minutes for the roles.
    - Start Phoenix in Docker. If it has sign-in turned on, set PHOENIX_API_KEY
      from the Keychain. Never put the key in a file.
    - Install the extras:  pip install "aicookbook[agents,llmops]"
    - Set the settings from the deploy outputs:
        export AICOOKBOOK_FOUNDRY_ENDPOINT="https://<name>.services.ai.azure.com"
        export AICOOKBOOK_CHAT_DEPLOYMENT="chat"
        export AICOOKBOOK_CLAUDE_DEPLOYMENT="claude"
        export AICOOKBOOK_EMBEDDING_DEPLOYMENT="embedding"
        export PHOENIX_COLLECTOR_ENDPOINT="http://localhost:6006"

Cost: about 15 small model calls, less than 1 cent.

Run it (from the aicookbook-sdk folder):
    python integration_checks/check1_models.py
"""

import os
import sys
import time

from pydantic import BaseModel

from aicookbook.azure.identity import get_credential
from aicookbook.azure.models import (
    get_anthropic_client,
    get_chat_model,
    get_openai_client,
    get_structured_answer,
    make_embeddings,
)
from aicookbook.logs import setup_logging, start_request
from aicookbook.settings import check_settings
from aicookbook.tracing import get_trace_cost, setup_tracing

from check_report import print_report, run_check


# ---- Part 1: settings and fixed values ----

check_settings([
    "AICOOKBOOK_FOUNDRY_ENDPOINT",
    "AICOOKBOOK_CHAT_DEPLOYMENT",
    "AICOOKBOOK_CLAUDE_DEPLOYMENT",
    "AICOOKBOOK_EMBEDDING_DEPLOYMENT",
    "PHOENIX_COLLECTOR_ENDPOINT",
])
CHAT_DEPLOYMENT = os.environ["AICOOKBOOK_CHAT_DEPLOYMENT"]
CLAUDE_DEPLOYMENT = os.environ["AICOOKBOOK_CLAUDE_DEPLOYMENT"]

# text-embedding-3-small gives vectors with this many numbers.
EXPECTED_VECTOR_SIZE = 1536

# Each client gets one token and keeps it: 2 raw clients + 2 LangChain models.
MOST_TOKEN_REQUESTS_EXPECTED = 4

# Phoenix gets spans in the background, a few seconds late.
SECONDS_TO_WAIT_FOR_PHOENIX = 10

# A small sum, so the model has something to think about.
EFFORT_QUESTION = "A shop sells 3 apples for 1.20 dollars. How much do 10 apples cost? Reply with the price only."
EFFORT_RUNS = 2


class CityAnswer(BaseModel):
    city: str
    country: str


# ---- Part 2: count the sign-ins ----

# Every token request goes through the one shared credential, so we count them there.
# The Azure libraries call get_token_info() or get_token(), so we count both.
token_requests = {"count": 0}
shared_credential = get_credential()
original_get_token = shared_credential.get_token
original_get_token_info = shared_credential.get_token_info


# *scopes and **options pass the arguments on unchanged. A wrapper needs them.
def counting_get_token(*scopes, **options):
    token_requests["count"] = token_requests["count"] + 1
    return original_get_token(*scopes, **options)


def counting_get_token_info(*scopes, **options):
    token_requests["count"] = token_requests["count"] + 1
    return original_get_token_info(*scopes, **options)


shared_credential.get_token = counting_get_token
shared_credential.get_token_info = counting_get_token_info


# ---- Part 3: the checks ----

def claude_text(reply):
    """Return the text blocks of a Claude reply as one text. (A reply can also hold thinking blocks.)"""
    texts = []
    for block in reply.content:
        if block.type == "text":
            texts.append(block.text)
    return " ".join(texts)


def check_raw_openai_client():
    reply = get_openai_client().chat.completions.create(
        model=CHAT_DEPLOYMENT,
        messages=[{"role": "user", "content": "Say hello in five words."}],
    )
    text = reply.choices[0].message.content
    if not text:
        raise RuntimeError("The answer is empty.")
    return f"answer: {text!r}"


def check_raw_claude_client():
    reply = get_anthropic_client().messages.create(
        model=CLAUDE_DEPLOYMENT,
        max_tokens=2000,
        messages=[{"role": "user", "content": "Say hello in five words."}],
    )
    text = claude_text(reply)
    if not text:
        raise RuntimeError(f"The answer has no text (stop reason: {reply.stop_reason}).")
    return f"answer: {text!r}"


def check_langchain_openai_model():
    text = get_chat_model(deployment=CHAT_DEPLOYMENT).invoke("Name one planet.").text
    if not text:
        raise RuntimeError("The answer is empty.")
    return f"answer: {text!r}"


def check_langchain_claude_model():
    model = get_chat_model(deployment=CLAUDE_DEPLOYMENT, api="anthropic", reasoning_effort="low")
    text = model.invoke("Name one planet.").text
    if not text:
        raise RuntimeError("The answer is empty.")
    return f"answer: {text!r}"


def check_structured_answer(deployment, api):
    answer = get_structured_answer("Which city is the Eiffel Tower in?", CityAnswer, deployment=deployment, api=api)
    if answer.city.strip().lower() != "paris":
        raise RuntimeError(f"Expected Paris. Got: {answer!r}")
    return f"{answer.city} / {answer.country}"


def check_structured_answer_openai():
    return check_structured_answer(CHAT_DEPLOYMENT, "openai")


def check_structured_answer_claude():
    return check_structured_answer(CLAUDE_DEPLOYMENT, "anthropic")


def check_embeddings():
    vectors = make_embeddings(["house near forest fires", "flood risk"])
    if len(vectors) != 2:
        raise RuntimeError(f"Expected 2 vectors. Got {len(vectors)}.")
    if len(vectors[0]) != EXPECTED_VECTOR_SIZE:
        raise RuntimeError(f"Expected {EXPECTED_VECTOR_SIZE} numbers. Got {len(vectors[0])}.")
    return f"2 vectors with {len(vectors[0])} numbers each"


def average_seconds(reasoning_effort):
    """Ask the effort question EFFORT_RUNS times and return the average time in seconds."""
    total_seconds = 0.0
    for run_number in range(EFFORT_RUNS):
        start_time = time.perf_counter()
        get_openai_client().chat.completions.create(
            model=CHAT_DEPLOYMENT,
            messages=[{"role": "user", "content": EFFORT_QUESTION}],
            reasoning_effort=reasoning_effort,
        )
        total_seconds = total_seconds + (time.perf_counter() - start_time)
    return total_seconds / EFFORT_RUNS


def check_reasoning_effort():
    low_seconds = average_seconds("low")
    medium_seconds = average_seconds("medium")
    detail = f"low {low_seconds:.1f} s, medium {medium_seconds:.1f} s"
    # Times change from call to call, so a small model may not always show the difference.
    if low_seconds >= medium_seconds:
        raise RuntimeError(f"low was not faster: {detail}. Run the check again before you call it a failure.")
    return detail


def check_sign_ins():
    count = token_requests["count"]
    detail = f"{count} token requests (aikit: 11 per request)"
    if count == 0:
        raise RuntimeError("No token requests were counted. The counting wrapper did not work.")
    if count > MOST_TOKEN_REQUESTS_EXPECTED:
        raise RuntimeError(f"{detail}. Expected at most {MOST_TOKEN_REQUESTS_EXPECTED}: one for each client.")
    return detail


def check_trace_in_phoenix(trace_id):
    # An empty price list: we only want the tokens and the model names Phoenix saw.
    cost = get_trace_cost(trace_id, {})
    if cost["input_tokens"] == 0:
        raise RuntimeError(f"Phoenix has the trace, but no tokens in it: {cost!r}")
    return f"{cost['input_tokens']} tokens in, {cost['output_tokens']} out. Model names in Phoenix: {cost['models_without_price']}"


# ---- Part 4: run the checks ----

setup_logging("aicookbook-check-models", level="WARNING")
setup_tracing("aicookbook-check-models")
start_request()

openai_trace_id = run_check("raw OpenAI client", check_raw_openai_client)
claude_trace_id = run_check("raw Claude client", check_raw_claude_client)
run_check("LangChain OpenAI model", check_langchain_openai_model)
run_check("LangChain Claude model", check_langchain_claude_model)
run_check("structured answer, OpenAI", check_structured_answer_openai)
run_check("structured answer, Claude", check_structured_answer_claude)
run_check("embeddings", check_embeddings)
run_check("reasoning effort", check_reasoning_effort)
run_check("one shared sign-in", check_sign_ins)

print(f"Waiting {SECONDS_TO_WAIT_FOR_PHOENIX} seconds for Phoenix to get the traces...")
time.sleep(SECONDS_TO_WAIT_FOR_PHOENIX)


def check_openai_trace():
    return check_trace_in_phoenix(openai_trace_id)


def check_claude_trace():
    return check_trace_in_phoenix(claude_trace_id)


run_check("OpenAI call in Phoenix", check_openai_trace)
run_check("Claude call in Phoenix", check_claude_trace)

failed_count = print_report()
print('Open Phoenix, project "aicookbook-check-models", to see every call.')
if failed_count > 0:
    sys.exit(1)
