"""Example: create a search index, load 3 short guides and run hybrid searches with aicookbook.azure.search.

What it shows:
    1. create_index() with one filter field, "topic"
    2. load_documents() with 3 small home-safety guides
    3. search() with and without a filter

The test question "house near forest fires" uses none of the words "wildfire" or "zone".
Keyword search alone can miss the wildfire guide. Hybrid search finds it by meaning.

Before you run it:
    - Sign in to Azure:        az login
    - Install the extras:      pip install "aicookbook[data]"
    - Set the settings:
        export AICOOKBOOK_FOUNDRY_ENDPOINT="https://<resource>.services.ai.azure.com"
        export AICOOKBOOK_EMBEDDING_DEPLOYMENT="embedding"
        export AZURE_SEARCH_ENDPOINT="https://<name>.search.windows.net"
    - Your identity needs these roles:
        "Foundry User" on the Foundry resource (for the embeddings)
        "Search Service Contributor" and "Search Index Data Contributor" on the search service

Run it:
    python examples/use_search.py
"""

import logging

from aicookbook.azure.search import create_index, load_documents, search
from aicookbook.logs import setup_logging, start_request
from aicookbook.settings import check_settings


# ---- Part 1: the index name and the sample documents ----
INDEX_NAME = "aicookbook-example-guides"

GUIDES = [
    {
        "source": "GUIDE-001",
        "topic": "wildfire",
        "content": (
            "Homes in a high wildfire zone need a clear space of 30 metres around the building. "
            "Remove dry plants and dead leaves. Use a roof that does not catch fire easily."
        ),
    },
    {
        "source": "GUIDE-002",
        "topic": "flood",
        "content": (
            "Homes in a flood zone need the electric panel above the highest expected water level. "
            "Keep sandbags ready and know the way to higher ground."
        ),
    },
    {
        "source": "GUIDE-003",
        "topic": "roof",
        "content": (
            "Check a roof every year. A roof older than 20 years needs an inspection "
            "for loose tiles, leaks and damaged gutters."
        ),
    },
]


# ---- Part 2: start the app ----
# Check every setting at once, so a missing one gives one clear error now, not later.
check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT", "AICOOKBOOK_EMBEDDING_DEPLOYMENT", "AZURE_SEARCH_ENDPOINT"])
setup_logging("use-search-example")
start_request()
log = logging.getLogger("use_search")


# ---- Part 3: create the index and load the guides ----
log.info("1. Create the index (does nothing if it exists)")
create_index(INDEX_NAME, filter_fields=["topic"])

log.info("2. Load the guides")
loaded = load_documents(INDEX_NAME, GUIDES)
print("Chunks loaded:", loaded)
# Azure AI Search needs a moment before new chunks show in results.
# If the first search finds nothing, run the script again.


# ---- Part 4: search ----
log.info("3. Hybrid search")
results = search(INDEX_NAME, "house near forest fires", top=3)
print("\nQuestion: house near forest fires")
for result in results:
    print(f"  {result['source']}  score {result['score']:.4f}  {result['content'][:60]}...")

log.info("4. Hybrid search with a filter")
results = search(INDEX_NAME, "what must I check every year", top=3, filters={"topic": "roof"})
print("\nQuestion: what must I check every year (only topic = roof)")
for result in results:
    print(f"  {result['source']}  score {result['score']:.4f}  {result['content'][:60]}...")
