"""aicookbook.evaluation: run your app on test cases, measure how many answers match, and judge answers.

Public functions:
    run_evaluation(cases, run_one_case)
    judge_answers(results, checks=("relevance",), deployment=None, api=None)

A case is a dict with an input and the answer you expect, for example
{"input": "France", "expected": "Paris"}. run_one_case is your app: a function that
takes one input and returns one answer.

The match rate is the number of matched answers divided by the number of cases.
For example, 7 matches in 10 cases is 0.7.

How answers match:
    - Text: equal after ignoring capitals and extra spaces. "  Paris " matches "paris".
    - Anything else (numbers, dicts, lists): exactly equal. "42" does not match 42.
    - A case that raises an error does not match. The other cases still run.

Each case runs in its own trace, so in Phoenix you can open the trace of a case that failed.
A case can also have a "context": the source text the answer must come from.
It is kept in the result for the "groundedness" judge.

A judge is a model that reads an answer and gives a score: 1.0 (pass) or 0.0 (fail),
with a short explanation. Use it for answers that cannot be matched exactly.
The three checks:
    relevance      does the answer reply to the question?
    correctness    does the answer say the same as the expected answer?
    groundedness   does everything in the answer come from the case's "context"?
Each score is also saved on the case's trace in Phoenix (needs the [llmops] extra).

Example:
    from aicookbook.evaluation import run_evaluation

    cases = [{"input": "France", "expected": "Paris"}, {"input": "Japan", "expected": "Tokyo"}]
    result = run_evaluation(cases, my_app)
    print(result["match_rate"])

    scores = judge_answers(result["results"], checks=["relevance", "correctness"])
    print(scores[0]["score"], scores[0]["explanation"])
"""

import logging

from pydantic import BaseModel

from aicookbook.azure.models import get_structured_answer
from aicookbook.phoenix_client import _get_phoenix_client
from aicookbook.tracing import get_trace_id, trace_request


log = logging.getLogger(__name__)


# ---- Part 1: how answers match ----

def _clean_text(text):
    """Return the text in small letters, with one space between words and none at the ends."""
    words = text.split()
    joined = " ".join(words)
    return joined.lower()


def _answers_match(answer, expected):
    """Return True if the answer matches the expected answer."""
    if isinstance(answer, str) and isinstance(expected, str):
        return _clean_text(answer) == _clean_text(expected)
    return answer == expected


# ---- Part 2: check the cases ----

def _check_cases(cases, run_one_case):
    """Raise a clear error if the cases or run_one_case are wrong. Runs before the first case."""
    if not isinstance(cases, list) or len(cases) == 0:
        raise ValueError('cases must be a list with at least one case, for example [{"input": "France", "expected": "Paris"}].')
    if not callable(run_one_case):
        raise ValueError(f"run_one_case must be a function that takes one input and returns one answer. You gave: {run_one_case!r}")

    # Count from 1, so "case 2" is the second case in the list.
    case_number = 0
    for case in cases:
        case_number = case_number + 1
        if not isinstance(case, dict) or "input" not in case or "expected" not in case:
            raise ValueError(f'case {case_number} must be a dict with "input" and "expected". It is: {case!r}')


# ---- Part 3: run_evaluation ----

def run_evaluation(cases, run_one_case):
    """Run `run_one_case` on each case and return the match rate and one result for each case.

    Returns:
        {"match_rate": a number from 0.0 to 1.0,
         "results": [{"input", "expected", "answer", "matched", "error", "trace_id"}, ...]}
    """
    _check_cases(cases, run_one_case)

    results = []
    matched_count = 0

    for case in cases:
        answer = None
        error_text = None

        with trace_request("evaluation-case"):
            trace_id = get_trace_id()

            # We catch every kind of error on purpose: one failing case must not stop
            # the whole evaluation. The error is kept in the result, so you can see it.
            try:
                answer = run_one_case(case["input"])
            except Exception as error:
                error_text = f"{type(error).__name__}: {error}"
                log.warning("A case failed: %s", error_text)

        matched = False
        if error_text is None:
            matched = _answers_match(answer, case["expected"])
        if matched:
            matched_count = matched_count + 1

        result = {
            "input": case["input"],
            "expected": case["expected"],
            "answer": answer,
            "matched": matched,
            "error": error_text,
            "trace_id": trace_id,
        }
        # Keep the source text, so judge_answers() can check "groundedness".
        if "context" in case:
            result["context"] = case["context"]
        results.append(result)

    match_rate = matched_count / len(cases)
    log.info("Evaluation done: %d of %d cases matched (match rate %.2f)", matched_count, len(cases), match_rate)
    return {"match_rate": match_rate, "results": results}


# ---- Part 4: the judge's instructions ----

# One set of instructions for each check. The judge gives an explanation first and
# then passed (True or False): writing the reason first gives a better decision.
JUDGE_INSTRUCTIONS = {
    "relevance": (
        "You check answers from an AI app. Decide if the answer replies to the question. "
        "It passes if it is about what was asked, even if it is short. "
        "It fails if it is about something else, or does not answer. "
        "Do not judge if the facts are true. Give a one-sentence explanation, then passed."
    ),
    "correctness": (
        "You check answers from an AI app. Decide if the answer says the same as the expected answer. "
        "Other words and extra polite text are fine. "
        "It fails if a fact, a number or a name is different from the expected answer, or is missing. "
        "Give a one-sentence explanation, then passed."
    ),
    "groundedness": (
        "You check answers from an AI app. Decide if every fact in the answer comes from the source text. "
        "It fails if the answer adds a fact that is not in the source text, even if the fact is true. "
        "Give a one-sentence explanation, then passed."
    ),
}

KNOWN_CHECKS = list(JUDGE_INSTRUCTIONS)


class JudgeVerdict(BaseModel):
    """The judge's answer. The explanation comes first, so the model gives its reason before its decision."""

    explanation: str
    passed: bool


# ---- Part 5: judge_answers ----

def _check_judge_arguments(results, checks):
    """Raise a clear error before any model call if the results or the checks are wrong."""
    if not isinstance(results, list) or len(results) == 0:
        raise ValueError('results must be the "results" list from run_evaluation(), with at least one result.')

    if isinstance(checks, str) or not isinstance(checks, (list, tuple)) or len(checks) == 0:
        raise ValueError(f"checks must be a list of check names from {KNOWN_CHECKS}. You gave: {checks!r}")
    for check in checks:
        if check not in JUDGE_INSTRUCTIONS:
            raise ValueError(f"{check!r} is not a known check. Use one or more of {KNOWN_CHECKS}.")

    # Groundedness needs the source text of each case. Check every result before the first call.
    if "groundedness" in checks:
        result_number = 0
        for result in results:
            result_number = result_number + 1
            if not result.get("context"):
                raise ValueError(f'The "groundedness" check needs a "context" in each case: the source text the answer must come from. Result {result_number} has none.')


def _judge_question(result, check):
    """Return the text the judge reads: the question, the answer, and what this check compares with."""
    question = f"Question: {result['input']}\n"
    if check == "correctness":
        question = question + f"Expected answer: {result['expected']}\n"
    if check == "groundedness":
        question = question + f"Source text: {result['context']}\n"
    question = question + f"Answer to check: {result['answer']}"
    return question


def _save_score_in_phoenix(trace_id, check, score, explanation):
    """Save one judge score on the case's trace, so Phoenix shows it next to the steps."""
    label = "fail"
    if score == 1.0:
        label = "pass"

    # annotator_kind="LLM" tells Phoenix a model gave this score, not a person.
    client = _get_phoenix_client()
    client.traces.add_trace_annotation(
        trace_id=trace_id,
        annotation_name=check,
        annotator_kind="LLM",
        label=label,
        score=score,
        explanation=explanation,
    )


def judge_answers(results, checks=("relevance",), deployment=None, api=None):
    """Ask a judge model to score each answer, for each check. Returns one score for each result and check.

    results: the "results" list from run_evaluation().
    checks: one or more of "relevance", "correctness" and "groundedness".
    deployment, api: the judge model, the same as in get_structured_answer().
        Use a strong model as the judge. By default it is AICOOKBOOK_CHAT_DEPLOYMENT.

    Returns [{"input", "check", "score", "explanation", "trace_id"}, ...]. The score is 1.0 (pass) or 0.0 (fail).
    A case that raised an error scores 0.0 with no model call: there is no answer to judge.
    Each score is also saved on the case's trace in Phoenix, if the result has a trace_id.
    """
    _check_judge_arguments(results, checks)

    scores = []
    for result in results:
        for check in checks:
            if result.get("error"):
                score = 0.0
                explanation = f"The app raised an error, so there is no answer to judge. {result['error']}"
            else:
                verdict = get_structured_answer(
                    question=_judge_question(result, check),
                    answer_shape=JudgeVerdict,
                    instructions=JUDGE_INSTRUCTIONS[check],
                    deployment=deployment,
                    api=api,
                )
                score = 0.0
                if verdict.passed:
                    score = 1.0
                explanation = verdict.explanation

            trace_id = result.get("trace_id")
            if trace_id is not None:
                _save_score_in_phoenix(trace_id, check, score, explanation)

            scores.append({
                "input": result["input"],
                "check": check,
                "score": score,
                "explanation": explanation,
                "trace_id": trace_id,
            })

    passed_count = 0
    for one_score in scores:
        if one_score["score"] == 1.0:
            passed_count = passed_count + 1
    log.info("Judging done: %d of %d scores passed", passed_count, len(scores))
    return scores
