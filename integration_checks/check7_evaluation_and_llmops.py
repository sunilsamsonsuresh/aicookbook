"""integration_checks/check7_evaluation_and_llmops.py: the real check of evaluation, prompts, feedback and cost.

It checks:
    1. a prompt saved in Phoenix can be loaded with get_prompt(), with its variables filled in
    2. a missing variable and a missing prompt give clear errors
    3. run_evaluation() on 10 questions gives a match rate of 0.8 or more
    4. judge_answers() scores the 10 answers for relevance, correctness and groundedness
    5. record_feedback() saves a thumbs up on a trace
    6. get_trace_cost() counts each model call once: its tokens equal the tokens
       the model reported (LangChain and the openai tracer both record the same call)
    7. get_trace_cost() gives the cost from a price list

Before you run it:
    - Deploy the test resources (see azure_resources/README.md) and wait 10 minutes for the roles.
    - Start Phoenix in Docker. If it has sign-in turned on, set PHOENIX_API_KEY
      from the Keychain. Never put the key in a file.
    - Install the extras:  pip install "aicookbook[agents,llmops]"
    - Set the settings from the deploy outputs:
        export AICOOKBOOK_FOUNDRY_ENDPOINT="https://<name>.services.ai.azure.com"
        export AICOOKBOOK_CHAT_DEPLOYMENT="chat"
        export AICOOKBOOK_CLAUDE_DEPLOYMENT="claude"
        export PHOENIX_COLLECTOR_ENDPOINT="http://localhost:6006"

Cost: about 45 small model calls, a few cents at most.

Run it (from the aicookbook-sdk folder):
    python integration_checks/check7_evaluation_and_llmops.py
"""

import os
import sys
import time

from phoenix.client import Client
from phoenix.client.types import PromptVersion
from pydantic import BaseModel

from aicookbook.azure.models import get_chat_model, get_structured_answer
from aicookbook.evaluation import judge_answers, run_evaluation
from aicookbook.feedback import record_feedback
from aicookbook.logs import setup_logging, start_request
from aicookbook.prompts import get_prompt
from aicookbook.settings import check_settings
from aicookbook.tracing import get_trace_cost, setup_tracing

from check_report import print_report, run_check


# ---- Part 1: settings and fixed values ----

check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT", "AICOOKBOOK_CHAT_DEPLOYMENT", "AICOOKBOOK_CLAUDE_DEPLOYMENT", "PHOENIX_COLLECTOR_ENDPOINT"])
CHAT_DEPLOYMENT = os.environ["AICOOKBOOK_CHAT_DEPLOYMENT"]
CLAUDE_DEPLOYMENT = os.environ["AICOOKBOOK_CLAUDE_DEPLOYMENT"]

APP_NAME = "aicookbook-check-evaluation-and-llmops"
PROMPT_NAME = "aicookbook-check-shop-hours"

# Made-up opening hours: 5 shops, 2 questions each, so 10 cases.
OPENING_HOURS = {
    "bakery": {"opens": "07:30", "closes": "16:00"},
    "bookshop": {"opens": "09:00", "closes": "18:00"},
    "hardware store": {"opens": "08:00", "closes": "17:30"},
    "pharmacy": {"opens": "08:30", "closes": "20:00"},
    "post office": {"opens": "09:30", "closes": "13:00"},
}

# The same facts as one text: the prompt gets it, and the groundedness judge checks against it.
SHOP_FACTS = ""
for shop_name, hours in OPENING_HOURS.items():
    SHOP_FACTS = SHOP_FACTS + f"The {shop_name} opens at {hours['opens']} and closes at {hours['closes']}. "

MINIMUM_MATCH_RATE = 0.8
MINIMUM_JUDGE_PASS_RATE = 0.8
SECONDS_TO_WAIT_FOR_PHOENIX = 10

# Made-up prices in US dollars for one million tokens. Only for the cost sum, not real prices.
MADE_UP_PRICE = {"input_per_million": 1.00, "output_per_million": 10.00}


class TimeAnswer(BaseModel):
    """The model's answer: a time in the form HH:MM."""

    time: str


# What the checks found, for the checks that come after them.
found = {"prompt_version": None, "evaluation": None, "model_calls": {}}


# ---- Part 2: prompt checks ----

def check_save_prompt():
    # Usually you write prompts in the Phoenix "Prompts" page. The check saves one with the Phoenix client.
    saved_version = Client().prompts.create(
        name=PROMPT_NAME,
        prompt_description="aicookbook real check: shop opening hours.",
        version=PromptVersion(
            [
                {"role": "system", "content": "You answer questions about shops in {{ town }}. Use only these facts: {{ facts }} Reply with the time only, in the form HH:MM."},
                {"role": "user", "content": "{{ question }}"},
            ],
            model_name=CHAT_DEPLOYMENT,
        ),
    )
    found["prompt_version"] = saved_version.id
    return f"saved version {saved_version.id}"


def check_get_prompt():
    prompt = get_prompt(PROMPT_NAME, variables={"town": "Leeds", "facts": SHOP_FACTS, "question": "When does the bakery open?"})
    if prompt["version"] != found["prompt_version"]:
        raise RuntimeError(f"Expected the newest version {found['prompt_version']!r}. Got {prompt['version']!r}.")
    if "shops in Leeds" not in prompt["messages"][0]["content"]:
        raise RuntimeError(f"The variable was not filled in: {prompt['messages'][0]['content']!r}")
    return f"version {prompt['version']}, {len(prompt['messages'])} messages, variables filled in"


def check_missing_variable():
    try:
        get_prompt(PROMPT_NAME, variables={"town": "Leeds"})
    except ValueError as error:
        return f"clear error: {error}"
    raise RuntimeError("A missing variable gave no error.")


def check_missing_prompt():
    try:
        get_prompt("aicookbook-no-such-prompt")
    except RuntimeError as error:
        return f"clear error: {error}"
    raise RuntimeError("A missing prompt gave no error.")


# ---- Part 3: evaluation, judges and feedback ----

def answer_one_question(question):
    """The app under check: load the prompt, then ask the model for a time."""
    prompt = get_prompt(PROMPT_NAME, version=found["prompt_version"], variables={"town": "Leeds", "facts": SHOP_FACTS, "question": question})
    answer = get_structured_answer(prompt["messages"][1]["content"], TimeAnswer, instructions=prompt["messages"][0]["content"])
    return answer.time


def check_evaluation():
    cases = []
    for shop_name, hours in OPENING_HOURS.items():
        cases.append({"input": f"When does the {shop_name} open?", "expected": hours["opens"], "context": SHOP_FACTS})
        cases.append({"input": f"When does the {shop_name} close?", "expected": hours["closes"], "context": SHOP_FACTS})
    evaluation = run_evaluation(cases, answer_one_question)
    found["evaluation"] = evaluation
    if evaluation["match_rate"] < MINIMUM_MATCH_RATE:
        raise RuntimeError(f"Match rate {evaluation['match_rate']:.0%}, below {MINIMUM_MATCH_RATE:.0%}.")
    return f"match rate {evaluation['match_rate']:.0%} of {len(cases)} cases"


def check_judges():
    if found["evaluation"] is None:
        raise RuntimeError("The evaluation check did not run, so there is nothing to judge.")
    scores = judge_answers(found["evaluation"]["results"], checks=["relevance", "correctness", "groundedness"])
    passed_count = 0
    for score in scores:
        if score["explanation"] == "":
            raise RuntimeError(f"A score has no explanation: {score}")
        if score["score"] == 1.0:
            passed_count = passed_count + 1
    pass_rate = passed_count / len(scores)
    if pass_rate < MINIMUM_JUDGE_PASS_RATE:
        raise RuntimeError(f"Only {passed_count} of {len(scores)} scores passed. First explanation: {scores[0]['explanation']!r}")
    return f"{passed_count} of {len(scores)} scores passed, each saved on its trace"


def check_feedback():
    if found["evaluation"] is None:
        raise RuntimeError("The evaluation check did not run, so there is no trace to give feedback on.")
    trace_id = found["evaluation"]["results"][0]["trace_id"]
    record_feedback(trace_id, 1, comment="Real check: clear and quick.")
    return f"thumbs up saved on trace {trace_id}. See it in Phoenix"


# ---- Part 4: tokens and cost ----

def ask_langchain_model(deployment, api, model_name):
    """Ask one question through LangChain, and keep the tokens the model reported."""
    reply = get_chat_model(deployment=deployment, api=api).invoke("Name one planet. One word only.")
    usage = reply.usage_metadata
    if usage is None:
        raise RuntimeError("The model reported no token counts.")
    found["model_calls"][model_name] = {"input_tokens": usage["input_tokens"], "output_tokens": usage["output_tokens"]}
    return f"the model reported {usage['input_tokens']} tokens in, {usage['output_tokens']} out"


def check_ask_gpt():
    return ask_langchain_model(CHAT_DEPLOYMENT, "openai", "GPT")


def check_ask_claude():
    return ask_langchain_model(CLAUDE_DEPLOYMENT, "anthropic", "Claude")


def check_tokens_counted_once(model_name):
    if model_name not in found["model_calls"]:
        raise RuntimeError(f"The {model_name} call did not run.")
    model_call = found["model_calls"][model_name]
    cost = get_trace_cost(model_call["trace_id"], {})
    if cost["input_tokens"] != model_call["input_tokens"] or cost["output_tokens"] != model_call["output_tokens"]:
        raise RuntimeError(
            f"Phoenix: {cost['input_tokens']} in, {cost['output_tokens']} out. "
            f"The model: {model_call['input_tokens']} in, {model_call['output_tokens']} out. Model names: {cost['models_without_price']}"
        )
    model_call["model_names"] = cost["models_without_price"]
    return f"{cost['input_tokens']} in, {cost['output_tokens']} out, the same as the model. Model names in Phoenix: {cost['models_without_price']}"


def check_gpt_tokens():
    return check_tokens_counted_once("GPT")


def check_claude_tokens():
    return check_tokens_counted_once("Claude")


def check_cost_from_prices():
    if "model_names" not in found["model_calls"].get("GPT", {}):
        raise RuntimeError("The GPT token check did not pass, so the model name is not known.")
    model_call = found["model_calls"]["GPT"]
    # A price list with the model names Phoenix uses.
    prices = {}
    for model_name in model_call["model_names"]:
        prices[model_name] = MADE_UP_PRICE
    cost = get_trace_cost(model_call["trace_id"], prices)
    expected_cost = model_call["input_tokens"] / 1_000_000 * 1.00 + model_call["output_tokens"] / 1_000_000 * 10.00
    if cost["models_without_price"] != [] or abs(cost["cost_usd"] - expected_cost) > 1e-9:
        raise RuntimeError(f"Expected ${expected_cost:.6f} and no models without a price. Got {cost}.")
    return f"${cost['cost_usd']:.6f}, the same as tokens x price"


# ---- Part 5: run the checks ----

setup_logging(APP_NAME, level="WARNING")
setup_tracing(APP_NAME)
start_request()

run_check("save a prompt in Phoenix", check_save_prompt)
run_check("load the prompt", check_get_prompt)
run_check("a missing variable gives a clear error", check_missing_variable)
run_check("a missing prompt gives a clear error", check_missing_prompt)
# run_evaluation() starts one trace for each case, so this check starts none.
run_check("evaluation of 10 cases", check_evaluation, in_trace=False)
run_check("judges score 10 answers", check_judges)
run_check("feedback on a trace", check_feedback)

# Keep the trace ID of each model call, so the token checks can find it in Phoenix.
gpt_trace_id = run_check("ask GPT through LangChain", check_ask_gpt)
claude_trace_id = run_check("ask Claude through LangChain", check_ask_claude)
if "GPT" in found["model_calls"]:
    found["model_calls"]["GPT"]["trace_id"] = gpt_trace_id
if "Claude" in found["model_calls"]:
    found["model_calls"]["Claude"]["trace_id"] = claude_trace_id

print(f"Waiting {SECONDS_TO_WAIT_FOR_PHOENIX} seconds for Phoenix to get the traces...")
time.sleep(SECONDS_TO_WAIT_FOR_PHOENIX)

run_check("GPT tokens counted once", check_gpt_tokens)
run_check("Claude tokens counted once", check_claude_tokens)
run_check("cost from a price list", check_cost_from_prices)

failed_count = print_report()
print(f'Open Phoenix, project "{APP_NAME}", to see the judge scores and the feedback on the traces.')
if failed_count > 0:
    sys.exit(1)
