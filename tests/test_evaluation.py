"""Tests for aicookbook.evaluation: run the app on test cases, measure the match rate, and judge answers.

These tests make no network calls. The "app" is a small function in this file,
and a fake trace_request() gives each case a made-up trace ID.
The judge tests use a fake get_structured_answer() (the model) and a fake Phoenix client.
"""

import pytest

from aicookbook import evaluation, phoenix_client


# ---- Part 1: test setup ----

# Each case asks for the capital city of a country.
CAPITALS = {
    "France": "Paris",
    "Japan": "Tokyo",
    "Kenya": "Nairobi",
    "Peru": "Lima",
    "Canada": "Ottawa",
    "Egypt": "Cairo",
    "Norway": "Oslo",
    "Chile": "Santiago",
    "India": "New Delhi",
    "Spain": "Madrid",
}

# The fake app knows 7 of the 10 capitals. For the other 3 it gives a wrong answer.
FAKE_APP_ANSWERS = {
    "France": "Paris",
    "Japan": "Tokyo",
    "Kenya": "Nairobi",
    "Peru": "Lima",
    "Canada": "Toronto",
    "Egypt": "Cairo",
    "Norway": "Oslo",
    "Chile": "Valparaiso",
    "India": "Mumbai",
    "Spain": "Madrid",
}

# Every fake puts what it got in here. Each test starts with an empty dict.
calls = {}


class FakeTrace:
    """Takes the place of trace_request(): a "with" block that starts a new made-up trace."""

    def __init__(self, name):
        calls["trace_names"].append(name)

    def __enter__(self):
        calls["trace_number"] = calls["trace_number"] + 1
        return self

    def __exit__(self, error_type, error, error_traceback):
        # Returning False lets an error in the block go on as normal.
        return False


def fake_get_trace_id():
    return f"trace-{calls['trace_number']}"


@pytest.fixture(autouse=True)
def fake_tracing(monkeypatch):
    calls.clear()
    calls["trace_names"] = []
    calls["trace_number"] = 0
    calls["inputs"] = []
    monkeypatch.setattr(evaluation, "trace_request", FakeTrace)
    monkeypatch.setattr(evaluation, "get_trace_id", fake_get_trace_id)


def make_capital_cases():
    cases = []
    for country, capital in CAPITALS.items():
        cases.append({"input": country, "expected": capital})
    return cases


def fake_app(country):
    calls["inputs"].append(country)
    return FAKE_APP_ANSWERS[country]


def fake_app_that_fails_for_peru(country):
    if country == "Peru":
        raise TimeoutError("The model did not answer in 60 seconds.")
    return FAKE_APP_ANSWERS[country]


def fake_app_that_echoes(answer):
    return answer


# ---- Part 2: run_evaluation ----

def test_10_cases_with_7_right_give_a_match_rate_of_0_7():
    result = evaluation.run_evaluation(make_capital_cases(), fake_app)

    assert result["match_rate"] == 0.7
    assert len(result["results"]) == 10


def test_each_result_shows_the_input_the_answer_and_if_it_matched():
    result = evaluation.run_evaluation(make_capital_cases(), fake_app)

    first = result["results"][0]
    assert first == {
        "input": "France",
        "expected": "Paris",
        "answer": "Paris",
        "matched": True,
        "error": None,
        "trace_id": "trace-1",
    }
    canada = result["results"][4]
    assert canada["answer"] == "Toronto"
    assert canada["matched"] is False


def test_the_app_gets_each_input_once_in_order():
    evaluation.run_evaluation(make_capital_cases(), fake_app)

    assert calls["inputs"] == list(CAPITALS.keys())


def test_each_case_runs_in_its_own_trace():
    result = evaluation.run_evaluation(make_capital_cases(), fake_app)

    assert calls["trace_names"] == ["evaluation-case"] * 10
    assert result["results"][0]["trace_id"] == "trace-1"
    assert result["results"][9]["trace_id"] == "trace-10"


def test_text_answers_match_when_only_capitals_and_spaces_differ():
    cases = [
        {"input": "  Paris ", "expected": "paris"},
        {"input": "New   Delhi", "expected": "new delhi"},
        {"input": "Paris city", "expected": "Paris"},
    ]

    result = evaluation.run_evaluation(cases, fake_app_that_echoes)

    assert result["results"][0]["matched"] is True
    assert result["results"][1]["matched"] is True
    assert result["results"][2]["matched"] is False


def test_other_answers_must_be_exactly_equal():
    cases = [
        {"input": 42, "expected": 42},
        {"input": {"city": "Paris"}, "expected": {"city": "Paris"}},
        {"input": "42", "expected": 42},
        {"input": {"city": "Paris"}, "expected": {"city": "Lyon"}},
    ]

    result = evaluation.run_evaluation(cases, fake_app_that_echoes)

    assert result["results"][0]["matched"] is True
    assert result["results"][1]["matched"] is True
    assert result["results"][2]["matched"] is False
    assert result["results"][3]["matched"] is False
    assert result["match_rate"] == 0.5


def test_a_case_that_fails_is_not_matched_and_the_run_goes_on():
    result = evaluation.run_evaluation(make_capital_cases(), fake_app_that_fails_for_peru)

    peru = result["results"][3]
    assert peru["matched"] is False
    assert peru["answer"] is None
    assert peru["error"] == "TimeoutError: The model did not answer in 60 seconds."
    # The cases after Peru still ran.
    assert len(result["results"]) == 10
    assert result["results"][4]["answer"] == "Toronto"
    # 7 right before, minus Peru: 6 of 10.
    assert result["match_rate"] == 0.6


# ---- Part 3: clear errors for bad input ----

def test_no_cases_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        evaluation.run_evaluation([], fake_app)

    assert "cases" in str(error.value)


def test_a_case_without_expected_gives_a_clear_error_with_its_number():
    cases = [{"input": "France", "expected": "Paris"}, {"input": "Japan"}]

    with pytest.raises(ValueError) as error:
        evaluation.run_evaluation(cases, fake_app)

    assert "case 2" in str(error.value)
    assert "expected" in str(error.value)
    # Nothing ran: the cases are checked before the first run.
    assert calls["inputs"] == []


def test_run_one_case_that_is_not_a_function_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        evaluation.run_evaluation(make_capital_cases(), "fake_app")

    assert "run_one_case" in str(error.value)


def test_a_case_with_context_keeps_it_in_its_result():
    cases = [{"input": "Paris", "expected": "Paris", "context": "Paris is the capital of France."}]

    result = evaluation.run_evaluation(cases, fake_app_that_echoes)

    assert result["results"][0]["context"] == "Paris is the capital of France."


# ---- Part 4: judge_answers ----

# What the fake judge answers, in order. Each test sets it.
judge_calls = {}


def fake_get_structured_answer(question, answer_shape, instructions=None, deployment=None, api=None):
    judge_calls["questions"].append({"question": question, "instructions": instructions, "deployment": deployment, "api": api})
    next_verdict = judge_calls["verdicts"].pop(0)
    return answer_shape(explanation=next_verdict["explanation"], passed=next_verdict["passed"])


class FakeTraces:
    def add_trace_annotation(self, **arguments):
        judge_calls["annotations"].append(arguments)


class FakePhoenixClient:
    def __init__(self):
        self.traces = FakeTraces()


@pytest.fixture
def fake_judge(monkeypatch):
    judge_calls.clear()
    judge_calls["questions"] = []
    judge_calls["annotations"] = []
    judge_calls["verdicts"] = []
    monkeypatch.setattr(evaluation, "get_structured_answer", fake_get_structured_answer)
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "http://localhost:6006")
    monkeypatch.setattr(phoenix_client, "Client", FakePhoenixClient)
    monkeypatch.setattr(phoenix_client, "_phoenix_client", None)


def make_result(answer, trace_id="0af7651916cd43dd8448eb211c80319c", context=None, error=None):
    """One result in the same shape as run_evaluation() gives."""
    result = {
        "input": "When does the bakery open?",
        "expected": "07:30",
        "answer": answer,
        "matched": answer == "07:30",
        "error": error,
        "trace_id": trace_id,
    }
    if context is not None:
        result["context"] = context
    return result


def test_relevance_gives_a_score_and_an_explanation(fake_judge):
    judge_calls["verdicts"] = [{"explanation": "It gives an opening time.", "passed": True}]

    scores = evaluation.judge_answers([make_result("It opens at 07:30.")])

    assert scores == [{
        "input": "When does the bakery open?",
        "check": "relevance",
        "score": 1.0,
        "explanation": "It gives an opening time.",
        "trace_id": "0af7651916cd43dd8448eb211c80319c",
    }]
    # The judge sees the question and the answer.
    question = judge_calls["questions"][0]["question"]
    assert "When does the bakery open?" in question
    assert "It opens at 07:30." in question


def test_correctness_shows_the_judge_the_expected_answer(fake_judge):
    judge_calls["verdicts"] = [{"explanation": "10:00 is not 07:30.", "passed": False}]

    scores = evaluation.judge_answers([make_result("It opens at 10:00.")], checks=["correctness"])

    assert scores[0]["score"] == 0.0
    assert "07:30" in judge_calls["questions"][0]["question"]


def test_groundedness_shows_the_judge_the_context(fake_judge):
    judge_calls["verdicts"] = [{"explanation": "The source says 07:30.", "passed": True}]
    result = make_result("It opens at 07:30.", context="The bakery opens at 07:30 and closes at 16:00.")

    evaluation.judge_answers([result], checks=["groundedness"])

    assert "The bakery opens at 07:30 and closes at 16:00." in judge_calls["questions"][0]["question"]


def test_each_check_has_its_own_judge_instructions(fake_judge):
    judge_calls["verdicts"] = [
        {"explanation": "a", "passed": True},
        {"explanation": "b", "passed": True},
        {"explanation": "c", "passed": True},
    ]
    result = make_result("It opens at 07:30.", context="The bakery opens at 07:30.")

    scores = evaluation.judge_answers([result], checks=["relevance", "correctness", "groundedness"])

    assert len(scores) == 3
    instructions = []
    for judge_question in judge_calls["questions"]:
        instructions.append(judge_question["instructions"])
    assert len(set(instructions)) == 3


def test_each_score_is_saved_on_its_trace_in_phoenix(fake_judge):
    judge_calls["verdicts"] = [{"explanation": "10:00 is not 07:30.", "passed": False}]

    evaluation.judge_answers([make_result("It opens at 10:00.")], checks=["correctness"])

    assert judge_calls["annotations"] == [{
        "trace_id": "0af7651916cd43dd8448eb211c80319c",
        "annotation_name": "correctness",
        "annotator_kind": "LLM",
        "label": "fail",
        "score": 0.0,
        "explanation": "10:00 is not 07:30.",
    }]


def test_a_result_without_a_trace_id_is_judged_but_not_saved(fake_judge):
    judge_calls["verdicts"] = [{"explanation": "It gives an opening time.", "passed": True}]

    scores = evaluation.judge_answers([make_result("It opens at 07:30.", trace_id=None)])

    assert scores[0]["score"] == 1.0
    assert judge_calls["annotations"] == []


def test_a_case_that_failed_scores_0_with_no_model_call(fake_judge):
    failed = make_result(None, error="TimeoutError: The model did not answer in 60 seconds.")

    scores = evaluation.judge_answers([failed])

    assert scores[0]["score"] == 0.0
    assert "TimeoutError" in scores[0]["explanation"]
    assert judge_calls["questions"] == []


def test_the_judge_uses_the_deployment_and_api_given(fake_judge):
    judge_calls["verdicts"] = [{"explanation": "ok", "passed": True}]

    evaluation.judge_answers([make_result("07:30")], deployment="judge-model", api="anthropic")

    assert judge_calls["questions"][0]["deployment"] == "judge-model"
    assert judge_calls["questions"][0]["api"] == "anthropic"


def test_groundedness_without_context_gives_a_clear_error_before_any_call(fake_judge):
    with pytest.raises(ValueError) as error:
        evaluation.judge_answers([make_result("07:30")], checks=["groundedness"])

    assert "context" in str(error.value)
    assert judge_calls["questions"] == []


def test_an_unknown_check_gives_a_clear_error(fake_judge):
    with pytest.raises(ValueError) as error:
        evaluation.judge_answers([make_result("07:30")], checks=["politeness"])

    assert "politeness" in str(error.value)
    assert "relevance" in str(error.value)


def test_no_results_gives_a_clear_error(fake_judge):
    with pytest.raises(ValueError) as error:
        evaluation.judge_answers([])

    assert "results" in str(error.value)
