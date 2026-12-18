"""Tests for aicookbook.azure.audit: save audit records that are never changed.

These tests make no Azure calls. A fake Cosmos DB container keeps the records in a dict.
It has create_item() but no upsert_item(), so a test fails if the code tries to replace a record.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from aicookbook import logs
from aicookbook.azure import audit


# ---- Part 1: test setup ----

# The fake container: record id -> record with system fields.
fake_records = {}

# Every fake puts what it got in here. Each test starts with an empty dict.
calls = {}

FAKE_TRACE_ID = "0af7651916cd43dd8448eb211c80319c"


@pytest.fixture(autouse=True)
def fake_azure(monkeypatch):
    fake_records.clear()
    calls.clear()
    calls["containers"] = []
    monkeypatch.setattr(audit, "_get_container", fake_get_container)
    monkeypatch.setattr(audit, "get_trace_id", fake_get_trace_id)
    # Start each test with no request ID ("-" means no request started).
    token = logs._current_request_id.set("-")
    yield
    logs._current_request_id.reset(token)


def fake_get_container(container):
    calls["containers"].append(container)
    return FakeContainer()


def fake_get_trace_id():
    return FAKE_TRACE_ID


def fake_get_trace_id_outside_a_trace():
    return None


class FakeContainer:
    def create_item(self, body):
        # Like Cosmos DB: create_item fails if the id exists.
        if body["id"] in fake_records:
            raise RuntimeError("A record with this id exists.")
        stored = dict(body)
        stored["_rid"] = "abc"
        stored["_etag"] = '"0001"'
        stored["_ts"] = 1765843200
        fake_records[body["id"]] = stored
        return stored


# ---- Part 2: write_audit_record ----

def test_the_record_has_every_field_and_is_saved_in_audit_records():
    logs.start_request("request-42")

    record = audit.write_audit_record(
        action="approve-refund",
        decided_by="ai",
        details={"order_id": "order-42", "amount": 120.5},
        versions={"model": "chat-2026-11", "prompt": "refund-check-v3"},
    )

    assert calls["containers"] == ["audit-records"]
    assert record["action"] == "approve-refund"
    assert record["decided_by"] == "ai"
    assert record["details"] == {"order_id": "order-42", "amount": 120.5}
    assert record["versions"] == {"model": "chat-2026-11", "prompt": "refund-check-v3"}
    assert record["request_id"] == "request-42"
    assert record["trace_id"] == FAKE_TRACE_ID
    # The saved record is the same as the returned one, plus the Cosmos DB system fields.
    assert fake_records[record["id"]]["action"] == "approve-refund"
    assert "_rid" not in record


def test_each_record_gets_a_new_random_id():
    first = audit.write_audit_record("approve-refund", "ai", {"order_id": "order-42"})
    second = audit.write_audit_record("approve-refund", "ai", {"order_id": "order-42"})

    assert first["id"] != second["id"]
    # uuid.UUID() raises an error if the id is not a valid random ID.
    uuid.UUID(first["id"])
    assert len(fake_records) == 2


def test_the_time_is_now_in_utc():
    before = datetime.now(timezone.utc)

    record = audit.write_audit_record("approve-refund", "ai", {})

    saved_time = datetime.fromisoformat(record["time_utc"])
    assert saved_time.utcoffset() == timedelta(0)
    assert before <= saved_time <= datetime.now(timezone.utc)


def test_a_person_can_be_the_one_who_decided():
    record = audit.write_audit_record("reject-refund", "reviewer-7", {"reason": "no receipt"})

    assert record["decided_by"] == "reviewer-7"


def test_versions_default_to_an_empty_dict():
    record = audit.write_audit_record("approve-refund", "ai", {})

    assert record["versions"] == {}


def test_request_id_and_trace_id_are_none_when_there_is_none(monkeypatch):
    monkeypatch.setattr(audit, "get_trace_id", fake_get_trace_id_outside_a_trace)

    record = audit.write_audit_record("approve-refund", "ai", {})

    assert record["request_id"] is None
    assert record["trace_id"] is None


def test_an_empty_action_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        audit.write_audit_record("", "ai", {})

    assert "action" in str(error.value)
    assert fake_records == {}


def test_an_empty_decided_by_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        audit.write_audit_record("approve-refund", "", {})

    assert "decided_by" in str(error.value)
    assert fake_records == {}


def test_details_that_are_not_a_dict_give_a_clear_error():
    with pytest.raises(ValueError) as error:
        audit.write_audit_record("approve-refund", "ai", "approved")

    assert "details" in str(error.value)
    assert fake_records == {}
