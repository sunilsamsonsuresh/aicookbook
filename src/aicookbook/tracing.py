"""aicookbook.tracing: send traces to Phoenix, group each request into one trace, and get its cost.

Public functions:
    setup_tracing(app_name)            call once, at the start of the app
    trace_request(name)                a "with" block: one trace for one request
    get_trace_id()                     the ID of the current trace, or None outside a trace
    get_trace_cost(trace_id, prices)   the tokens and the cost of one trace. Needs the [llmops] extra

A trace is the record of one request: every model call, search and agent step in it,
with the time each one took. Phoenix shows each trace as a tree of steps.

setup_tracing() turns on auto-tracing for every installed client:
openai (all OpenAI-compatible models), anthropic (Claude), and LangChain and LangGraph.
So model calls are traced with no extra code.

Settings (environment variables):
    PHOENIX_COLLECTOR_ENDPOINT   for example http://localhost:6006
    PHOENIX_API_KEY              only if your Phoenix has sign-in turned on. Never put it in a file

Example:
    from aicookbook.tracing import setup_tracing, trace_request, get_trace_id

    setup_tracing("my-agent-app")
    with trace_request("answer-question"):
        answer = get_structured_answer(...)   # joins this trace
        print(get_trace_id())                 # for example 0af7651916cd43dd8448eb211c80319c
"""

from opentelemetry import trace
from phoenix.otel import register

from aicookbook.logs import _get_request_id
from aicookbook.phoenix_client import _get_phoenix_client
from aicookbook.settings import _read_setting


# ---- Part 1: fixed values ----

# The name of our tracer. Phoenix shows it as the library that made the span.
TRACER_NAME = "aicookbook"

# Phoenix reads this attribute to choose how to show a span.
# "CHAIN" means "one step that holds other steps", which is what a request is.
SPAN_KIND_ATTRIBUTE = "openinference.span.kind"
SPAN_KIND_FOR_A_REQUEST = "CHAIN"

# The attribute that holds the request ID from aicookbook.logs.
# With it, you can go from a log line to its trace, and back.
REQUEST_ID_ATTRIBUTE = "aicookbook.request_id"

# The span attributes that hold the model name and the token counts of one model call.
MODEL_NAME_ATTRIBUTE = "llm.model_name"
INPUT_TOKENS_ATTRIBUTE = "llm.token_count.prompt"
OUTPUT_TOKENS_ATTRIBUTE = "llm.token_count.completion"

# The most spans get_trace_cost() reads for one trace. One request rarely has more than 100.
MAX_SPANS_IN_ONE_TRACE = 1000

# True after setup_tracing() has connected to Phoenix, so a second call does nothing.
_tracing_is_set_up = False

# The app name from setup_tracing(). It is the Phoenix project, so get_trace_cost() needs it.
_app_name = None


# ---- Part 2: connect to Phoenix ----

def setup_tracing(app_name):
    """Connect the app to Phoenix and turn on auto-tracing. Call it once, at the start of the app.

    app_name: the Phoenix project name, for example "my-agent-app". Traces are grouped by it.
    """
    global _tracing_is_set_up
    global _app_name

    if not isinstance(app_name, str) or app_name.strip() == "":
        raise ValueError(f"app_name must be a name, for example \"my-agent-app\". You gave: {app_name!r}")

    # A second call would add a second exporter, and every span would be sent twice.
    if _tracing_is_set_up:
        return

    # Check the setting first, so a missing setting gives our clear error message.
    _read_setting("PHOENIX_COLLECTOR_ENDPOINT")

    # register() reads PHOENIX_COLLECTOR_ENDPOINT and PHOENIX_API_KEY itself.
    # Do not pass the endpoint as an argument: it then sends to the wrong port (found in aikit).
    # batch=True sends spans in groups in the background, so the app does not wait.
    # auto_instrument=True turns on the tracer of every installed client.
    register(project_name=app_name, batch=True, auto_instrument=True)
    _tracing_is_set_up = True
    _app_name = app_name


# ---- Part 3: one trace for one request ----

def trace_request(name):
    """Start one trace for one request. Use it as a "with" block.

    Every model call, search and agent step inside the block joins this trace.
    The trace gets the request ID from aicookbook.logs (call start_request() first).
    If the code in the block raises an error, the trace records it.

    Example:
        with trace_request("answer-question"):
            ...
    """
    if not isinstance(name, str) or name.strip() == "":
        raise ValueError(f"name must be a name, for example \"answer-question\". You gave: {name!r}")

    attributes = {
        SPAN_KIND_ATTRIBUTE: SPAN_KIND_FOR_A_REQUEST,
        REQUEST_ID_ATTRIBUTE: _get_request_id(),
    }

    # start_as_current_span() gives a "with" block. Inside it, this span is the
    # "current" one, so every new span (for example a model call) becomes its child.
    tracer = trace.get_tracer(TRACER_NAME)
    return tracer.start_as_current_span(name, attributes=attributes)


def get_trace_id():
    """Return the ID of the current trace as 32 hex characters, or None outside a trace.

    Save it with an audit record or a feedback score, so you can find the trace in Phoenix later.
    """
    span_context = trace.get_current_span().get_span_context()

    # Outside a trace there is no span, and OpenTelemetry gives an "invalid" one.
    if not span_context.is_valid:
        return None

    # The trace ID is a number. Phoenix shows it as 32 hex characters, so we do the same.
    return format(span_context.trace_id, "032x")


# ---- Part 4: the cost of one trace ----

def _is_price(value):
    """Return True if value is a number of 0 or more. True and False are not prices."""
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    return value >= 0


def _check_prices(prices):
    """Raise a clear error if prices is not in the shape get_trace_cost() needs."""
    example = '{"gpt-5-mini": {"input_per_million": 0.25, "output_per_million": 2.00}}'

    if not isinstance(prices, dict):
        raise ValueError(f"prices must be a dict, for example {example}. You gave: {prices!r}")

    for model_name in prices:
        model_prices = prices[model_name]
        if not isinstance(model_prices, dict):
            raise ValueError(f"prices for {model_name!r} must be a dict, for example {example}. You gave: {model_prices!r}")
        for key in ["input_per_million", "output_per_million"]:
            if key not in model_prices or not _is_price(model_prices[key]):
                raise ValueError(f"prices for {model_name!r} need {key!r}: a number of 0 or more, in US dollars. For example {example}.")


def _has_tokens(span):
    """Return True if the span is a model call with token counts."""
    attributes = span.get("attributes") or {}
    return INPUT_TOKENS_ATTRIBUTE in attributes or OUTPUT_TOKENS_ATTRIBUTE in attributes


def _spans_to_count(spans):
    """Return the model-call spans to count, each model call once.

    The same model call can be on two spans. For example, LangChain records the call,
    and the openai tracer records it again as a child span, with the same tokens.
    So we skip a span with tokens if one of its children also has tokens,
    and count only the lowest one (the real call to the model).
    """
    # Find the IDs of the spans that have a child with tokens.
    parents_of_token_spans = set()
    for span in spans:
        if _has_tokens(span) and span.get("parent_id"):
            parents_of_token_spans.add(span["parent_id"])

    spans_to_count = []
    for span in spans:
        span_id = span["context"]["span_id"]
        if _has_tokens(span) and span_id not in parents_of_token_spans:
            spans_to_count.append(span)
    return spans_to_count


def get_trace_cost(trace_id, prices):
    """Return the tokens and the cost of one trace, from the model calls Phoenix recorded.

    trace_id: the ID from get_trace_id(), 32 hex characters.
    prices: your prices in US dollars for one million tokens, for each model name, for example
        {"gpt-5-mini": {"input_per_million": 0.25, "output_per_million": 2.00}}.
        Use the prices of your Azure agreement. aicookbook never guesses a price.

    Returns {"input_tokens", "output_tokens", "cost_usd", "models_without_price"}.
    A model with no price still counts in the tokens, but not in cost_usd.
    Its name is in models_without_price, so you can see the cost is not complete.

    Phoenix gets spans in the background. Call this a few seconds after the request ends.
    """
    _check_prices(prices)

    if _app_name is None:
        raise RuntimeError("Call setup_tracing(app_name) first. get_trace_cost() uses the app name to find the trace in Phoenix.")

    client = _get_phoenix_client()
    spans = client.spans.get_spans(project_identifier=_app_name, trace_ids=[trace_id], limit=MAX_SPANS_IN_ONE_TRACE)

    if len(spans) == 0:
        raise RuntimeError(f"Phoenix has no trace {trace_id} in project {_app_name!r}. Phoenix gets spans a few seconds late: wait, then try again.")

    input_tokens = 0
    output_tokens = 0
    cost_usd = 0.0
    models_without_price = []

    for span in _spans_to_count(spans):
        attributes = span["attributes"]
        model_name = attributes.get(MODEL_NAME_ATTRIBUTE, "unknown model")
        span_input_tokens = attributes.get(INPUT_TOKENS_ATTRIBUTE) or 0
        span_output_tokens = attributes.get(OUTPUT_TOKENS_ATTRIBUTE) or 0

        input_tokens = input_tokens + span_input_tokens
        output_tokens = output_tokens + span_output_tokens

        if model_name not in prices:
            if model_name not in models_without_price:
                models_without_price.append(model_name)
            continue

        # Prices are for one million tokens, so divide the tokens by one million.
        model_prices = prices[model_name]
        input_cost = span_input_tokens / 1_000_000 * model_prices["input_per_million"]
        output_cost = span_output_tokens / 1_000_000 * model_prices["output_per_million"]
        cost_usd = cost_usd + input_cost + output_cost

    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost_usd,
        "models_without_price": models_without_price,
    }
