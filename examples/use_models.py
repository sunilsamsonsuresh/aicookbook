"""Example: use models from two providers in Microsoft Foundry with aicookbook.azure.models.

What it shows:
    1. The raw OpenAI-style client (OpenAI, DeepSeek, Llama, Grok, Mistral and others)
    2. The raw Claude client
    3. LangChain chat models for both
    4. Structured answers from both
    5. Embeddings

Before you run it:
    - Sign in to Azure:        az login
    - Install the extras:      pip install "aicookbook[agents]"
    - Set the settings:
        export AICOOKBOOK_FOUNDRY_ENDPOINT="https://<resource>.services.ai.azure.com"
        export AICOOKBOOK_EMBEDDING_DEPLOYMENT="embedding"
    - Change the two deployment names below to your own.
    - Your identity needs the "Foundry User" role on the Foundry resource.

Run it:
    python examples/use_models.py
"""

import logging

from pydantic import BaseModel

from aicookbook.azure.models import (
    get_anthropic_client,
    get_chat_model,
    get_openai_client,
    get_structured_answer,
    make_embeddings,
)
from aicookbook.logs import setup_logging, start_request
from aicookbook.settings import check_settings


# ---- Part 1: your deployment names ----
# Change these to the names of your deployments in Foundry.
OPENAI_STYLE_DEPLOYMENT = "chat"            # for example gpt-5-mini, DeepSeek-V3.1 or Llama-4-Maverick
CLAUDE_DEPLOYMENT = "claude-sonnet-5-5"     # a Claude deployment


# The shape of the structured answer we want back.
class CityAnswer(BaseModel):
    city: str
    country: str


# ---- Part 2: start the app ----
# Check every setting at once, so a missing one gives one clear error now, not later.
check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT", "AICOOKBOOK_EMBEDDING_DEPLOYMENT"])
setup_logging("use-models-example")
start_request()
log = logging.getLogger("use_models")


# ---- Part 3: raw clients ----
log.info("1. Raw OpenAI-style client")
openai_client = get_openai_client()
reply = openai_client.chat.completions.create(
    model=OPENAI_STYLE_DEPLOYMENT,
    messages=[{"role": "user", "content": "Say hello in five words."}],
)
print("OpenAI-style model:", reply.choices[0].message.content)

log.info("2. Raw Claude client")
claude_client = get_anthropic_client()
reply = claude_client.messages.create(
    model=CLAUDE_DEPLOYMENT,
    max_tokens=1000,
    messages=[{"role": "user", "content": "Say hello in five words."}],
)
# A Claude reply is a list of blocks. Print the text blocks.
for block in reply.content:
    if block.type == "text":
        print("Claude:", block.text)


# ---- Part 4: LangChain chat models ----
log.info("3. LangChain chat models")
openai_style_model = get_chat_model(deployment=OPENAI_STYLE_DEPLOYMENT)
claude_model = get_chat_model(deployment=CLAUDE_DEPLOYMENT, api="anthropic", reasoning_effort="low")

# .text gives the reply as plain text for both styles. (A Claude reply can hold several blocks.)
print("LangChain, OpenAI-style:", openai_style_model.invoke("Name one planet.").text)
print("LangChain, Claude:", claude_model.invoke("Name one planet.").text)


# ---- Part 5: structured answers ----
log.info("4. Structured answers")
question = "Which city is the Eiffel Tower in?"

answer = get_structured_answer(question, CityAnswer, deployment=OPENAI_STYLE_DEPLOYMENT)
print("Structured, OpenAI-style:", answer.city, "/", answer.country)

answer = get_structured_answer(question, CityAnswer, deployment=CLAUDE_DEPLOYMENT, api="anthropic")
print("Structured, Claude:", answer.city, "/", answer.country)


# ---- Part 6: embeddings ----
log.info("5. Embeddings")
vectors = make_embeddings(["house near forest fires", "flood risk"])
print("Embeddings:", len(vectors), "vectors with", len(vectors[0]), "numbers each")
