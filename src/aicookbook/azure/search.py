"""aicookbook.azure.search: create an index, load documents and run hybrid search in Azure AI Search.

Needs the [data] extra:  pip install "aicookbook[data]"

Public functions:
    create_index(index_name, filter_fields=None, vector_size=1536)
    load_documents(index_name, documents)
    search(index_name, query, top=3, filters=None)

Hybrid search combines two searches in one query:
    - keyword search: finds chunks that contain the same words
    - vector search:  finds chunks with a similar meaning, even with other words

Every index has these fields:
    id              the chunk ID, for example "UW-004-0"
    source          the ID of the source document, for example "UW-004"
    content         the text of the chunk
    content_vector  the embedding of the content
    plus one text field for each name in filter_fields, for example "category"

Example:
    create_index("guidelines", filter_fields=["category"])
    load_documents("guidelines", [{"source": "UW-004", "content": "...", "category": "wildfire"}])
    results = search("guidelines", "house near forest fires", filters={"category": "wildfire"})
"""

import re

from aicookbook.azure.identity import get_credential
from aicookbook.azure.models import make_embeddings
from aicookbook.settings import _read_setting

# The Azure AI Search library comes with the [data] extra.
# If it is missing, we do not stop here: "import aicookbook.azure.search" must still work.
# Each public function gives a clear error with the install command instead.
try:
    from azure.core.exceptions import ResourceNotFoundError
    from azure.search.documents import SearchClient
    from azure.search.documents.indexes import SearchIndexClient
    from azure.search.documents.indexes.models import (
        HnswAlgorithmConfiguration,
        SearchableField,
        SearchField,
        SearchFieldDataType,
        SearchIndex,
        SimpleField,
        VectorSearch,
        VectorSearchProfile,
    )
    from azure.search.documents.models import VectorizedQuery
except ImportError:
    SearchClient = None
    SearchIndexClient = None


# ---- Part 1: fixed values ----

# Chunk size and overlap, in characters. 2,000 characters is about 400 words.
CHUNK_SIZE = 2000
CHUNK_OVERLAP = 200

# How many chunks to embed and upload in one request.
BATCH_SIZE = 100

# The vector part of hybrid search looks at this many nearest chunks.
# A small k (aikit used 3) can miss a good match before the two searches are combined.
VECTOR_NEIGHBOURS = 50

# Names of the fixed index fields.
ID_FIELD = "id"
SOURCE_FIELD = "source"
CONTENT_FIELD = "content"
VECTOR_FIELD = "content_vector"

# Index names: lowercase letters, digits and "-", 2 to 128 characters, no "-" at the start or end.
INDEX_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,126}[a-z0-9]$")

# Filter field names: a letter, then letters, digits or "_".
FIELD_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")

# Characters that are not allowed in a document key. We change them to "_".
NOT_ALLOWED_IN_KEY = re.compile(r"[^A-Za-z0-9_\-=]")

# One search client for each index, made once and reused.
# Each client keeps its own sign-in token, so reusing it saves a sign-in on every search.
_search_clients = {}


# ---- Part 2: small helpers ----

def _check_library_installed():
    if SearchClient is None:
        raise ImportError('aicookbook.azure.search needs extra libraries. Install them with: pip install "aicookbook[data]"')


def _check_index_name(index_name):
    if INDEX_NAME_PATTERN.match(index_name) is None:
        raise ValueError(
            f"Bad index name: {index_name!r}. Use 2 to 128 lowercase letters, digits and \"-\", "
            f"for example \"guidelines\"."
        )


def _get_search_client(index_name):
    """Return the search client for one index. Make it on the first call only."""
    if index_name not in _search_clients:
        _search_clients[index_name] = SearchClient(
            endpoint=_read_setting("AZURE_SEARCH_ENDPOINT"),
            index_name=index_name,
            credential=get_credential(),
        )
    return _search_clients[index_name]


def _split_into_chunks(text):
    """Split a text into chunks of at most CHUNK_SIZE characters.

    Each chunk starts CHUNK_OVERLAP characters before the end of the one before it,
    so a sentence at a cut is in both chunks. Where possible, a chunk ends at a
    paragraph ("\\n\\n") or a space, not in the middle of a word.
    """
    text = text.strip()
    chunks = []
    start = 0

    while start < len(text):
        end = start + CHUNK_SIZE

        # The rest of the text fits in one chunk.
        if end >= len(text):
            chunks.append(text[start:].strip())
            break

        # Look for a good cut in the second half of the chunk: a paragraph first, then a space.
        earliest_cut = start + CHUNK_SIZE // 2
        cut = text.rfind("\n\n", earliest_cut, end)
        if cut == -1:
            cut = text.rfind(" ", earliest_cut, end)
        # No good cut: cut at CHUNK_SIZE.
        if cut == -1:
            cut = end

        chunk = text[start:cut].strip()
        if chunk != "":
            chunks.append(chunk)

        # The next chunk starts a little before the cut (the overlap).
        start = cut - CHUNK_OVERLAP
        # Start the next chunk at the beginning of a word, if there is a space in the overlap.
        next_space = text.find(" ", start, cut)
        if next_space != -1:
            start = next_space + 1

    return chunks


def _make_key(source, chunk_number):
    """Make a chunk ID from the source, for example "docs/report.md", 0 -> "docs_report_md-0"."""
    safe_source = NOT_ALLOWED_IN_KEY.sub("_", source)
    return f"{safe_source}-{chunk_number}"


def _make_filter_text(filters):
    """Turn {"category": "wildfire"} into the OData filter text "category eq 'wildfire'".

    All filters must match ("and"). A "'" in a value is doubled, so a value cannot change the filter.
    """
    if filters is None or len(filters) == 0:
        return None

    parts = []
    for field_name, value in filters.items():
        if FIELD_NAME_PATTERN.match(field_name) is None:
            raise ValueError(f"Bad filter field name: {field_name!r}. Use letters, digits and \"_\".")
        if not isinstance(value, str):
            raise ValueError(f"The filter value for {field_name!r} must be text. You gave: {value!r}")
        safe_value = value.replace("'", "''")
        parts.append(f"{field_name} eq '{safe_value}'")

    return " and ".join(parts)


# ---- Part 3: create_index ----

def create_index(index_name, filter_fields=None, vector_size=1536):
    """Create a search index. Do nothing if an index with this name exists.

    filter_fields:  names of extra text fields to filter on, for example ["category"]
    vector_size:    the number of values in one embedding. It must match the embedding model
                    (1,536 for text-embedding-3-small, 3,072 for text-embedding-3-large).

    Needs the "Search Service Contributor" role on the search service.
    """
    _check_library_installed()
    _check_index_name(index_name)
    if filter_fields is None:
        filter_fields = []

    index_client = SearchIndexClient(endpoint=_read_setting("AZURE_SEARCH_ENDPOINT"), credential=get_credential())

    # Stop here if the index exists. We do not change an existing index.
    try:
        index_client.get_index(index_name)
        return
    except ResourceNotFoundError:
        pass

    # The four fixed fields.
    fields = [
        SimpleField(name=ID_FIELD, type=SearchFieldDataType.String, key=True),
        SimpleField(name=SOURCE_FIELD, type=SearchFieldDataType.String, filterable=True),
        SearchableField(name=CONTENT_FIELD, type=SearchFieldDataType.String),
        SearchField(
            name=VECTOR_FIELD,
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=vector_size,
            vector_search_profile_name="vector-profile",
        ),
    ]

    # One filterable text field for each filter field name.
    for field_name in filter_fields:
        if FIELD_NAME_PATTERN.match(field_name) is None:
            raise ValueError(f"Bad filter field name: {field_name!r}. Use letters, digits and \"_\".")
        fields.append(SimpleField(name=field_name, type=SearchFieldDataType.String, filterable=True))

    # Vector search settings: HNSW is the standard fast method to find the nearest vectors.
    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="vector-method")],
        profiles=[VectorSearchProfile(name="vector-profile", algorithm_configuration_name="vector-method")],
    )

    index = SearchIndex(name=index_name, fields=fields, vector_search=vector_search)
    index_client.create_index(index)


# ---- Part 4: load_documents ----

def load_documents(index_name, documents):
    """Split documents into chunks, make their vectors and load them into the index.

    documents: a list of dicts. Each has "source" and "content", plus any filter field
               values, for example {"source": "UW-004", "content": "...", "category": "wildfire"}.

    Returns the number of chunks loaded. Loading the same source again replaces its chunks
    with the same IDs. Needs the "Search Index Data Contributor" role.
    """
    _check_library_installed()
    _check_index_name(index_name)

    # Turn each document into chunks. Each chunk keeps the document's extra fields.
    chunks = []
    for document in documents:
        if "source" not in document or "content" not in document:
            raise ValueError(f"Each document needs \"source\" and \"content\". This one has: {list(document)}")

        chunk_texts = _split_into_chunks(document["content"])
        chunk_number = 0
        for chunk_text in chunk_texts:
            chunk = {
                ID_FIELD: _make_key(document["source"], chunk_number),
                SOURCE_FIELD: document["source"],
                CONTENT_FIELD: chunk_text,
            }
            for field_name, value in document.items():
                if field_name != "source" and field_name != "content":
                    chunk[field_name] = value
            chunks.append(chunk)
            chunk_number = chunk_number + 1

    # Nothing to load: do not call Azure.
    if len(chunks) == 0:
        return 0

    # Embed and upload the chunks in batches.
    search_client = _get_search_client(index_name)
    for batch_start in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[batch_start:batch_start + BATCH_SIZE]

        # Make one vector for each chunk in the batch, in the same order.
        texts = []
        for chunk in batch:
            texts.append(chunk[CONTENT_FIELD])
        vectors = make_embeddings(texts)

        # Put the vector in each chunk.
        for position in range(len(batch)):
            batch[position][VECTOR_FIELD] = vectors[position]

        # Upload, then check that every chunk succeeded.
        upload_results = search_client.upload_documents(documents=batch)
        failed_keys = []
        for upload_result in upload_results:
            if not upload_result.succeeded:
                failed_keys.append(upload_result.key)
        if len(failed_keys) > 0:
            raise RuntimeError(f"These chunks failed to load into {index_name!r}: {failed_keys}")

    return len(chunks)


# ---- Part 5: search ----

def search(index_name, query, top=3, filters=None):
    """Run a hybrid search and return the best `top` chunks, best first.

    filters: a dict of text values that must all match, for example {"category": "wildfire"}

    Returns a list of dicts: {"source": ..., "content": ..., "score": ...}
    Needs the "Search Index Data Reader" or "Search Index Data Contributor" role.
    """
    _check_library_installed()
    _check_index_name(index_name)
    if query is None or query.strip() == "":
        raise ValueError("search() needs a query. The query is empty.")
    if top < 1:
        raise ValueError(f"top must be 1 or more. You gave: {top}")

    filter_text = _make_filter_text(filters)

    # The meaning part: turn the question into a vector.
    # Ask for at least VECTOR_NEIGHBOURS neighbours, so a good match is not lost too early.
    query_vector = make_embeddings([query])[0]
    neighbours = max(VECTOR_NEIGHBOURS, top)
    vector_query = VectorizedQuery(vector=query_vector, k_nearest_neighbors=neighbours, fields=VECTOR_FIELD)

    # One query: search_text is the keyword part, vector_queries is the meaning part.
    search_client = _get_search_client(index_name)
    raw_results = search_client.search(
        search_text=query,
        vector_queries=[vector_query],
        select=[SOURCE_FIELD, CONTENT_FIELD],
        top=top,
        filter=filter_text,
    )

    # Turn the raw results into simple dicts.
    results = []
    for raw_result in raw_results:
        result = {
            "source": raw_result[SOURCE_FIELD],
            "content": raw_result[CONTENT_FIELD],
            "score": raw_result["@search.score"],
        }
        results.append(result)
    return results
