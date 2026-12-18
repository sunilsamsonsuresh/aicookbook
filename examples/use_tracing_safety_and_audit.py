"""Example: one safe, traced and audited request with aicookbook.

What it shows, all inside one trace in Phoenix:
    1. check_content()          checks the user's question for harmful text
    2. mask_pii()               puts labels in place of the name and the address
    3. get_structured_answer()  asks an OpenAI-style model and a Claude model the masked question
    4. get_trace_id()           gives the ID of this request's trace
    5. write_audit_record()     saves who decided what, with the trace ID

Before you run it:
    - Sign in to Azure:        az login
    - Install the extras:      pip install "aicookbook[data,safety]"
    - Start Phoenix (for example in Docker). If it has sign-in turned on, set PHOENIX_API_KEY
      from the Keychain or Key Vault. Never put the key in a file.
    - Set the settings:
        export AICOOKBOOK_FOUNDRY_ENDPOINT="https://<resource>.services.ai.azure.com"
        export PHOENIX_COLLECTOR_ENDPOINT="http://localhost:6006"
        export AZURE_LANGUAGE_ENDPOINT="https://<name>.cognitiveservices.azure.com/"
        export AZURE_CONTENT_SAFETY_ENDPOINT="https://<name>.cognitiveservices.azure.com/"
        export AZURE_COSMOS_ENDPOINT="https://<name>.documents.azure.com:443/"
        export AICOOKBOOK_DATABASE_NAME="aicookbook"
    - Change the two deployment names below to your own.
    - In Cosmos DB, make a container named "audit-records" with the partition key path "/id".
    - Your identity needs these roles:
        "Foundry User" on the Foundry resource
        "Cognitive Services User" on the Language and Content Safety resources
        "Cosmos DB Built-in Data Contributor" (a Cosmos DB data role) on the account

Run it:
    python examples/use_tracing_safety_and_audit.py

Then open Phoenix, project "use-tracing-safety-and-audit-example".
You see one trace named "answer-question" with both model calls inside it.
"""

import logging

from pydantic import BaseModel

from aicookbook.azure.audit import write_audit_record
from aicookbook.azure.models import get_structured_answer
from aicookbook.azure.safety import check_content, mask_pii
from aicookbook.logs import setup_logging, start_request
from aicookbook.settings import check_settings
from aicookbook.tracing import get_trace_id, setup_tracing, trace_request


# ---- Part 1: your deployment names and the question ----
# Change these to the names of your deployments in Foundry.
OPENAI_STYLE_DEPLOYMENT = "chat"            # for example gpt-5-mini, DeepSeek-V3.1 or Llama-4-Maverick
CLAUDE_DEPLOYMENT = "claude-sonnet-5-5"     # a Claude deployment

# A made-up question with a made-up name and address in it.
QUESTION = "My name is John Smith and I live at 12 Oak Street. How do I fix a leaking kitchen tap?"


# The shape of the structured answer we want back.
class RepairAnswer(BaseModel):
    first_step: str
    tools_needed: list[str]


# ---- Part 2: start the app ----
# Check every setting at once, so a missing one gives one clear error now, not later.
check_settings([
    "AICOOKBOOK_FOUNDRY_ENDPOINT",
    "PHOENIX_COLLECTOR_ENDPOINT",
    "AZURE_LANGUAGE_ENDPOINT",
    "AZURE_CONTENT_SAFETY_ENDPOINT",
    "AZURE_COSMOS_ENDPOINT",
    "AICOOKBOOK_DATABASE_NAME",
])
setup_logging("use-tracing-safety-and-audit-example")
setup_tracing("use-tracing-safety-and-audit-example")
request_id = start_request()
log = logging.getLogger("use_tracing_safety_and_audit")


# ---- Part 3: one request, in one trace ----
with trace_request("answer-question"):

    log.info("1. Check the question for harmful text")
    content_check = check_content(QUESTION)
    print("Allowed:", content_check["allowed"], content_check["categories"])

    if not content_check["allowed"]:
        # Stop here: do not send harmful text to a model. Record the decision.
        record = write_audit_record("block-question", "ai", {"categories": content_check["categories"]})
        print("Blocked. Audit record:", record["id"])

    else:
        log.info("2. Mask the personal data")
        masked = mask_pii(QUESTION)
        print("Masked question:", masked["masked_text"])
        print("Personal data found:", masked["categories"])

        log.info("3. Ask two models the masked question")
        openai_style_answer = get_structured_answer(masked["masked_text"], RepairAnswer, deployment=OPENAI_STYLE_DEPLOYMENT)
        print("OpenAI-style model:", openai_style_answer)
        claude_answer = get_structured_answer(masked["masked_text"], RepairAnswer, deployment=CLAUDE_DEPLOYMENT, api="anthropic")
        print("Claude:", claude_answer)

        log.info("4. Save the audit record")
        # Save the kinds of personal data found, never the data itself.
        record = write_audit_record(
            action="answer-question",
            decided_by="ai",
            details={"personal_data_found": masked["categories"], "first_step": openai_style_answer.first_step},
            versions={"openai_style_model": OPENAI_STYLE_DEPLOYMENT, "claude_model": CLAUDE_DEPLOYMENT},
        )
        print("Audit record:", record["id"], "at", record["time_utc"])

    # The same trace ID is in the audit record, so you can go from the record to the trace.
    print("Request ID:", request_id)
    print("Trace ID:  ", get_trace_id())
