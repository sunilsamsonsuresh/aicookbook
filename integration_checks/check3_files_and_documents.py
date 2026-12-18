"""integration_checks/check3_files_and_documents.py: the real check of aicookbook.azure.storage and .documents.

It uses a one-page made-up form (sample_data/repair_request_form.pdf) and checks:
    1. upload_file() puts the PDF in Blob Storage
    2. download_file() gets back the same bytes
    3. a file that is not there gives an error
    4. read_document() finds the field "Age: 24" and the text "Leaking kitchen tap"

Before you run it:
    - Deploy the test resources (see azure_resources/README.md) and wait 10 minutes for the roles.
    - Start Phoenix in Docker. If it has sign-in turned on, set PHOENIX_API_KEY
      from the Keychain. Never put the key in a file.
    - Install the extras:  pip install "aicookbook[data]"
    - Set the settings from the deploy outputs:
        export AZURE_STORAGE_ACCOUNT_URL="https://<name>.blob.core.windows.net/"
        export AICOOKBOOK_DOCUMENTS_ENDPOINT="https://<name>.cognitiveservices.azure.com/"
        export PHOENIX_COLLECTOR_ENDPOINT="http://localhost:6006"

Cost: one page in Document Intelligence and a few storage calls, less than 1 cent.

Run it (from the aicookbook-sdk folder):
    python integration_checks/check3_files_and_documents.py
"""

import os
import sys
import tempfile

from aicookbook.azure.documents import read_document
from aicookbook.azure.storage import download_file, upload_file
from aicookbook.logs import setup_logging, start_request
from aicookbook.settings import check_settings
from aicookbook.tracing import setup_tracing

from check_report import print_report, run_check


# ---- Part 1: settings and fixed values ----

check_settings(["AZURE_STORAGE_ACCOUNT_URL", "AICOOKBOOK_DOCUMENTS_ENDPOINT", "PHOENIX_COLLECTOR_ENDPOINT"])

# The container the Bicep makes.
CONTAINER = "aicookbook-example"
BLOB_NAME = "checks/repair_request_form.pdf"

FORM_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_data", "repair_request_form.pdf")

# The downloaded file goes in a new temporary folder, not in the repo.
DOWNLOAD_FOLDER = tempfile.mkdtemp(prefix="aicookbook-check-")


# ---- Part 2: the checks ----

def check_upload():
    blob_name = upload_file(CONTAINER, FORM_FILE, blob_name=BLOB_NAME)
    if blob_name != BLOB_NAME:
        raise RuntimeError(f"Expected the blob name {BLOB_NAME!r}. Got {blob_name!r}.")
    return f"uploaded as {blob_name}"


def check_download():
    local_path = download_file(CONTAINER, BLOB_NAME, os.path.join(DOWNLOAD_FOLDER, "form.pdf"))
    with open(FORM_FILE, "rb") as original_file:
        original_bytes = original_file.read()
    with open(local_path, "rb") as downloaded_file:
        downloaded_bytes = downloaded_file.read()
    if downloaded_bytes != original_bytes:
        raise RuntimeError("The downloaded file is not the same as the uploaded file.")
    return f"{len(downloaded_bytes)} bytes, the same as uploaded"


def check_missing_file():
    try:
        download_file(CONTAINER, "checks/no-such-file.pdf", os.path.join(DOWNLOAD_FOLDER, "missing.pdf"))
    except Exception as error:
        return f"error as expected: {type(error).__name__}"
    raise RuntimeError("A file that is not there gave no error.")


def check_read_document():
    document = read_document(FORM_FILE)
    fields = document["fields"]
    if fields.get("Age") != "24":
        raise RuntimeError(f"Expected the field Age = 24. Fields found: {fields}")
    if "Leaking kitchen tap" not in document["text"]:
        raise RuntimeError(f"The text is missing 'Leaking kitchen tap'. Text: {document['text']!r}")
    return f"fields: {fields}"


# ---- Part 3: run the checks ----

setup_logging("aicookbook-check-files-and-documents", level="WARNING")
setup_tracing("aicookbook-check-files-and-documents")
start_request()

run_check("upload a file", check_upload)
run_check("download the same file", check_download)
run_check("a missing file gives an error", check_missing_file)
run_check("read the PDF form", check_read_document)

failed_count = print_report()
if failed_count > 0:
    sys.exit(1)
