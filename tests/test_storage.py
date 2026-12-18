"""Tests for aicookbook.azure.storage: upload and download files in Blob Storage.

These tests make no Azure calls. A fake Blob Storage keeps the files in a dict.
Real files go in pytest's tmp_path folder, which is deleted after the tests.
"""

import pytest

from aicookbook.azure import storage


# ---- Part 1: test setup ----

ACCOUNT_URL = "https://example.blob.core.windows.net"

# Every fake puts what it got in here. Each test starts with an empty dict.
calls = {}

# The fake Blob Storage: (container, blob name) -> file bytes.
fake_blobs = {}


@pytest.fixture(autouse=True)
def fake_azure(monkeypatch):
    calls.clear()
    calls["clients_made"] = 0
    fake_blobs.clear()
    monkeypatch.setenv("AZURE_STORAGE_ACCOUNT_URL", ACCOUNT_URL)
    monkeypatch.setattr(storage, "get_credential", fake_get_credential)
    monkeypatch.setattr(storage, "BlobServiceClient", FakeBlobServiceClient)
    # Start each test with no saved client.
    monkeypatch.setattr(storage, "_blob_service_client", None)


def fake_get_credential():
    return "fake-credential"


# ---- Part 2: fake Blob Storage ----

class FakeBlobServiceClient:
    def __init__(self, account_url, credential):
        calls["clients_made"] = calls["clients_made"] + 1
        calls["client"] = {"account_url": account_url, "credential": credential}

    def get_blob_client(self, container, blob):
        return FakeBlobClient(container, blob)


class FakeBlobClient:
    def __init__(self, container, blob):
        self.container = container
        self.blob = blob

    def upload_blob(self, data, overwrite):
        calls["overwrite"] = overwrite
        fake_blobs[(self.container, self.blob)] = data.read()

    def download_blob(self):
        data = fake_blobs[(self.container, self.blob)]
        return FakeDownload(data)


class FakeDownload:
    def __init__(self, data):
        self.data = data

    def readall(self):
        return self.data


# ---- Part 3: upload_file ----

def test_upload_uses_the_file_name_as_the_blob_name(tmp_path):
    file_path = tmp_path / "report.pdf"
    file_path.write_bytes(b"PDF bytes")

    blob_name = storage.upload_file("reports", str(file_path))

    assert blob_name == "report.pdf"
    assert fake_blobs[("reports", "report.pdf")] == b"PDF bytes"
    assert calls["overwrite"] is True
    assert calls["client"] == {"account_url": ACCOUNT_URL, "credential": "fake-credential"}


def test_upload_with_another_blob_name(tmp_path):
    file_path = tmp_path / "report.pdf"
    file_path.write_bytes(b"PDF bytes")

    blob_name = storage.upload_file("reports", str(file_path), blob_name="2026/december/report.pdf")

    assert blob_name == "2026/december/report.pdf"
    assert ("reports", "2026/december/report.pdf") in fake_blobs


def test_upload_a_missing_file_gives_a_clear_error(tmp_path):
    missing_file = tmp_path / "missing.pdf"

    with pytest.raises(FileNotFoundError) as error:
        storage.upload_file("reports", str(missing_file))

    assert "missing.pdf" in str(error.value)


def test_bad_container_name_gives_a_clear_error(tmp_path):
    file_path = tmp_path / "report.pdf"
    file_path.write_bytes(b"PDF bytes")

    with pytest.raises(ValueError) as error:
        storage.upload_file("My_Reports", str(file_path))

    assert "My_Reports" in str(error.value)


def test_missing_account_url_gives_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.delenv("AZURE_STORAGE_ACCOUNT_URL")
    file_path = tmp_path / "report.pdf"
    file_path.write_bytes(b"PDF bytes")

    with pytest.raises(RuntimeError) as error:
        storage.upload_file("reports", str(file_path))

    assert "AZURE_STORAGE_ACCOUNT_URL" in str(error.value)


# ---- Part 4: download_file ----

def test_download_writes_the_blob_to_a_local_file(tmp_path):
    fake_blobs[("reports", "report.pdf")] = b"PDF bytes"
    file_path = tmp_path / "downloads" / "report.pdf"

    returned_path = storage.download_file("reports", "report.pdf", str(file_path))

    assert returned_path == str(file_path)
    assert file_path.read_bytes() == b"PDF bytes"


def test_upload_then_download_gives_the_same_bytes(tmp_path):
    original = tmp_path / "original.bin"
    original.write_bytes(bytes(range(256)))
    copy = tmp_path / "copy.bin"

    blob_name = storage.upload_file("files", str(original))
    storage.download_file("files", blob_name, str(copy))

    assert copy.read_bytes() == original.read_bytes()


def test_the_client_is_made_once_and_reused(tmp_path):
    file_path = tmp_path / "report.pdf"
    file_path.write_bytes(b"PDF bytes")

    storage.upload_file("reports", str(file_path))
    storage.download_file("reports", "report.pdf", str(tmp_path / "copy.pdf"))

    assert calls["clients_made"] == 1
