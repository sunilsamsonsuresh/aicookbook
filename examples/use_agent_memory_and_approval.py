"""Example: an agent that remembers the conversation and asks a person before it books, with aicookbook.

What it shows:
    1. Memory     three messages in one conversation. The agent remembers the earlier ones
    2. Approval   the agent pauses before the book_repair tool. You type y or n
    3. Resume     resume_agent() gives your decision to the agent, and it goes on

Every step shows in Phoenix (project "use-agent-memory-and-approval-example").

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

Cost: about 8 small model calls.

Run it:
    python examples/use_agent_memory_and_approval.py
"""

import logging

from langchain_core.tools import tool

from aicookbook.agents import build_agent, resume_agent, run_agent
from aicookbook.azure.models import get_chat_model
from aicookbook.logs import setup_logging, start_request
from aicookbook.settings import check_settings
from aicookbook.tracing import setup_tracing, trace_request


# ---- Part 1: the tools ----
# Made-up free days. The agent can only learn them through the tool.
FREE_DAYS = ["Tuesday", "Thursday", "Friday"]
BOOKED_DAYS = []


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


SYSTEM_PROMPT = "You book repair visits. Use get_free_days to find free days, and book_repair to book one. Keep answers short."


# ---- Part 2: start the app ----
# Check every setting at once, so a missing one gives one clear error now, not later.
check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT", "AICOOKBOOK_CHAT_DEPLOYMENT", "PHOENIX_COLLECTOR_ENDPOINT"])
setup_logging("use-agent-memory-and-approval-example")
setup_tracing("use-agent-memory-and-approval-example")
start_request()
log = logging.getLogger("use_agent_memory_and_approval")

# book_repair waits for a person. get_free_days runs with no approval.
agent = build_agent(get_chat_model(), [get_free_days, book_repair], SYSTEM_PROMPT, max_steps=5, tools_needing_approval=["book_repair"])


def show(result):
    """Print the agent's answer, or the tool calls that wait for approval."""
    if result["status"] == "done":
        print("Agent:", result["answer"])
    else:
        print("Agent wants to run:")
        for tool_call in result["tool_calls"]:
            print(f"  {tool_call['name']}({tool_call['args']})")


# ---- Part 3: message 1, a question the agent answers with a tool ----
log.info("1. Ask for the free days")
with trace_request("message-1"):
    result = run_agent(agent, "Which days are free for a repair visit?")
# Keep the conversation ID, so the next messages go to the same conversation.
conversation_id = result["conversation_id"]
show(result)


# ---- Part 4: message 2, a booking that needs your approval ----
log.info("2. Ask to book. This needs approval")
# "the first one" only makes sense if the agent remembers message 1.
with trace_request("message-2"):
    result = run_agent(agent, "Book the first one, please.", conversation_id=conversation_id)
show(result)

if result["status"] == "waiting_for_approval":
    answer = input("Approve? Type y or n: ")
    approved = answer.strip().lower() == "y"
    reason = ""
    if not approved:
        reason = input("Why not? ")

    with trace_request("approval"):
        result = resume_agent(agent, conversation_id, approved=approved, reason=reason)
    show(result)

print("Booked days:", BOOKED_DAYS)


# ---- Part 5: message 3, a question about the conversation itself ----
log.info("3. Ask about the conversation")
with trace_request("message-3"):
    result = run_agent(agent, "Did you book a visit? Which day?", conversation_id=conversation_id)
show(result)
