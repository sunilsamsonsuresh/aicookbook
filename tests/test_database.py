"""Tests for aicookbook.azure.database: save, read and find JSON records in Cosmos DB.

These tests make no Azure calls. A fake Cosmos DB keeps the records in a dict
and adds the same system fields as the real one (_rid, _self, _etag, _attachments, _ts).
"""

import pytest
from azure.cosmos.exceptions import CosmosResourceNotFoundError

from aicookbook.azure import database


# ---- Part 1: test setup ----

COSMOS_ENDPOINT = "https://example.documents.azure.com:443/"

# Every fake puts what it got in here. Each test starts with an empty dict.
calls = {}

# The fake database: (container, record id) -> record with system fields.
fake_records = {}

SYSTEM_FIELDS = {"_rid": "abc", "_self": "dbs/abc/", "_etag": '"0001"', "_attachments": "attachments/", "_ts": 1765843200}


@pytest.fixture(autouse=True)
def fake_azure(monkeypatch):
    calls.clear()
    calls["clients_made"] = 0
    fake_records.clear()
    monkeypatch.setenv("AZURE_COSMOS_ENDPOINT", COSMOS_ENDPOINT)
    monkeypatch.setenv("AICOOKBOOK_DATABASE_NAME", "aicookbook")
    monkeypatch.setattr(database, "get_credential", fake_get_credential)
    monkeypatch.setattr(database, "CosmosClient", FakeCosmosClient)
    # Start each test with no saved client.
    monkeypatch.setattr(database, "_cosmos_client", None)


def fake_get_credential():
    return "fake-credential"


def with_system_fields(record):
    stored = dict(record)
    stored.update(SYSTEM_FIELDS)
    return stored


# ---- Part 2: fake Cosmos DB ----

class FakeCosmosClient:
    def __init__(self, url, credential):
        calls["clients_made"] = calls["clients_made"] + 1
        calls["client"] = {"url": url, "credential": credential}

    def get_database_client(self, database):
        calls["database"] = database
        return FakeDatabase()


class FakeDatabase:
    def get_container_client(self, container):
        return FakeContainer(container)


class FakeContainer:
    def __init__(self, name):
        self.name = name

    def upsert_item(self, body):
        stored = with_system_fields(body)
        fake_records[(self.name, body["id"])] = stored
        return stored

    def read_item(self, item, partition_key):
        calls["partition_key"] = partition_key
        if (self.name, item) not in fake_records:
            raise CosmosResourceNotFoundError(status_code=404, message="Not found")
        return fake_records[(self.name, item)]

    def query_items(self, query, parameters, enable_cross_partition_query):
        calls["query"] = {"query": query, "parameters": parameters, "cross_partition": enable_cross_partition_query}
        # The fake does not run the query. It returns every record in the container.
        results = []
        for key, record in fake_records.items():
            if key[0] == self.name:
                results.append(record)
        return results


# ---- Part 3: save_record ----

def test_save_returns_the_record_without_system_fields():
    record = {"id": "order-42", "status": "open", "total": 120.5}

    saved = database.save_record("orders", record)

    assert saved == record
    assert fake_records[("orders", "order-42")]["status"] == "open"
    assert calls["client"] == {"url": COSMOS_ENDPOINT, "credential": "fake-credential"}
    assert calls["database"] == "aicookbook"


def test_save_without_an_id_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        database.save_record("orders", {"status": "open"})

    assert "id" in str(error.value)


def test_save_with_an_id_that_is_not_text_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        database.save_record("orders", {"id": 42})

    assert "id" in str(error.value)


# ---- Part 4: get_record ----

def test_get_returns_the_saved_record_without_system_fields():
    database.save_record("orders", {"id": "order-42", "status": "open"})

    record = database.get_record("orders", "order-42")

    assert record == {"id": "order-42", "status": "open"}


def test_get_uses_the_id_as_the_partition_key_by_default():
    database.save_record("orders", {"id": "order-42"})

    database.get_record("orders", "order-42")

    assert calls["partition_key"] == "order-42"


def test_get_with_another_partition_key():
    database.save_record("orders", {"id": "order-42", "customer": "customer-7"})

    database.get_record("orders", "order-42", partition_key="customer-7")

    assert calls["partition_key"] == "customer-7"


def test_get_a_missing_record_returns_none():
    assert database.get_record("orders", "order-999") is None


# ---- Part 5: find_records ----

def test_find_with_filters_uses_parameters_for_every_value():
    database.save_record("orders", {"id": "order-42", "status": "open", "city": "Leeds"})

    records = database.find_records("orders", filters={"status": "open", "city": "Leeds"}, top=10)

    request = calls["query"]
    assert request["query"] == "SELECT TOP @top * FROM c WHERE c.status = @value0 AND c.city = @value1"
    assert request["parameters"] == [
        {"name": "@top", "value": 10},
        {"name": "@value0", "value": "open"},
        {"name": "@value1", "value": "Leeds"},
    ]
    assert request["cross_partition"] is True
    assert records == [{"id": "order-42", "status": "open", "city": "Leeds"}]


def test_find_without_filters_returns_the_first_records():
    database.find_records("orders")

    assert calls["query"]["query"] == "SELECT TOP @top * FROM c"
    assert calls["query"]["parameters"] == [{"name": "@top", "value": 100}]


def test_a_value_cannot_change_the_query():
    database.find_records("orders", filters={"status": "open' OR 1=1 --"})

    assert "OR 1=1" not in calls["query"]["query"]
    assert calls["query"]["parameters"][1]["value"] == "open' OR 1=1 --"


def test_find_accepts_numbers_and_true_or_false():
    database.find_records("orders", filters={"total": 120.5, "paid": True})

    assert calls["query"]["parameters"][1]["value"] == 120.5
    assert calls["query"]["parameters"][2]["value"] is True


def test_bad_field_name_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        database.find_records("orders", filters={"status = 'x' OR c.id": "y"})

    assert "status = 'x' OR c.id" in str(error.value)


def test_top_below_1_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        database.find_records("orders", top=0)

    assert "top" in str(error.value)


# ---- Part 6: settings and the shared client ----

def test_missing_endpoint_gives_a_clear_error(monkeypatch):
    monkeypatch.delenv("AZURE_COSMOS_ENDPOINT")

    with pytest.raises(RuntimeError) as error:
        database.get_record("orders", "order-42")

    assert "AZURE_COSMOS_ENDPOINT" in str(error.value)


def test_the_client_is_made_once_and_reused():
    database.save_record("orders", {"id": "order-42"})
    database.get_record("orders", "order-42")
    database.find_records("orders")

    assert calls["clients_made"] == 1
