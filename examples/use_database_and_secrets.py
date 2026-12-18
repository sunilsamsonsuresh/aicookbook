"""Example: save, read and find records in Cosmos DB, and read a secret from Key Vault, with aicookbook.

What it shows:
    1. save_record()    saves 3 small orders
    2. get_record()     reads one order back, and a missing one (None)
    3. find_records()   finds the open orders
    4. get_secret()     reads a test secret, with no key in the code

Before you run it:
    - Sign in to Azure:        az login
    - Install the extras:      pip install "aicookbook[data]"
    - Set the settings:
        export AZURE_COSMOS_ENDPOINT="https://<name>.documents.azure.com:443/"
        export AICOOKBOOK_DATABASE_NAME="aicookbook"
        export AZURE_KEYVAULT_URL="https://<name>.vault.azure.net/"
    - In Cosmos DB, make the database and a container named "example-orders"
      with the partition key path "/id" (code cannot make them with Entra ID sign-in).
    - In Key Vault, make a test secret named "example-secret" with any made-up value.
    - Your identity needs these roles:
        "Cosmos DB Built-in Data Contributor" (a Cosmos DB data role) on the account
        "Key Vault Secrets User" on the vault

Run it:
    python examples/use_database_and_secrets.py
"""

import logging

from aicookbook.azure.database import find_records, get_record, save_record
from aicookbook.azure.secrets import get_secret
from aicookbook.logs import setup_logging, start_request
from aicookbook.settings import check_settings


# ---- Part 1: the container, the secret name and the sample orders ----
CONTAINER = "example-orders"
SECRET_NAME = "example-secret"

ORDERS = [
    {"id": "order-1", "status": "open", "city": "Leeds", "total": 120.5},
    {"id": "order-2", "status": "closed", "city": "York", "total": 80.0},
    {"id": "order-3", "status": "open", "city": "York", "total": 45.25},
]


# ---- Part 2: start the app ----
# Check every setting at once, so a missing one gives one clear error now, not later.
check_settings(["AZURE_COSMOS_ENDPOINT", "AICOOKBOOK_DATABASE_NAME", "AZURE_KEYVAULT_URL"])
setup_logging("use-database-and-secrets-example")
start_request()
log = logging.getLogger("use_database_and_secrets")


# ---- Part 3: save and read records ----
log.info("1. Save 3 orders")
for order in ORDERS:
    save_record(CONTAINER, order)
print("Saved:", len(ORDERS), "orders")

log.info("2. Read one order back")
order = get_record(CONTAINER, "order-1")
print("order-1:", order)
print("order-999:", get_record(CONTAINER, "order-999"))


# ---- Part 4: find records ----
log.info("3. Find the open orders")
open_orders = find_records(CONTAINER, filters={"status": "open"})
print("Open orders:")
for open_order in open_orders:
    print(f"  {open_order['id']}  {open_order['city']}  {open_order['total']}")


# ---- Part 5: read a secret ----
log.info("4. Read a secret")
secret_value = get_secret(SECRET_NAME)
# Never print a real secret. We print only its length, to show that it was read.
print("Secret read. Its length is", len(secret_value), "characters.")
