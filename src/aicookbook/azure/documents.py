"""aicookbook.azure.documents: read the text and fields of a PDF with Document Intelligence.

Needs the [data] extra:  pip install "aicookbook[data]"

Public function:
    read_document(file_path)   returns {"text": str, "fields": dict}

It uses the "prebuilt-layout" model with key-value pairs (ADR-012).
A key-value pair is a label and its value on the page, for example "Age: 24" -> {"Age": "24"}.
Your identity needs the "Cognitive Services User" role on the resource.

For fields that are not written as "label: value", send the text to
aicookbook.azure.models.get_structured_answer() with your own Pydantic shape.

Example:
    document = read_document("form.pdf")
    print(document["fields"]["Age"])   # 24
"""

import os
import threading

from aicookbook.azure.identity import get_credential
from aicookbook.settings import _read_setting

# The Document Intelligence library comes with the [data] extra.
# If it is missing, "import aicookbook.azure.documents" still works.
# read_document() gives a clear error with the install command instead.
try:
    from azure.ai.documentintelligence import DocumentIntelligenceClient
    from azure.ai.documentintelligence.models import DocumentAnalysisFeature
except ImportError:
    DocumentIntelligenceClient = None


# ---- Part 1: fixed values ----

# The model that reads text, tables and layout. Key-value pairs are an extra feature of it.
MODEL_ID = "prebuilt-layout"

# One client, made once and reused. It keeps its own sign-in token.
_document_client = None
_client_lock = threading.Lock()


# ---- Part 2: small helpers ----

def _get_document_client():
    """Return the Document Intelligence client. Make it on the first call only."""
    global _document_client

    with _client_lock:
        if _document_client is None:
            _document_client = DocumentIntelligenceClient(
                endpoint=_read_setting("AICOOKBOOK_DOCUMENTS_ENDPOINT"),
                credential=get_credential(),
            )
    return _document_client


def _make_fields(key_value_pairs):
    """Turn the key-value pairs into a dict, for example {"Age": "24"}.

    - A ":" at the end of a key is removed ("Age:" -> "Age").
    - An empty value becomes "".
    - A key found again gets a number, so no value is lost ("Name", "Name (2)").
    """
    fields = {}

    # The result has None, not an empty list, when the page has no pairs.
    if key_value_pairs is None:
        return fields

    for pair in key_value_pairs:
        key = pair.key.content.strip()
        key = key.rstrip(":").strip()

        value = ""
        if pair.value is not None:
            value = pair.value.content.strip()

        # Find a free name for a key that is already there.
        name = key
        count = 2
        while name in fields:
            name = f"{key} ({count})"
            count = count + 1

        fields[name] = value

    return fields


# ---- Part 3: read_document ----

def read_document(file_path):
    """Read a PDF (or an image, or an Office file) and return its text and the fields found.

    Returns {"text": "<all the text>", "fields": {"Age": "24", ...}}
    """
    if DocumentIntelligenceClient is None:
        raise ImportError('aicookbook.azure.documents needs extra libraries. Install them with: pip install "aicookbook[data]"')
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"No file at {file_path!r}")

    with open(file_path, "rb") as file:
        file_bytes = file.read()

    # Send the file. The service works in the background; .result() waits until it is done.
    poller = _get_document_client().begin_analyze_document(
        model_id=MODEL_ID,
        body=file_bytes,
        features=[DocumentAnalysisFeature.KEY_VALUE_PAIRS],
    )
    result = poller.result()

    document = {
        "text": result.content,
        "fields": _make_fields(result.key_value_pairs),
    }
    return document
