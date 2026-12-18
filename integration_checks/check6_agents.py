"""integration_checks/check6_agents.py: the real check of aicookbook.agents, on GPT and on Claude.

For each of the 2 models it checks:
    1. the agent uses a tool and gives the right answer
    2. an agent with max_steps=1 stops with a clear error
    3. the agent remembers an earlier message in the same conversation
    4. a tool that needs approval waits, and runs after a person approves
    5. a rejected tool call does not run

Before you run it:
    - Deploy the test resources (see azure_resources/README.md) and wait 10 minutes for the roles.
    - Start Phoenix in Docker. If it has sign-in turned on, set PHOENIX_API_KEY
      from the Keychain. Never put the key in a file.
    - Install the extras:  pip install "aicookbook[agents]"
    - Set the settings from the deploy outputs:
        export AICOOKBOOK_FOUNDRY_ENDPOINT="https://<name>.services.ai.azure.com"
        export AICOOKBOOK_CHAT_DEPLOYMENT="chat"
        export AICOOKBOOK_CLAUDE_DEPLOYMENT="claude"
        export PHOENIX_COLLECTOR_ENDPOINT="http://localhost:6006"

Cost: about 30 small model calls, a few cents at most.

Run it (from the aicookbook-sdk folder):
    python integration_checks/check6_agents.py
"""

import os
import sys

from langchain_core.tools import tool

from aicookbook.agents import build_agent, resume_agent, run_agent
from aicookbook.azure.models import get_chat_model
from aicookbook.logs import setup_logging, start_request
from aicookbook.settings import check_settings
from aicookbook.tracing import setup_tracing

from check_report import print_report, run_check


# ---- Part 1: settings and fixed values ----

check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT", "AICOOKBOOK_CHAT_DEPLOYMENT", "AICOOKBOOK_CLAUDE_DEPLOYMENT", "PHOENIX_COLLECTOR_ENDPOINT"])

# The 2 models to check: (a name for the report, the deployment, the API style).
MODELS = [
    ("GPT", os.environ["AICOOKBOOK_CHAT_DEPLOYMENT"], "openai"),
    ("Claude", os.environ["AICOOKBOOK_CLAUDE_DEPLOYMENT"], "anthropic"),
]

# Made-up opening hours. The agent can only learn them through the tool.
OPENING_HOURS = {
    "bakery": {"opens": "07:30", "closes": "16:00"},
    "post office": {"opens": "09:30", "closes": "13:00"},
}

# Made-up free days for repair visits, and the days the agent booked.
FREE_DAYS = ["Tuesday", "Thursday", "Friday"]
BOOKED_DAYS = []

HOURS_PROMPT = "You answer questions about shop opening hours. Always use the get_opening_hours tool. Reply with the time only, in the form HH:MM."
REPAIR_PROMPT = "You book repair visits. Use get_free_days to find free days, and book_repair to book one. Keep answers short."


# ---- Part 2: the tools ----

@tool
def get_opening_hours(shop: str) -> str:
    """Get the opening and closing time of a shop. Shops: bakery, post office."""
    shop_name = shop.strip().lower()
    if shop_name not in OPENING_HOURS:
        return f"No shop named {shop!r}."
    hours = OPENING_HOURS[shop_name]
    return f"The {shop_name} opens at {hours['opens']} and closes at {hours['closes']}."


@tool
def get_free_days() -> str:
    """Get the days that are free for a repair visit this week."""
    return "Free days: " + ", ".join(FREE_DAYS)


@tool
def book_repair(day: str) -> str:
    """Book a repair visit on one of the free days."""
    if day not in FREE_DAYS:
        return f"{day} is not free. Free days: " + ", ".join(FREE_DAYS)
    BOOKED_DAYS.append(day)
    return f"A repair visit is booked for {day}."


# ---- Part 3: the checks ----

# The chat model under check. Part 4 sets it before each round of checks.
current = {"chat_model": None}


def check_tool_answer():
    agent = build_agent(current["chat_model"], [get_opening_hours], HOURS_PROMPT, max_steps=5)
    result = run_agent(agent, "When does the bakery open?")
    if "07:30" not in result["answer"]:
        raise RuntimeError(f"Expected 07:30. Got {result['answer']!r}.")
    return f"answer: {result['answer']!r}"


def check_step_limit():
    # The first model call asks for the tool. The answer would need a second call.
    agent = build_agent(current["chat_model"], [get_opening_hours], HOURS_PROMPT, max_steps=1)
    try:
        result = run_agent(agent, "When does the post office close?")
    except RuntimeError as error:
        return f"stopped: {error}"
    raise RuntimeError(f"The agent did not stop. It answered in 1 step without the tool: {result['answer']!r}")


def check_memory():
    agent = build_agent(current["chat_model"], [get_opening_hours], "You are a friendly assistant. Keep answers short.", max_steps=5)
    first = run_agent(agent, "Hello, my name is Sam.")
    second = run_agent(agent, "What is my name? Reply with the name only.", conversation_id=first["conversation_id"])
    if "Sam" not in second["answer"]:
        raise RuntimeError(f"The agent did not remember the name. It said: {second['answer']!r}")
    return f"answer: {second['answer']!r}"


def start_booking():
    """Ask the repair agent to book Thursday. Return the agent and the result (it should wait for approval)."""
    BOOKED_DAYS.clear()
    agent = build_agent(current["chat_model"], [get_free_days, book_repair], REPAIR_PROMPT, max_steps=5, tools_needing_approval=["book_repair"])
    result = run_agent(agent, "Book a repair visit on Thursday, please.")
    if result["status"] != "waiting_for_approval":
        raise RuntimeError(f"Expected the agent to wait for approval. Got: {result}")
    tool_names = []
    for tool_call in result["tool_calls"]:
        tool_names.append(tool_call["name"])
    if "book_repair" not in tool_names or len(BOOKED_DAYS) > 0:
        raise RuntimeError(f"Expected book_repair to wait, not run. Tool calls: {result['tool_calls']}, booked: {BOOKED_DAYS}")
    return agent, result


def check_approve():
    agent, result = start_booking()
    result = resume_agent(agent, result["conversation_id"], approved=True)
    if result["status"] != "done" or BOOKED_DAYS != ["Thursday"]:
        raise RuntimeError(f"Expected a booking for Thursday. Booked: {BOOKED_DAYS}, result: {result}")
    return f"booked {BOOKED_DAYS}, answer: {result['answer']!r}"


def check_reject():
    agent, result = start_booking()
    result = resume_agent(agent, result["conversation_id"], approved=False, reason="The customer changed their mind.")
    if result["status"] != "done" or len(BOOKED_DAYS) > 0:
        raise RuntimeError(f"Expected no booking. Booked: {BOOKED_DAYS}, result: {result}")
    return f"nothing booked, answer: {result['answer']!r}"


# ---- Part 4: run the checks on both models ----

setup_logging("aicookbook-check-agents", level="WARNING")
setup_tracing("aicookbook-check-agents")
start_request()

for model_name, deployment, api in MODELS:
    current["chat_model"] = get_chat_model(deployment=deployment, api=api)
    run_check(f"{model_name}: answer with a tool", check_tool_answer)
    run_check(f"{model_name}: step limit", check_step_limit)
    run_check(f"{model_name}: memory", check_memory)
    run_check(f"{model_name}: approve a tool call", check_approve)
    run_check(f"{model_name}: reject a tool call", check_reject)

failed_count = print_report()
if failed_count > 0:
    sys.exit(1)
