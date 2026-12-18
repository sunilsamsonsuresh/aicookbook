"""integration_checks/check4_database_and_secrets.py: the real check of aicookbook.azure.database and .secrets.

It checks:
    1. save_record() saves 3 made-up orders in Cosmos DB
    2. get_record() reads one order back, the same as saved
    3. get_record() gives None for an order that is not there
    4. find_records() finds the 2 open orders
    5. a "'" in a filter value cannot change the query
    6. saving an order again replaces it
    7. get_secret() reads the test secret (the value is never printed)
    8. a secret that is not there gives a clear error

Before you run it:
    - Deploy the test resources (see azure_resources/README.md) and wait 10 minutes for the roles.
    - Start Phoenix in Docker. If it has sign-in turned on, set PHOENIX_API_KEY
      from the Keychain. Never put the key in a file.
    - Install the extras:  pip install "aicookbook[data]"
    - Set the settings from the deploy outputs:
        export AZURE_COSMOS_ENDPOINT="https://<name>.documents.azure.com:443/"
        export AICOOKBOOK_DATABASE_NAME="aicookbook"
        export AZURE_KEYVAULT_URL="https://<name>.vault.azure.net/"
        export PHOENIX_COLLECTOR_ENDPOINT="http://localhost:6006"

Cost: a few database and vault calls, less than 1 cent.

Run it (from the aicookbook-sdk folder):
    python integration_checks/check4_database_and_secrets.py
"""

import sys

from aicookbook.azure.database import find_records, get_record, save_record
from aicookbook.azure.secrets import get_secret
from aicookbook.logs import setup_logging, start_request
from aicookbook.settings import check_settings
from aicookbook.tracing import setup_tracing

from check_report import print_report, run_check


# ---- Part 1: settings and fixed values ----

check_settings(["AZURE_COSMOS_ENDPOINT", "AICOOKBOOK_DATABASE_NAME", "AZURE_KEYVAULT_URL", "PHOENIX_COLLECTOR_ENDPOINT"])

# The container and the secret the Bicep makes.
CONTAINER = "example-orders"
SECRET_NAME = "example-secret"

ORDERS = [
    {"id": "check-order-1", "status": "open", "city": "Leeds", "total": 120.5},
    {"id": "check-order-2", "status": "closed", "city": "York", "total": 80.0},
    {"id": "check-order-3", "status": "open", "city": "York", "total": 45.25},
]


def ids_of(records):
    """Return the sorted list of record IDs."""
    ids = []
    for record in records:
        ids.append(record["id"])
    ids.sort()
    return ids


# ---- Part 2: the checks ----

def check_save_records():
    for order in ORDERS:
        save_record(CONTAINER, order)
    return f"{len(ORDERS)} orders saved"


def check_get_record():
    order = get_record(CONTAINER, "check-order-1")
    if order != ORDERS[0]:
        raise RuntimeError(f"Expected {ORDERS[0]}. Got {order}.")
    return f"read back: {order}"


def check_missing_record():
    order = get_record(CONTAINER, "check-order-999")
    if order is not None:
        raise RuntimeError(f"Expected None. Got {order}.")
    return "None, as expected"


def check_find_records():
    open_orders = find_records(CONTAINER, filters={"status": "open"})
    found_ids = ids_of(open_orders)
    if found_ids != ["check-order-1", "check-order-3"]:
        raise RuntimeError(f"Expected check-order-1 and check-order-3. Got {found_ids}.")
    return f"open orders: {found_ids}"


def check_quote_in_filter():
    # find_records sends values as query parameters, so this value is only text.
    tricky_value = "open' OR c.status = 'closed"
    found = find_records(CONTAINER, filters={"status": tricky_value})
    if len(found) > 0:
        raise RuntimeError(f"The value changed the query. It found: {ids_of(found)}")
    return "no results, and no error: the value could not change the query"


def check_save_replaces():
    changed_order = {"id": "check-order-2", "status": "open", "city": "York", "total": 80.0}
    save_record(CONTAINER, changed_order)
    order = get_record(CONTAINER, "check-order-2")
    # Put the order back as it was, so the check gives the same result next time.
    save_record(CONTAINER, ORDERS[1])
    if order["status"] != "open":
        raise RuntimeError(f"The saved change is not there: {order}")
    return "the second save replaced the order"


def check_get_secret():
    value = get_secret(SECRET_NAME)
    if not isinstance(value, str) or value == "":
        raise RuntimeError("The secret value is empty.")
    # Never print a secret value. The length is enough to show it was read.
    return f"read {SECRET_NAME!r}: a value of {len(value)} characters"


def check_missing_secret():
    try:
        get_secret("no-such-secret")
    except RuntimeError as error:
        if "no-such-secret" not in str(error):
            raise RuntimeError(f"The error does not name the secret: {error}")
        return f"clear error: {error}"
    raise RuntimeError("A secret that is not there gave no error.")


# ---- Part 3: run the checks ----

setup_logging("aicookbook-check-database-and-secrets", level="WARNING")
setup_tracing("aicookbook-check-database-and-secrets")
start_request()

run_check("save 3 orders", check_save_records)
run_check("read one order", check_get_record)
run_check("a missing order gives None", check_missing_record)
run_check("find the open orders", check_find_records)
run_check("a quote in a filter value", check_quote_in_filter)
run_check("save again replaces", check_save_replaces)
run_check("read the test secret", check_get_secret)
run_check("a missing secret gives a clear error", check_missing_secret)

failed_count = print_report()
if failed_count > 0:
    sys.exit(1)
