"""Tests for aicookbook.azure.documents: read text and fields from a PDF with Document Intelligence.

These tests make no Azure calls. A fake Document Intelligence client returns
a result with the same shape as the real one. It records what it got.
"""

from types import SimpleNamespace

import pytest
from azure.ai.documentintelligence.models import DocumentAnalysisFeature

from aicookbook.azure import documents


# ---- Part 1: test setup ----

DOCUMENTS_ENDPOINT = "https://example.cognitiveservices.azure.com/"

# Every fake puts what it got in here. Each test starts with an empty dict.
calls = {}


@pytest.fixture(autouse=True)
def fake_azure(monkeypatch):
    calls.clear()
    calls["clients_made"] = 0
    calls["key_value_pairs"] = []
    monkeypatch.setenv("AICOOKBOOK_DOCUMENTS_ENDPOINT", DOCUMENTS_ENDPOINT)
    monkeypatch.setattr(documents, "get_credential", fake_get_credential)
    monkeypatch.setattr(documents, "DocumentIntelligenceClient", FakeDocumentClient)
    # Start each test with no saved client.
    monkeypatch.setattr(documents, "_document_client", None)


def fake_get_credential():
    return "fake-credential"


def make_pair(key, value):
    """Make a key-value pair with the same shape as the real one. value=None means an empty value."""
    value_element = None
    if value is not None:
        value_element = SimpleNamespace(content=value)
    return SimpleNamespace(key=SimpleNamespace(content=key), value=value_element, confidence=0.9)


def make_pdf(tmp_path):
    file_path = tmp_path / "form.pdf"
    file_path.write_bytes(b"%PDF fake bytes")
    return str(file_path)


# ---- Part 2: fake Document Intelligence client ----

class FakeDocumentClient:
    def __init__(self, endpoint, credential):
        calls["clients_made"] = calls["clients_made"] + 1
        calls["client"] = {"endpoint": endpoint, "credential": credential}

    def begin_analyze_document(self, model_id, body, features):
        calls["analyze"] = {"model_id": model_id, "body": body, "features": features}
        # The real result has no key_value_pairs (None) when it finds none.
        pairs = calls["key_value_pairs"]
        if len(pairs) == 0:
            pairs = None
        result = SimpleNamespace(content="Name: Alex Lee\nAge: 24", key_value_pairs=pairs)
        return FakePoller(result)


class FakePoller:
    def __init__(self, result):
        self.saved_result = result

    def result(self):
        return self.saved_result


# ---- Part 3: read_document ----

def test_read_document_returns_text_and_fields(tmp_path):
    calls["key_value_pairs"] = [make_pair("Name", "Alex Lee"), make_pair("Age", "24")]

    document = documents.read_document(make_pdf(tmp_path))

    assert document == {"text": "Name: Alex Lee\nAge: 24", "fields": {"Name": "Alex Lee", "Age": "24"}}


def test_read_document_sends_the_file_to_prebuilt_layout_with_key_value_pairs(tmp_path):
    documents.read_document(make_pdf(tmp_path))

    request = calls["analyze"]
    assert request["model_id"] == "prebuilt-layout"
    assert request["body"] == b"%PDF fake bytes"
    assert request["features"] == [DocumentAnalysisFeature.KEY_VALUE_PAIRS]
    assert calls["client"] == {"endpoint": DOCUMENTS_ENDPOINT, "credential": "fake-credential"}


def test_a_colon_at_the_end_of_a_key_is_removed(tmp_path):
    calls["key_value_pairs"] = [make_pair("Age:", "24")]

    document = documents.read_document(make_pdf(tmp_path))

    assert document["fields"] == {"Age": "24"}


def test_a_key_with_an_empty_value_gives_empty_text(tmp_path):
    calls["key_value_pairs"] = [make_pair("Signature", None)]

    document = documents.read_document(make_pdf(tmp_path))

    assert document["fields"] == {"Signature": ""}


def test_a_key_found_twice_keeps_both_values(tmp_path):
    calls["key_value_pairs"] = [make_pair("Name", "Alex Lee"), make_pair("Name", "Sam Park")]

    document = documents.read_document(make_pdf(tmp_path))

    assert document["fields"] == {"Name": "Alex Lee", "Name (2)": "Sam Park"}


def test_a_document_with_no_fields_gives_an_empty_dict(tmp_path):
    document = documents.read_document(make_pdf(tmp_path))

    assert document["fields"] == {}


def test_missing_file_gives_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError) as error:
        documents.read_document(str(tmp_path / "missing.pdf"))

    assert "missing.pdf" in str(error.value)


def test_missing_endpoint_gives_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.delenv("AICOOKBOOK_DOCUMENTS_ENDPOINT")

    with pytest.raises(RuntimeError) as error:
        documents.read_document(make_pdf(tmp_path))

    assert "AICOOKBOOK_DOCUMENTS_ENDPOINT" in str(error.value)


def test_the_client_is_made_once_and_reused(tmp_path):
    documents.read_document(make_pdf(tmp_path))
    documents.read_document(make_pdf(tmp_path))

    assert calls["clients_made"] == 1
