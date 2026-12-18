"""Tests for aicookbook.azure.search: index, load and hybrid search in Azure AI Search.

These tests make no Azure calls. Fake search clients and a fake make_embeddings
stand in for the real ones. Each fake records what it got, so a test can check it.
The index definition and the vector query use the real library classes,
so the tests also check our argument names.
"""

from types import SimpleNamespace

import pytest
from azure.core.exceptions import ResourceNotFoundError

from aicookbook.azure import search


# ---- Part 1: test setup ----

SEARCH_ENDPOINT = "https://example.search.windows.net"

# Every fake puts what it got in here. Each test starts with an empty dict.
calls = {}

# Fake search results, as the real SearchClient.search() gives them.
FAKE_RESULTS = [
    {"source": "UW-004", "content": "High wildfire zone rules", "@search.score": 0.031},
    {"source": "UW-008", "content": "Flood zone rules", "@search.score": 0.016},
]


@pytest.fixture(autouse=True)
def fake_azure(monkeypatch):
    calls.clear()
    calls["created_search_clients"] = 0
    calls["uploads"] = []
    monkeypatch.setenv("AZURE_SEARCH_ENDPOINT", SEARCH_ENDPOINT)
    monkeypatch.setattr(search, "get_credential", fake_get_credential)
    monkeypatch.setattr(search, "make_embeddings", fake_make_embeddings)
    monkeypatch.setattr(search, "SearchIndexClient", FakeIndexClientWithNoIndex)
    monkeypatch.setattr(search, "SearchClient", FakeSearchClient)
    # Start each test with no saved search clients.
    monkeypatch.setattr(search, "_search_clients", {})


def fake_get_credential():
    return "fake-credential"


def fake_make_embeddings(texts):
    calls.setdefault("embedded_texts", [])
    vectors = []
    for text in texts:
        calls["embedded_texts"].append(text)
        vectors.append([0.1, 0.2])
    return vectors


# ---- Part 2: fake clients ----
# The real libraries need classes here: the code calls methods on the clients.

class FakeIndexClientWithNoIndex:
    def __init__(self, endpoint, credential):
        calls["index_client"] = {"endpoint": endpoint, "credential": credential}

    def get_index(self, name):
        raise ResourceNotFoundError("No index with this name")

    def create_index(self, index):
        calls["created_index"] = index


class FakeIndexClientWithAnIndex(FakeIndexClientWithNoIndex):
    def get_index(self, name):
        return SimpleNamespace(name=name)


class FakeSearchClient:
    def __init__(self, endpoint, index_name, credential):
        calls["created_search_clients"] = calls["created_search_clients"] + 1
        calls["search_client"] = {"endpoint": endpoint, "index_name": index_name, "credential": credential}

    def upload_documents(self, documents):
        calls["uploads"].append(documents)
        results = []
        for document in documents:
            results.append(SimpleNamespace(key=document["id"], succeeded=True))
        return results

    def search(self, search_text, vector_queries, select, top, filter):
        calls["search"] = {"search_text": search_text, "vector_queries": vector_queries, "select": select, "top": top, "filter": filter}
        return FAKE_RESULTS


class FakeSearchClientThatFails(FakeSearchClient):
    def upload_documents(self, documents):
        results = []
        for document in documents:
            results.append(SimpleNamespace(key=document["id"], succeeded=False))
        return results


# ---- Part 3: splitting text into chunks ----

def test_short_text_is_one_chunk():
    assert search._split_into_chunks("A short guideline.") == ["A short guideline."]


def test_empty_text_has_no_chunks():
    assert search._split_into_chunks("   \n  ") == []


def test_long_text_is_split_into_chunks_with_overlap():
    # 1,000 words of 5 characters, with spaces: about 6,000 characters.
    words = []
    for number in range(1000):
        words.append(f"w{number:04d}")
    text = " ".join(words)

    chunks = search._split_into_chunks(text)

    assert len(chunks) == 4
    for chunk in chunks:
        assert len(chunk) <= 2000
    # The last word of chunk 1 is also in chunk 2 (the overlap).
    last_word_of_first_chunk = chunks[0].split(" ")[-1]
    assert last_word_of_first_chunk in chunks[1]
    # Every word is in at least one chunk.
    all_chunks = " ".join(chunks)
    for word in words:
        assert word in all_chunks


def test_split_cuts_at_a_paragraph_when_it_can():
    first_paragraph = "a" * 1500
    second_paragraph = "b" * 1500
    text = first_paragraph + "\n\n" + second_paragraph

    chunks = search._split_into_chunks(text)

    assert chunks[0] == first_paragraph
    assert chunks[-1].endswith(second_paragraph)


def test_text_with_no_spaces_is_still_split():
    chunks = search._split_into_chunks("x" * 5000)

    assert len(chunks) == 3
    for chunk in chunks:
        assert len(chunk) <= 2000


# ---- Part 4: filters ----

def test_no_filters_gives_no_filter_text():
    assert search._make_filter_text(None) is None
    assert search._make_filter_text({}) is None


def test_one_filter():
    assert search._make_filter_text({"category": "wildfire"}) == "category eq 'wildfire'"


def test_two_filters_must_both_match():
    filter_text = search._make_filter_text({"category": "wildfire", "region": "west"})

    assert filter_text == "category eq 'wildfire' and region eq 'west'"


def test_a_quote_in_a_value_cannot_change_the_filter():
    filter_text = search._make_filter_text({"author": "O'Brien' or true or 'x"})

    assert filter_text == "author eq 'O''Brien'' or true or ''x'"


def test_bad_filter_field_name_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        search._make_filter_text({"category or true": "x"})

    assert "category or true" in str(error.value)


def test_filter_value_that_is_not_text_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        search._make_filter_text({"year": 2024})

    assert "year" in str(error.value)


# ---- Part 5: create_index ----

def test_create_index_makes_the_four_fields_and_filter_fields():
    search.create_index("guidelines", filter_fields=["category"])

    index = calls["created_index"]
    assert index.name == "guidelines"
    fields = {}
    for field in index.fields:
        fields[field.name] = field
    assert list(fields) == ["id", "source", "content", "content_vector", "category"]
    assert fields["id"].key is True
    assert fields["source"].filterable is True
    assert fields["content"].searchable is True
    assert fields["content_vector"].vector_search_dimensions == 1536
    assert fields["content_vector"].vector_search_profile_name == index.vector_search.profiles[0].name
    assert fields["category"].filterable is True
    assert calls["index_client"] == {"endpoint": SEARCH_ENDPOINT, "credential": "fake-credential"}


def test_create_index_with_another_vector_size():
    search.create_index("guidelines", vector_size=3072)

    vector_field = calls["created_index"].fields[3]
    assert vector_field.vector_search_dimensions == 3072


def test_create_index_does_nothing_if_the_index_exists(monkeypatch):
    monkeypatch.setattr(search, "SearchIndexClient", FakeIndexClientWithAnIndex)

    search.create_index("guidelines")

    assert "created_index" not in calls


def test_bad_index_name_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        search.create_index("My Guidelines")

    assert "My Guidelines" in str(error.value)


def test_missing_search_endpoint_gives_a_clear_error(monkeypatch):
    monkeypatch.delenv("AZURE_SEARCH_ENDPOINT")

    with pytest.raises(RuntimeError) as error:
        search.create_index("guidelines")

    assert "AZURE_SEARCH_ENDPOINT" in str(error.value)


# ---- Part 6: load_documents ----

def test_load_one_short_document():
    documents = [{"source": "UW-004", "content": "High wildfire zone rules", "category": "wildfire"}]

    loaded = search.load_documents("guidelines", documents)

    assert loaded == 1
    assert calls["uploads"] == [[
        {
            "id": "UW-004-0",
            "source": "UW-004",
            "content": "High wildfire zone rules",
            "content_vector": [0.1, 0.2],
            "category": "wildfire",
        }
    ]]
    assert calls["search_client"]["index_name"] == "guidelines"


def test_chunk_ids_only_use_allowed_characters():
    documents = [{"source": "docs/report v2.md", "content": "Text"}]

    search.load_documents("guidelines", documents)

    assert calls["uploads"][0][0]["id"] == "docs_report_v2_md-0"


def test_many_chunks_are_loaded_in_batches_of_100():
    documents = []
    for number in range(250):
        documents.append({"source": f"doc-{number}", "content": f"Text {number}"})

    loaded = search.load_documents("guidelines", documents)

    assert loaded == 250
    batch_sizes = []
    for batch in calls["uploads"]:
        batch_sizes.append(len(batch))
    assert batch_sizes == [100, 100, 50]


def test_failed_upload_gives_a_clear_error(monkeypatch):
    monkeypatch.setattr(search, "SearchClient", FakeSearchClientThatFails)

    with pytest.raises(RuntimeError) as error:
        search.load_documents("guidelines", [{"source": "UW-004", "content": "Text"}])

    assert "UW-004-0" in str(error.value)


def test_document_without_content_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        search.load_documents("guidelines", [{"source": "UW-004"}])

    assert "content" in str(error.value)


def test_load_no_documents_calls_nothing():
    assert search.load_documents("guidelines", []) == 0
    assert calls["uploads"] == []
    assert "embedded_texts" not in calls


# ---- Part 7: search ----

def test_search_runs_a_hybrid_query_with_k_50():
    results = search.search("guidelines", "house near forest fires", top=3, filters={"category": "wildfire"})

    request = calls["search"]
    assert request["search_text"] == "house near forest fires"
    assert request["top"] == 3
    assert request["select"] == ["source", "content"]
    assert request["filter"] == "category eq 'wildfire'"
    vector_query = request["vector_queries"][0]
    assert vector_query.vector == [0.1, 0.2]
    assert vector_query.k_nearest_neighbors == 50
    assert vector_query.fields == "content_vector"
    assert calls["embedded_texts"] == ["house near forest fires"]
    assert results == [
        {"source": "UW-004", "content": "High wildfire zone rules", "score": 0.031},
        {"source": "UW-008", "content": "Flood zone rules", "score": 0.016},
    ]


def test_search_with_top_above_50_asks_for_more_neighbours():
    search.search("guidelines", "question", top=80)

    assert calls["search"]["vector_queries"][0].k_nearest_neighbors == 80


def test_search_reuses_one_client_for_each_index():
    search.search("guidelines", "first question")
    search.search("guidelines", "second question")

    assert calls["created_search_clients"] == 1


def test_empty_query_gives_a_clear_error():
    with pytest.raises(ValueError):
        search.search("guidelines", "   ")


def test_top_below_1_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        search.search("guidelines", "question", top=0)

    assert "top" in str(error.value)
