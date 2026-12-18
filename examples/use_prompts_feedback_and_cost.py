"""Example: saved prompts, user feedback, the cost of a request, and model judges, with aicookbook.

What it shows:
    1. get_prompt()        load a saved prompt from Phoenix and fill in its variables
    2. record_feedback()   save a user's thumbs up on the trace of the request
    3. get_trace_cost()    the tokens and the cost of that request
    4. judge_answers()     a model scores 3 answers for relevance, correctness and groundedness

Open Phoenix (project "use-prompts-feedback-and-cost-example") to see the traces,
the feedback and the judge scores next to each other.

Before you run it:
    - Sign in to Azure:        az login
    - Install the extras:      pip install "aicookbook[llmops]"
    - Start Phoenix (for example in Docker). If it has sign-in turned on, set PHOENIX_API_KEY
      from the Keychain or Key Vault. Never put the key in a file.
    - Set the settings:
        export AICOOKBOOK_FOUNDRY_ENDPOINT="https://<resource>.services.ai.azure.com"
        export AICOOKBOOK_CHAT_DEPLOYMENT="chat"
        export AICOOKBOOK_CHAT_API="openai"        (or "anthropic" for a Claude deployment)
        export PHOENIX_COLLECTOR_ENDPOINT="http://localhost:6006"
    - Your identity needs the "Foundry User" role on the Foundry resource.

Cost: about 13 small model calls.

Run it:
    python examples/use_prompts_feedback_and_cost.py
"""

import logging
import os
import time

from phoenix.client import Client
from phoenix.client.types import PromptVersion
from pydantic import BaseModel

from aicookbook.azure.models import get_structured_answer
from aicookbook.evaluation import judge_answers, run_evaluation
from aicookbook.feedback import record_feedback
from aicookbook.logs import setup_logging, start_request
from aicookbook.prompts import get_prompt
from aicookbook.settings import check_settings
from aicookbook.tracing import get_trace_cost, get_trace_id, setup_tracing, trace_request


# ---- Part 1: fixed values ----

PROMPT_NAME = "shop-hours-helper"

# Made-up shop facts. The model only knows them from the prompt.
SHOP_FACTS = "The bakery opens at 07:30 and closes at 16:00. The post office opens at 09:30 and closes at 13:00."

# Your prices in US dollars for one million tokens. These numbers are made up:
# use the prices of your own Azure agreement. The model name must be the name Phoenix
# shows on the model call. If a name is wrong, it shows in "models_without_price".
PRICES = {
    "gpt-5-mini": {"input_per_million": 0.25, "output_per_million": 2.00},
}

# How long to wait for Phoenix to get the spans. Spans are sent in the background.
SECONDS_TO_WAIT_FOR_PHOENIX = 5


class ShopAnswer(BaseModel):
    """The model's answer: one short sentence."""

    answer: str


# ---- Part 2: start the app ----
# Check every setting at once, so a missing one gives one clear error now, not later.
check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT", "AICOOKBOOK_CHAT_DEPLOYMENT", "PHOENIX_COLLECTOR_ENDPOINT"])
setup_logging("use-prompts-feedback-and-cost-example")
setup_tracing("use-prompts-feedback-and-cost-example")
start_request()
log = logging.getLogger("use_prompts_feedback_and_cost")


# ---- Part 3: save the prompt in Phoenix (one-time setup) ----
# Usually you write prompts in the Phoenix "Prompts" page. Here we save one with the
# Phoenix client, so the example runs on its own. Each run saves a new version.
log.info("Save the prompt %r in Phoenix", PROMPT_NAME)
phoenix = Client()
phoenix.prompts.create(
    name=PROMPT_NAME,
    prompt_description="Answers questions about shop opening hours.",
    version=PromptVersion(
        [
            {"role": "system", "content": "You answer questions about shops. Use only these facts: {{ facts }} Reply in one short sentence."},
            {"role": "user", "content": "{{ question }}"},
        ],
        model_name=os.environ["AICOOKBOOK_CHAT_DEPLOYMENT"],
    ),
)


# ---- Part 4: load the prompt and answer one question ----
log.info("1. Load the prompt and answer one question")
prompt = get_prompt(PROMPT_NAME, variables={"facts": SHOP_FACTS, "question": "When does the bakery open?"})
print("Prompt version:", prompt["version"])

# The prompt has a system message (the instructions) and a user message (the question).
instructions = prompt["messages"][0]["content"]
question = prompt["messages"][1]["content"]

with trace_request("answer-question"):
    trace_id = get_trace_id()
    reply = get_structured_answer(question, ShopAnswer, instructions=instructions)
print("Answer:", reply.answer)
print("Trace ID:", trace_id)


# ---- Part 5: the user gives a thumbs up ----
log.info("2. Save the user's feedback on the trace")
record_feedback(trace_id, 1, comment="Clear and quick.")
print("Feedback saved.")


# ---- Part 6: the cost of the request ----
log.info("3. Get the tokens and the cost of the request")
time.sleep(SECONDS_TO_WAIT_FOR_PHOENIX)
cost = get_trace_cost(trace_id, PRICES)
print(f"Tokens: {cost['input_tokens']} in, {cost['output_tokens']} out. Cost: ${cost['cost_usd']:.6f}")
if len(cost["models_without_price"]) > 0:
    print("No price for these models, so the cost is not complete:", cost["models_without_price"])


# ---- Part 7: judge 3 answers ----
log.info("4. Judge 3 answers")
# Each case has a "context": the facts the answer must come from (for groundedness).
cases = [
    {"input": "When does the bakery open?", "expected": "07:30", "context": SHOP_FACTS},
    {"input": "When does the post office close?", "expected": "13:00", "context": SHOP_FACTS},
    {"input": "When does the bakery close?", "expected": "16:00", "context": SHOP_FACTS},
]


def answer_one_question(case_question):
    """The app under test: load the prompt, then ask the model."""
    case_prompt = get_prompt(PROMPT_NAME, version=prompt["version"], variables={"facts": SHOP_FACTS, "question": case_question})
    case_reply = get_structured_answer(case_prompt["messages"][1]["content"], ShopAnswer, instructions=case_prompt["messages"][0]["content"])
    return case_reply.answer


# The answers are sentences, so most do not match "07:30" exactly. The judges handle that.
evaluation = run_evaluation(cases, answer_one_question)
scores = judge_answers(evaluation["results"], checks=["relevance", "correctness", "groundedness"])

print()
for score in scores:
    mark = "PASS"
    if score["score"] == 0.0:
        mark = "FAIL"
    print(f"  {mark} {score['check']:<13} {score['input']:<35} {score['explanation']}")
