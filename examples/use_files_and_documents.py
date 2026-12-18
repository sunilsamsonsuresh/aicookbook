"""Example: store a PDF in Blob Storage and read its text and fields with aicookbook.

What it shows:
    1. upload_file()    puts your PDF in a Blob Storage container
    2. download_file()  gets it back as a local copy
    3. read_document()  reads the text and the "label: value" fields of the copy

Before you run it:
    - Sign in to Azure:        az login
    - Install the extras:      pip install "aicookbook[data]"
    - Set the settings:
        export AZURE_STORAGE_ACCOUNT_URL="https://<name>.blob.core.windows.net"
        export AICOOKBOOK_DOCUMENTS_ENDPOINT="https://<resource>.cognitiveservices.azure.com/"
    - Make a container named "aicookbook-example" in the storage account.
    - Your identity needs these roles:
        "Storage Blob Data Contributor" on the storage account
        "Cognitive Services User" on the Foundry resource

Run it with any PDF, for example a form with "Name: Alex Lee" and "Age: 24":
    python examples/use_files_and_documents.py form.pdf
"""

import logging
import os
import sys

from aicookbook.azure.documents import read_document
from aicookbook.azure.storage import download_file, upload_file
from aicookbook.logs import setup_logging, start_request
from aicookbook.settings import check_settings


# ---- Part 1: the container and the PDF ----
CONTAINER = "aicookbook-example"

if len(sys.argv) != 2:
    sys.exit("Give the path of a PDF, for example: python examples/use_files_and_documents.py form.pdf")
pdf_path = sys.argv[1]


# ---- Part 2: start the app ----
# Check every setting at once, so a missing one gives one clear error now, not later.
check_settings(["AZURE_STORAGE_ACCOUNT_URL", "AICOOKBOOK_DOCUMENTS_ENDPOINT"])
setup_logging("use-files-and-documents-example")
start_request()
log = logging.getLogger("use_files_and_documents")


# ---- Part 3: store the PDF and get it back ----
log.info("1. Upload the PDF")
blob_name = upload_file(CONTAINER, pdf_path)
print("Uploaded as:", blob_name)

log.info("2. Download a copy")
copy_path = os.path.join("downloads", blob_name)
download_file(CONTAINER, blob_name, copy_path)
print("Downloaded to:", copy_path)


# ---- Part 4: read the text and the fields ----
log.info("3. Read the document")
document = read_document(copy_path)

print("\nFirst 200 characters of the text:")
print(document["text"][:200])

print("\nFields found:")
for name, value in document["fields"].items():
    print(f"  {name}: {value}")

# For fields that are not written as "label: value", send document["text"] to
# aicookbook.azure.models.get_structured_answer() with your own Pydantic shape.
