"""aicookbook.azure.audit: save audit records in Cosmos DB. A saved record is never changed.

Needs the [data] extra:  pip install "aicookbook[data]"

Public function:
    write_audit_record(action, decided_by, details, versions=None)

An audit record says who decided what, and when. Use one for each decision your app
makes or a person makes, so you can explain the decision later.

Each record has:
    id           a new random ID
    time_utc     the time, in UTC, for example "2026-12-16T10:30:01.123456+00:00"
    request_id   the request ID from aicookbook.logs, or None
    trace_id     the trace ID from aicookbook.tracing, or None outside a trace
    action       what was decided, for example "approve-refund"
    decided_by   "ai", or the name or ID of a person
    details      a dict with the facts of the decision
    versions     a dict with the model and prompt versions, for example {"model": "chat-2026-11"}

The records go in the container "audit-records" (partition key "/id") in the database
AICOOKBOOK_DATABASE_NAME. Make the container in Bicep.

Example:
    with trace_request("refund-check"):
        write_audit_record("approve-refund", "ai", {"order_id": "order-42"}, {"prompt": "refund-check-v3"})
"""

import uuid
from datetime import datetime, timezone

from aicookbook.azure.database import _get_container, _remove_system_fields
from aicookbook.logs import _get_request_id
from aicookbook.tracing import get_trace_id


# ---- Part 1: fixed values ----

AUDIT_CONTAINER = "audit-records"


# ---- Part 2: write_audit_record ----

def write_audit_record(action, decided_by, details, versions=None):
    """Save one audit record and return it (without the Cosmos DB system fields).

    The record is created, never replaced: create_item() fails if the ID exists.
    """
    if not isinstance(action, str) or action.strip() == "":
        raise ValueError(f"action must be text, for example \"approve-refund\". You gave: {action!r}")
    if not isinstance(decided_by, str) or decided_by.strip() == "":
        raise ValueError(f"decided_by must be \"ai\" or the name or ID of a person. You gave: {decided_by!r}")
    if not isinstance(details, dict):
        raise ValueError(f"details must be a dict, for example {{\"order_id\": \"order-42\"}}. You gave: {details!r}")
    if versions is None:
        versions = {}
    if not isinstance(versions, dict):
        raise ValueError(f"versions must be a dict, for example {{\"model\": \"chat-2026-11\"}}. You gave: {versions!r}")

    # aicookbook.logs uses "-" for "no request started". In a record, None is clearer.
    request_id = _get_request_id()
    if request_id == "-":
        request_id = None

    record = {
        "id": str(uuid.uuid4()),
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "request_id": request_id,
        "trace_id": get_trace_id(),
        "action": action,
        "decided_by": decided_by,
        "details": details,
        "versions": versions,
    }

    # create_item, not upsert_item: upsert would replace a record with the same ID.
    stored_record = _get_container(AUDIT_CONTAINER).create_item(body=record)
    return _remove_system_fields(stored_record)
