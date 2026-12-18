"""Tests for aicookbook.tracing: connect to Phoenix, group each request into one trace, and get its cost.

These tests make no network calls:
- A fake register() takes the place of Phoenix's register(). It only records its arguments.
- Real OpenTelemetry spans are kept in memory (InMemorySpanExporter), not sent anywhere.
- A fake Phoenix client gives back made-up spans for get_trace_cost().
"""

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from aicookbook import phoenix_client, tracing
from aicookbook.logs import start_request


# ---- Part 1: test setup ----

# OpenTelemetry lets an app set its tracer provider only once, so we set it once here,
# for all tests in this file. Finished spans go into this in-memory list.
finished_spans = InMemorySpanExporter()
test_tracer_provider = TracerProvider()
test_tracer_provider.add_span_processor(SimpleSpanProcessor(finished_spans))
trace.set_tracer_provider(test_tracer_provider)

# The fake register() puts its arguments in here. Each test starts with an empty list.
register_calls = []


def fake_register(**arguments):
    register_calls.append(arguments)
    return "fake-tracer-provider"


@pytest.fixture(autouse=True)
def fake_phoenix(monkeypatch):
    register_calls.clear()
    finished_spans.clear()
    monkeypatch.setattr(tracing, "register", fake_register)
    # Start each test as if setup_tracing() was never called.
    monkeypatch.setattr(tracing, "_tracing_is_set_up", False)
    monkeypatch.setattr(tracing, "_app_name", None)


# ---- Part 2: setup_tracing ----

def test_setup_without_the_phoenix_endpoint_gives_a_clear_error():
    with pytest.raises(RuntimeError) as error:
        tracing.setup_tracing("my-app")

    assert "PHOENIX_COLLECTOR_ENDPOINT" in str(error.value)
    assert register_calls == []


def test_setup_calls_register_without_the_endpoint(monkeypatch):
    # Phoenix reads the endpoint from the environment. Passing it as an argument
    # sends the traces to the wrong port (found in aikit).
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "http://localhost:6006")

    tracing.setup_tracing("my-app")

    assert register_calls == [{"project_name": "my-app", "batch": True, "auto_instrument": True}]
    # The app name is kept: get_trace_cost() uses it as the Phoenix project.
    assert tracing._app_name == "my-app"


def test_setup_twice_connects_only_once(monkeypatch):
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "http://localhost:6006")

    tracing.setup_tracing("my-app")
    tracing.setup_tracing("my-app")

    assert len(register_calls) == 1


def test_setup_with_an_empty_app_name_gives_a_clear_error(monkeypatch):
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "http://localhost:6006")

    with pytest.raises(ValueError) as error:
        tracing.setup_tracing("")

    assert "app_name" in str(error.value)
    assert register_calls == []


# ---- Part 3: trace_request and get_trace_id ----

def test_get_trace_id_is_none_outside_a_trace():
    assert tracing.get_trace_id() is None


def test_get_trace_id_inside_a_trace_is_32_hex_characters():
    with tracing.trace_request("answer-question"):
        trace_id = tracing.get_trace_id()

    assert len(trace_id) == 32
    assert int(trace_id, 16) > 0


def test_get_trace_id_is_none_again_after_the_trace():
    with tracing.trace_request("answer-question"):
        pass

    assert tracing.get_trace_id() is None


def test_a_model_call_inside_the_request_joins_the_same_trace():
    # Auto-tracing makes its own span around each model call. We copy that with a child span.
    tracer = trace.get_tracer("fake-model-tracer")

    with tracing.trace_request("answer-question"):
        request_trace_id = tracing.get_trace_id()
        with tracer.start_as_current_span("fake-model-call"):
            model_call_trace_id = tracing.get_trace_id()

    assert model_call_trace_id == request_trace_id


def test_two_requests_get_two_different_trace_ids():
    with tracing.trace_request("first-request"):
        first_trace_id = tracing.get_trace_id()
    with tracing.trace_request("second-request"):
        second_trace_id = tracing.get_trace_id()

    assert first_trace_id != second_trace_id


def test_the_trace_has_the_name_and_the_request_id():
    start_request("request-42")

    with tracing.trace_request("answer-question"):
        trace_id = tracing.get_trace_id()

    spans = finished_spans.get_finished_spans()
    assert len(spans) == 1
    assert spans[0].name == "answer-question"
    assert spans[0].attributes["aicookbook.request_id"] == "request-42"
    # Phoenix shows a "CHAIN" span as one step that holds other steps.
    assert spans[0].attributes["openinference.span.kind"] == "CHAIN"
    assert format(spans[0].context.trace_id, "032x") == trace_id


def test_trace_request_with_an_empty_name_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        tracing.trace_request("")

    assert "name" in str(error.value)


# ---- Part 4: get_trace_cost ----

TRACE_ID = "0af7651916cd43dd8448eb211c80319c"

# Made-up prices in US dollars for each million tokens.
PRICES = {
    "gpt-5-mini": {"input_per_million": 0.25, "output_per_million": 2.00},
    "claude-sonnet-5-5": {"input_per_million": 3.00, "output_per_million": 15.00},
}

# Every fake puts what it got in here.
cost_calls = {}


def make_span(span_id, parent_id, attributes):
    """Make one span dict, the same shape as the Phoenix client returns."""
    span = {
        "name": span_id,
        "context": {"trace_id": TRACE_ID, "span_id": span_id},
        "span_kind": "LLM",
        "start_time": "2026-12-17T10:00:00Z",
        "end_time": "2026-12-17T10:00:01Z",
        "status_code": "OK",
        "attributes": attributes,
    }
    if parent_id is not None:
        span["parent_id"] = parent_id
    return span


def model_call_attributes(model_name, input_tokens, output_tokens):
    return {
        "openinference.span.kind": "LLM",
        "llm.model_name": model_name,
        "llm.token_count.prompt": input_tokens,
        "llm.token_count.completion": output_tokens,
    }


# One request: an agent step (LangChain) that calls OpenAI, then a Claude call.
# LangChain and the OpenAI tracer both record the same OpenAI call, so its tokens
# are on two spans: the LangChain span and its child. They must be counted once.
TRACE_SPANS = [
    make_span("request", None, {"openinference.span.kind": "CHAIN"}),
    make_span("langchain-model", "request", model_call_attributes("gpt-5-mini", 1000, 200)),
    make_span("openai-call", "langchain-model", model_call_attributes("gpt-5-mini", 1000, 200)),
    make_span("tool", "request", {"openinference.span.kind": "TOOL"}),
    make_span("claude-call", "request", model_call_attributes("claude-sonnet-5-5", 200, 100)),
]


class FakeSpans:
    def get_spans(self, **arguments):
        cost_calls["get_spans"] = arguments
        return cost_calls["spans_to_return"]


class FakePhoenixClient:
    def __init__(self):
        self.spans = FakeSpans()


@pytest.fixture
def fake_phoenix_client(monkeypatch):
    cost_calls.clear()
    cost_calls["spans_to_return"] = TRACE_SPANS
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "http://localhost:6006")
    monkeypatch.setattr(phoenix_client, "Client", FakePhoenixClient)
    monkeypatch.setattr(phoenix_client, "_phoenix_client", None)
    monkeypatch.setattr(tracing, "_app_name", "my-app")


def test_get_trace_cost_adds_up_tokens_and_cost_for_two_models(fake_phoenix_client):
    result = tracing.get_trace_cost(TRACE_ID, PRICES)

    # Tokens: 1000 + 200 input, 200 + 100 output (the OpenAI call counted once).
    assert result["input_tokens"] == 1200
    assert result["output_tokens"] == 300
    # gpt-5-mini:        1000 / 1,000,000 x 0.25 + 200 / 1,000,000 x 2.00  = 0.00025 + 0.0004 = 0.00065
    # claude-sonnet-5-5:  200 / 1,000,000 x 3.00 + 100 / 1,000,000 x 15.00 = 0.0006  + 0.0015 = 0.0021
    assert result["cost_usd"] == pytest.approx(0.00275)
    assert result["models_without_price"] == []
    assert cost_calls["get_spans"]["project_identifier"] == "my-app"
    assert cost_calls["get_spans"]["trace_ids"] == [TRACE_ID]


def test_a_model_without_a_price_is_listed_and_its_tokens_still_count(fake_phoenix_client):
    prices_for_one_model = {"gpt-5-mini": PRICES["gpt-5-mini"]}

    result = tracing.get_trace_cost(TRACE_ID, prices_for_one_model)

    assert result["input_tokens"] == 1200
    assert result["output_tokens"] == 300
    # Only the gpt-5-mini cost: the Claude cost is not known.
    assert result["cost_usd"] == pytest.approx(0.00065)
    assert result["models_without_price"] == ["claude-sonnet-5-5"]


def test_a_trace_with_no_steps_gives_a_clear_error(fake_phoenix_client):
    cost_calls["spans_to_return"] = []

    with pytest.raises(RuntimeError) as error:
        tracing.get_trace_cost(TRACE_ID, PRICES)

    assert TRACE_ID in str(error.value)


def test_get_trace_cost_before_setup_tracing_gives_a_clear_error(fake_phoenix_client, monkeypatch):
    monkeypatch.setattr(tracing, "_app_name", None)

    with pytest.raises(RuntimeError) as error:
        tracing.get_trace_cost(TRACE_ID, PRICES)

    assert "setup_tracing" in str(error.value)


def test_bad_prices_give_a_clear_error(fake_phoenix_client):
    bad_price_lists = [
        "0.25",
        {"gpt-5-mini": 0.25},
        {"gpt-5-mini": {"input_per_million": 0.25}},
        {"gpt-5-mini": {"input_per_million": -1, "output_per_million": 2.0}},
    ]
    for bad_prices in bad_price_lists:
        with pytest.raises(ValueError) as error:
            tracing.get_trace_cost(TRACE_ID, bad_prices)

        assert "prices" in str(error.value)
