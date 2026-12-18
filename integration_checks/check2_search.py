"""integration_checks/check2_search.py: the real check of aicookbook.azure.search on Azure.

It loads 10 home safety guides (sample_data/home_safety_guides.json) and checks:
    1. create_index() makes the index, and a second call does nothing
    2. load_documents() loads one chunk for each guide
    3. the guides can be found a few seconds after loading
    4. hybrid search finds the bushfire guide for "house near forest fires" in the top 3
       (aikit missed it: the guide has none of those words, and the fireplace guide has all of them)
    5. a filter returns only the guides with that topic
    6. a "'" in a filter value cannot change the filter
    7. loading the same guides again replaces them, with no copies

Before you run it:
    - Deploy the test resources (see azure_resources/README.md) and wait 10 minutes for the roles.
    - Start Phoenix in Docker. If it has sign-in turned on, set PHOENIX_API_KEY
      from the Keychain. Never put the key in a file.
    - Install the extras:  pip install "aicookbook[data]"
    - Set the settings from the deploy outputs:
        export AICOOKBOOK_FOUNDRY_ENDPOINT="https://<name>.services.ai.azure.com"
        export AICOOKBOOK_EMBEDDING_DEPLOYMENT="embedding"
        export AZURE_SEARCH_ENDPOINT="https://<name>.search.windows.net"
        export PHOENIX_COLLECTOR_ENDPOINT="http://localhost:6006"

Cost: about 20 embedding calls, less than 1 cent. AI Search Free tier: $0.

Run it (from the aicookbook-sdk folder):
    python integration_checks/check2_search.py
"""

import json
import os
import sys
import time

from aicookbook.azure.search import create_index, load_documents, search
from aicookbook.logs import setup_logging, start_request
from aicookbook.settings import check_settings
from aicookbook.tracing import setup_tracing

from check_report import print_report, run_check


# ---- Part 1: settings and fixed values ----

check_settings([
    "AICOOKBOOK_FOUNDRY_ENDPOINT",
    "AICOOKBOOK_EMBEDDING_DEPLOYMENT",
    "AZURE_SEARCH_ENDPOINT",
    "PHOENIX_COLLECTOR_ENDPOINT",
])

INDEX_NAME = "aicookbook-check-guides"

# The guides file is next to this script, in sample_data/.
GUIDES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_data", "home_safety_guides.json")
with open(GUIDES_FILE) as guides_file:
    GUIDES = json.load(guides_file)

# AI Search needs a few seconds before new chunks show in results.
MOST_SECONDS_TO_WAIT_FOR_INDEX = 60
SECONDS_BETWEEN_TRIES = 3


def sources_of(results):
    """Return the list of source IDs in search results, best first."""
    sources = []
    for result in results:
        sources.append(result["source"])
    return sources


# ---- Part 2: the checks ----

def check_create_index():
    create_index(INDEX_NAME, filter_fields=["topic"])
    # A second call must find the index and do nothing.
    create_index(INDEX_NAME, filter_fields=["topic"])
    return f"index {INDEX_NAME!r} is there"


def check_load_documents():
    chunk_count = load_documents(INDEX_NAME, GUIDES)
    # Each guide is short, so each one is one chunk.
    if chunk_count != len(GUIDES):
        raise RuntimeError(f"Expected {len(GUIDES)} chunks. Got {chunk_count}.")
    return f"{chunk_count} chunks loaded"


def check_guides_can_be_found():
    start_time = time.perf_counter()
    while time.perf_counter() - start_time < MOST_SECONDS_TO_WAIT_FOR_INDEX:
        results = search(INDEX_NAME, "roof inspection", top=3)
        if len(results) > 0:
            return f"found after {time.perf_counter() - start_time:.0f} s"
        time.sleep(SECONDS_BETWEEN_TRIES)
    raise RuntimeError(f"No results after {MOST_SECONDS_TO_WAIT_FOR_INDEX} s.")


def check_hybrid_search():
    results = search(INDEX_NAME, "house near forest fires", top=3)
    sources = sources_of(results)
    if "GUIDE-001" not in sources:
        raise RuntimeError(f"The bushfire guide GUIDE-001 is not in the top 3: {sources}")
    rank = sources.index("GUIDE-001") + 1
    return f"GUIDE-001 is number {rank} of 3: {sources}"


def check_filter():
    results = search(INDEX_NAME, "what must I check every year", top=5, filters={"topic": "roof"})
    sources = sources_of(results)
    if len(sources) == 0:
        raise RuntimeError("The filter returned nothing.")
    for source in sources:
        if source not in ["GUIDE-004", "GUIDE-005"]:
            raise RuntimeError(f"The filter let through a guide that is not about roofs: {sources}")
    return f"only roof guides: {sources}"


def check_quote_in_filter():
    # Without the "'" escape, this value would add "or topic eq 'roof'" to the filter.
    tricky_value = "smoke alarms' or topic eq 'roof"
    results = search(INDEX_NAME, "roof", top=5, filters={"topic": tricky_value})
    if len(results) > 0:
        raise RuntimeError(f"The value changed the filter. It found: {sources_of(results)}")
    return "no results, and no error: the value could not change the filter"


def check_load_again_has_no_copies():
    load_documents(INDEX_NAME, GUIDES)
    # Wait a moment, so a copy (if any) would show in the results.
    time.sleep(SECONDS_BETWEEN_TRIES)
    results = search(INDEX_NAME, "home safety", top=50)
    sources = sources_of(results)
    for source in sources:
        if sources.count(source) > 1:
            raise RuntimeError(f"{source} is in the index {sources.count(source)} times.")
    return f"{len(sources)} chunks, each guide once"


# ---- Part 3: run the checks ----

setup_logging("aicookbook-check-search", level="WARNING")
setup_tracing("aicookbook-check-search")
start_request()

run_check("create index", check_create_index)
run_check("load 10 guides", check_load_documents)
run_check("guides can be found", check_guides_can_be_found)
run_check("hybrid search: house near forest fires", check_hybrid_search)
run_check("filter on topic", check_filter)
run_check("a quote in a filter value", check_quote_in_filter)
run_check("load again, no copies", check_load_again_has_no_copies)

failed_count = print_report()
if failed_count > 0:
    sys.exit(1)
