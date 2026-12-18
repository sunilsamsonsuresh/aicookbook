"""aicookbook.azure.database: save, read and find JSON records in Azure Cosmos DB.

Needs the [data] extra:  pip install "aicookbook[data]"

Public functions:
    save_record(container, record)                              creates or replaces a record
    get_record(container, record_id, partition_key=None)        one record, or None
    find_records(container, filters=None, top=100)              records where each field equals a value

A record is a dict with a text "id", for example {"id": "order-42", "status": "open"}.
The database (setting AICOOKBOOK_DATABASE_NAME) and its containers must already exist:
with Entra ID sign-in, Cosmos DB does not let code create them. Make them in Bicep.
Your identity needs the Cosmos DB data role "Cosmos DB Built-in Data Contributor".

Example:
    save_record("orders", {"id": "order-42", "status": "open"})
    order = get_record("orders", "order-42")
    open_orders = find_records("orders", filters={"status": "open"})
"""

import re
import threading

from aicookbook.azure.identity import get_credential
from aicookbook.settings import _read_setting

# The Cosmos DB library comes with the [data] extra.
# If it is missing, "import aicookbook.azure.database" still works.
# Each public function gives a clear error with the install command instead.
try:
    from azure.cosmos import CosmosClient
    from azure.cosmos.exceptions import CosmosResourceNotFoundError
except ImportError:
    CosmosClient = None


# ---- Part 1: fixed values ----

# Cosmos DB adds these fields to every record. We remove them, so a record
# comes back the same as it was saved.
SYSTEM_FIELDS = ["_rid", "_self", "_etag", "_attachments", "_ts"]

# Field names in filters: a letter, then letters, digits or "_".
# Field names cannot be query parameters, so we check them here.
FIELD_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")

# One client for the Cosmos DB account, made once and reused. It keeps its own sign-in token.
_cosmos_client = None
_client_lock = threading.Lock()


# ---- Part 2: small helpers ----

def _get_container(container):
    """Return the client for one container in the database."""
    global _cosmos_client

    if CosmosClient is None:
        raise ImportError('aicookbook.azure.database needs extra libraries. Install them with: pip install "aicookbook[data]"')

    with _client_lock:
        if _cosmos_client is None:
            _cosmos_client = CosmosClient(url=_read_setting("AZURE_COSMOS_ENDPOINT"), credential=get_credential())

    database_client = _cosmos_client.get_database_client(_read_setting("AICOOKBOOK_DATABASE_NAME"))
    return database_client.get_container_client(container)


def _remove_system_fields(stored_record):
    """Return a copy of the record without the Cosmos DB system fields."""
    record = {}
    for field_name, value in stored_record.items():
        if field_name not in SYSTEM_FIELDS:
            record[field_name] = value
    return record


# ---- Part 3: save and read one record ----

def save_record(container, record):
    """Save a record. If a record with the same id exists, replace it.

    Returns the saved record (without the Cosmos DB system fields).
    """
    if "id" not in record or not isinstance(record["id"], str) or record["id"] == "":
        raise ValueError(f'A record needs a text "id", for example {{"id": "order-42"}}. This one has: {record.get("id")!r}')

    stored_record = _get_container(container).upsert_item(body=record)
    return _remove_system_fields(stored_record)


def get_record(container, record_id, partition_key=None):
    """Return one record, or None if it does not exist.

    partition_key: the record's value for the container's partition key.
                   None means the partition key is the id (path "/id").
    """
    if partition_key is None:
        partition_key = record_id

    try:
        stored_record = _get_container(container).read_item(item=record_id, partition_key=partition_key)
    except CosmosResourceNotFoundError:
        return None

    return _remove_system_fields(stored_record)


# ---- Part 4: find records ----

def find_records(container, filters=None, top=100):
    """Return up to `top` records where each field equals its value in `filters`.

    filters: for example {"status": "open", "city": "Leeds"}. All must match.
             Values can be text, numbers or True/False.

    Every value goes into the query as a parameter, never as text,
    so a value cannot change the query.
    """
    if top < 1:
        raise ValueError(f"top must be 1 or more. You gave: {top}")
    if filters is None:
        filters = {}

    # Build the query, for example:
    #   SELECT TOP @top * FROM c WHERE c.status = @value0 AND c.city = @value1
    parameters = [{"name": "@top", "value": top}]
    conditions = []
    for field_name, value in filters.items():
        if FIELD_NAME_PATTERN.match(field_name) is None:
            raise ValueError(f"Bad field name: {field_name!r}. Use letters, digits and \"_\".")
        parameter_name = f"@value{len(conditions)}"
        conditions.append(f"c.{field_name} = {parameter_name}")
        parameters.append({"name": parameter_name, "value": value})

    query = "SELECT TOP @top * FROM c"
    if len(conditions) > 0:
        query = query + " WHERE " + " AND ".join(conditions)

    # Records can be in any partition, so the query must look in all of them.
    stored_records = _get_container(container).query_items(
        query=query,
        parameters=parameters,
        enable_cross_partition_query=True,
    )

    records = []
    for stored_record in stored_records:
        records.append(_remove_system_fields(stored_record))
    return records
