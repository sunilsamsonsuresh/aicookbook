"""aicookbook.feedback: save a user's thumbs up or thumbs down on a trace in Phoenix.

Public function:
    record_feedback(trace_id, score, comment="")

Why: the feedback sits on the same trace as the request. In Phoenix you can then open
every request that got a thumbs down and see each step of it.

Get the trace ID with aicookbook.tracing.get_trace_id() while the request runs,
and send it to the user's screen with the answer.

Settings (environment variables):
    PHOENIX_COLLECTOR_ENDPOINT   for example http://localhost:6006
    PHOENIX_API_KEY              only if your Phoenix has sign-in turned on. Never put it in a file

Needs the [llmops] extra: pip install "aicookbook[llmops]"

Example:
    from aicookbook.feedback import record_feedback

    record_feedback("0af7651916cd43dd8448eb211c80319c", 1, comment="Clear and quick.")
"""

import logging

from aicookbook.phoenix_client import _get_phoenix_client


log = logging.getLogger(__name__)


# ---- Part 1: fixed values ----

# The name Phoenix shows for this feedback.
FEEDBACK_NAME = "user_feedback"

# The label Phoenix shows for each score.
LABEL_FOR_SCORE = {1: "good", 0: "bad"}

HEX_CHARACTERS = "0123456789abcdef"


# ---- Part 2: checks ----

def _check_trace_id(trace_id):
    """Raise a clear error if trace_id is not 32 small hex characters, the shape get_trace_id() gives."""
    message = f'trace_id must be 32 small hex characters, as get_trace_id() gives, for example "0af7651916cd43dd8448eb211c80319c". You gave: {trace_id!r}'

    if not isinstance(trace_id, str) or len(trace_id) != 32:
        raise ValueError(message)
    for character in trace_id:
        if character not in HEX_CHARACTERS:
            raise ValueError(message)


def _check_score(score):
    """Raise a clear error if score is not 1 (thumbs up) or 0 (thumbs down)."""
    # True and False are numbers in Python (True == 1), so we refuse them by name.
    if isinstance(score, bool) or not isinstance(score, int) or score not in LABEL_FOR_SCORE:
        raise ValueError(f"score must be 1 (thumbs up) or 0 (thumbs down). You gave: {score!r}")


# ---- Part 3: record_feedback ----

def record_feedback(trace_id, score, comment=""):
    """Save a user's feedback on one trace in Phoenix.

    trace_id: the ID from get_trace_id(), 32 hex characters.
    score: 1 (thumbs up) or 0 (thumbs down).
    comment: what the user wrote. Optional.
    """
    _check_trace_id(trace_id)
    _check_score(score)

    # Phoenix shows an empty explanation as nothing, so we send None, not "".
    explanation = None
    if comment is not None and comment.strip() != "":
        explanation = comment

    client = _get_phoenix_client()

    # annotator_kind="HUMAN" tells Phoenix a person gave this score, not a model.
    client.traces.add_trace_annotation(
        trace_id=trace_id,
        annotation_name=FEEDBACK_NAME,
        annotator_kind="HUMAN",
        label=LABEL_FOR_SCORE[score],
        score=float(score),
        explanation=explanation,
    )
    log.info("Feedback saved on trace %s: %s", trace_id, LABEL_FOR_SCORE[score])
