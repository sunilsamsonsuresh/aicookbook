"""aicookbook.azure.storage: upload and download files in Azure Blob Storage.

Needs the [data] extra:  pip install "aicookbook[data]"

Public functions:
    upload_file(container, file_path, blob_name=None)   returns the blob name
    download_file(container, blob_name, file_path)      returns the local file path

A "container" is a folder in a storage account. A "blob" is one file in a container.
The container must already exist. Your identity needs the "Storage Blob Data Contributor" role.

Example:
    blob_name = upload_file("reports", "report.pdf")
    download_file("reports", blob_name, "downloads/report.pdf")
"""

import os
import re
import threading

from aicookbook.azure.identity import get_credential
from aicookbook.settings import _read_setting

# The Blob Storage library comes with the [data] extra.
# If it is missing, "import aicookbook.azure.storage" still works.
# Each public function gives a clear error with the install command instead.
try:
    from azure.storage.blob import BlobServiceClient
except ImportError:
    BlobServiceClient = None


# ---- Part 1: fixed values ----

# Container names: 3 to 63 lowercase letters, digits and "-". A letter or digit at the start and end.
CONTAINER_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")

# One client for the storage account, made once and reused.
# The client keeps its own sign-in token, so reusing it saves a sign-in on every call.
_blob_service_client = None
_client_lock = threading.Lock()


# ---- Part 2: small helpers ----

def _check_library_installed():
    if BlobServiceClient is None:
        raise ImportError('aicookbook.azure.storage needs extra libraries. Install them with: pip install "aicookbook[data]"')


def _check_container_name(container):
    # Two "-" in a row are not allowed either.
    if CONTAINER_NAME_PATTERN.match(container) is None or "--" in container:
        raise ValueError(
            f"Bad container name: {container!r}. Use 3 to 63 lowercase letters, digits and \"-\", "
            f"for example \"reports\"."
        )


def _get_blob_service_client():
    """Return the storage account client. Make it on the first call only."""
    global _blob_service_client

    with _client_lock:
        if _blob_service_client is None:
            _blob_service_client = BlobServiceClient(
                account_url=_read_setting("AZURE_STORAGE_ACCOUNT_URL"),
                credential=get_credential(),
            )
    return _blob_service_client


# ---- Part 3: upload and download ----

def upload_file(container, file_path, blob_name=None):
    """Upload a local file to a container. A blob with the same name is replaced.

    blob_name: the name in the container (default: the file name, for example "report.pdf").
               It can contain "/", for example "2026/december/report.pdf".

    Returns the blob name.
    """
    _check_library_installed()
    _check_container_name(container)
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"No file at {file_path!r}")

    if blob_name is None:
        blob_name = os.path.basename(file_path)

    blob_client = _get_blob_service_client().get_blob_client(container=container, blob=blob_name)

    # Send the file in parts as it is read, so a big file does not have to fit in memory.
    with open(file_path, "rb") as file:
        blob_client.upload_blob(file, overwrite=True)

    return blob_name


def download_file(container, blob_name, file_path):
    """Download a blob to a local file. Make the file's folder if it does not exist.

    Returns the local file path.
    """
    _check_library_installed()
    _check_container_name(container)

    blob_client = _get_blob_service_client().get_blob_client(container=container, blob=blob_name)
    data = blob_client.download_blob().readall()

    # Make the folder, for example "downloads/", if it is not there.
    folder = os.path.dirname(file_path)
    if folder != "":
        os.makedirs(folder, exist_ok=True)

    with open(file_path, "wb") as file:
        file.write(data)

    return file_path
