"""Example: a tool-using agent with a step limit, and an evaluation of 10 cases, with aicookbook.

What it shows:
    1. build_agent() and run_agent()   an agent answers with the help of a tool
    2. the step limit                  an agent with max_steps=1 stops with a clear error
    3. run_evaluation()                10 test questions, and the match rate

Every agent step shows in Phoenix (project "use-agents-and-evaluation-example").

Before you run it:
    - Sign in to Azure:        az login
    - Install the extras:      pip install "aicookbook[agents]"
    - Start Phoenix (for example in Docker). If it has sign-in turned on, set PHOENIX_API_KEY
      from the Keychain or Key Vault. Never put the key in a file.
    - Set the settings:
        export AICOOKBOOK_FOUNDRY_ENDPOINT="https://<resource>.services.ai.azure.com"
        export AICOOKBOOK_CHAT_DEPLOYMENT="chat"
        export AICOOKBOOK_CHAT_API="openai"        (or "anthropic" for a Claude deployment)
        export PHOENIX_COLLECTOR_ENDPOINT="http://localhost:6006"
    - Your identity needs the "Foundry User" role on the Foundry resource.

Cost: about 25 small model calls.

Run it:
    python examples/use_agents_and_evaluation.py
"""

import logging

from langchain_core.tools import tool

from aicookbook.agents import build_agent, run_agent
from aicookbook.azure.models import get_chat_model
from aicookbook.evaluation import run_evaluation
from aicookbook.logs import setup_logging, start_request
from aicookbook.settings import check_settings
from aicookbook.tracing import setup_tracing, trace_request


# ---- Part 1: the shops and the tool ----
# Made-up opening hours. The agent can only learn them through the tool.
OPENING_HOURS = {
    "bakery": {"opens": "07:30", "closes": "16:00"},
    "bookshop": {"opens": "09:00", "closes": "18:00"},
    "hardware store": {"opens": "08:00", "closes": "17:30"},
    "pharmacy": {"opens": "08:30", "closes": "20:00"},
    "post office": {"opens": "09:30", "closes": "13:00"},
}


# @tool turns the function into a tool the agent can call.
# The model reads the description (the docstring) to decide when to call it.
@tool
def get_opening_hours(shop: str) -> str:
    """Get the opening and closing time of a shop. Shops: bakery, bookshop, hardware store, pharmacy, post office."""
    shop_name = shop.strip().lower()
    if shop_name not in OPENING_HOURS:
        return f"No shop named {shop!r}."
    hours = OPENING_HOURS[shop_name]
    return f"The {shop_name} opens at {hours['opens']} and closes at {hours['closes']}."


SYSTEM_PROMPT = (
    "You answer questions about shop opening hours. Always use the get_opening_hours tool. "
    "Reply with the time only, in the form HH:MM, for example 07:30. No other words."
)


# ---- Part 2: start the app ----
# Check every setting at once, so a missing one gives one clear error now, not later.
check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT", "AICOOKBOOK_CHAT_DEPLOYMENT", "PHOENIX_COLLECTOR_ENDPOINT"])
setup_logging("use-agents-and-evaluation-example")
setup_tracing("use-agents-and-evaluation-example")
start_request()
log = logging.getLogger("use_agents_and_evaluation")

chat_model = get_chat_model()


# ---- Part 3: one agent run ----
log.info("1. Run the agent on one question")
agent = build_agent(chat_model, [get_opening_hours], SYSTEM_PROMPT, max_steps=5)
with trace_request("one-question"):
    result = run_agent(agent, "When does the bakery open?")
print("Answer:", result["answer"])


# ---- Part 4: the step limit ----
log.info("2. An agent with max_steps=1 cannot finish")
# The first model call asks for the tool. The second call would give the answer,
# but the limit is 1, so the agent stops before it.
short_agent = build_agent(chat_model, [get_opening_hours], SYSTEM_PROMPT, max_steps=1)
try:
    with trace_request("step-limit"):
        run_agent(short_agent, "When does the bakery open?")
    print("The agent finished in 1 step (it did not call the tool).")
except RuntimeError as error:
    print("Stopped as planned:", error)


# ---- Part 5: evaluate the agent on 10 questions ----
log.info("3. Evaluate the agent on 10 questions")
cases = []
for shop_name, hours in OPENING_HOURS.items():
    cases.append({"input": f"When does the {shop_name} open?", "expected": hours["opens"]})
    cases.append({"input": f"When does the {shop_name} close?", "expected": hours["closes"]})


def ask_the_agent(question):
    """Run the agent on one test question and return its answer text."""
    return run_agent(agent, question)["answer"]


evaluation = run_evaluation(cases, ask_the_agent)

print()
print(f"Match rate: {evaluation['match_rate']:.0%} ({len(cases)} cases)")
for case_result in evaluation["results"]:
    mark = "OK  "
    if not case_result["matched"]:
        mark = "MISS"
    print(f"  {mark} {case_result['input']:<40} expected {case_result['expected']}, got {case_result['answer']!r}")
    if case_result["error"] is not None:
        print(f"       error: {case_result['error']}")
