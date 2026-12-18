"""Tests for aicookbook.feedback: save a user's feedback on a trace in Phoenix.

These tests make no network calls. A fake Phoenix client records what it gets.
"""

import pytest

from aicookbook import feedback, phoenix_client


# ---- Part 1: test setup ----

TRACE_ID = "0af7651916cd43dd8448eb211c80319c"

# Every fake puts what it got in here. Each test starts with an empty dict.
calls = {}


class FakeTraces:
    def add_trace_annotation(self, **arguments):
        calls["annotations"].append(arguments)


class FakePhoenixClient:
    def __init__(self):
        self.traces = FakeTraces()


@pytest.fixture(autouse=True)
def fake_phoenix(monkeypatch):
    calls.clear()
    calls["annotations"] = []
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "http://localhost:6006")
    monkeypatch.setattr(phoenix_client, "Client", FakePhoenixClient)
    monkeypatch.setattr(phoenix_client, "_phoenix_client", None)


# ---- Part 2: record_feedback ----

def test_good_feedback_is_saved_on_the_trace():
    feedback.record_feedback(TRACE_ID, 1, comment="Clear and quick.")

    assert calls["annotations"] == [{
        "trace_id": TRACE_ID,
        "annotation_name": "user_feedback",
        "annotator_kind": "HUMAN",
        "label": "good",
        "score": 1.0,
        "explanation": "Clear and quick.",
    }]


def test_bad_feedback_without_a_comment():
    feedback.record_feedback(TRACE_ID, 0)

    annotation = calls["annotations"][0]
    assert annotation["label"] == "bad"
    assert annotation["score"] == 0.0
    assert annotation["explanation"] is None


def test_a_score_that_is_not_0_or_1_gives_a_clear_error():
    for bad_score in [2, -1, 0.5, "1", True]:
        with pytest.raises(ValueError) as error:
            feedback.record_feedback(TRACE_ID, bad_score)

        assert "score" in str(error.value)
    assert calls["annotations"] == []


def test_a_bad_trace_id_gives_a_clear_error():
    for bad_trace_id in [None, "", "abc", TRACE_ID.upper(), TRACE_ID + "0"]:
        with pytest.raises(ValueError) as error:
            feedback.record_feedback(bad_trace_id, 1)

        assert "trace_id" in str(error.value)
    assert calls["annotations"] == []


def test_without_the_library_gives_the_install_command(monkeypatch):
    monkeypatch.setattr(phoenix_client, "Client", None)

    with pytest.raises(ImportError) as error:
        feedback.record_feedback(TRACE_ID, 1)

    assert 'pip install "aicookbook[llmops]"' in str(error.value)
