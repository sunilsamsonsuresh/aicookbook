"""Tests for aicookbook.agents: a tool-using agent with a step limit, memory and human approval.

These tests make no network calls. They run the real LangChain agent (create_agent)
with a fake chat model that gives back answers we choose, in order.
"""

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
import uuid

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool

from aicookbook import agents


# ---- Part 1: test setup ----

# Every fake puts what it got in here. Each test starts with an empty dict.
calls = {}


@pytest.fixture(autouse=True)
def clear_calls():
    calls.clear()
    calls["model_calls"] = []
    calls["tool_calls"] = []
    calls["repairs_booked"] = []


@tool
def get_opening_hours(shop: str) -> str:
    """Get the opening hours of a shop."""
    calls["tool_calls"].append(shop)
    return f"{shop} is open from 9:00 to 17:00."


class FakeChatModel(FakeMessagesListChatModel):
    """A fake chat model. It gives back the messages in `responses`, one for each call."""

    def bind_tools(self, tools, **arguments):
        # A real model sends the tool list to the service. The fake does not need it.
        calls["bound_tools"] = tools
        return self

    # LangChain calls _generate() for each model call. It passes extra named arguments,
    # so this method must accept them (**arguments).
    def _generate(self, messages, stop=None, run_manager=None, **arguments):
        calls["model_calls"].append(messages)
        return super()._generate(messages, stop=stop, run_manager=run_manager, **arguments)


@tool
def book_repair(day: str) -> str:
    """Book a repair visit on a day. A person must approve it first."""
    calls["repairs_booked"].append(day)
    return f"A repair visit is booked for {day}."


def a_tool_call(shop):
    """An answer from the model that asks to call the opening hours tool."""
    return AIMessage(content="", tool_calls=[{"name": "get_opening_hours", "args": {"shop": shop}, "id": f"call-{shop}"}])


def a_booking_call(day):
    """An answer from the model that asks to book a repair. Each call has its own ID, like a real model."""
    return AIMessage(content="", tool_calls=[{"name": "book_repair", "args": {"day": day}, "id": f"booking-{day}"}])


# ---- Part 2: build_agent and run_agent ----

def test_the_agent_calls_the_tool_and_gives_the_answer():
    model = FakeChatModel(responses=[a_tool_call("Bakery"), AIMessage(content="The bakery opens at 9:00.")])
    agent = agents.build_agent(model, [get_opening_hours], "You help people find opening hours.")

    result = agents.run_agent(agent, "When does the bakery open?")

    assert result["status"] == "done"
    assert result["answer"] == "The bakery opens at 9:00."
    assert calls["tool_calls"] == ["Bakery"]
    assert len(calls["model_calls"]) == 2


def test_a_claude_style_answer_comes_back_as_plain_text():
    # Claude gives its answer as a list of blocks, not as one text.
    claude_answer = AIMessage(content=[{"type": "text", "text": "The bakery opens at 9:00."}])
    model = FakeChatModel(responses=[claude_answer])
    agent = agents.build_agent(model, [get_opening_hours], "You help people find opening hours.")

    result = agents.run_agent(agent, "When does the bakery open?")

    assert result["answer"] == "The bakery opens at 9:00."


def test_the_model_gets_the_system_prompt_the_message_and_the_tools():
    model = FakeChatModel(responses=[AIMessage(content="Hello.")])
    agent = agents.build_agent(model, [get_opening_hours], "You help people find opening hours.")

    agents.run_agent(agent, "Hi")

    first_call_messages = calls["model_calls"][0]
    assert isinstance(first_call_messages[0], SystemMessage)
    assert first_call_messages[0].content == "You help people find opening hours."
    assert first_call_messages[1].content == "Hi"
    assert len(calls["bound_tools"]) == 1


def test_the_agent_stops_at_its_step_limit_with_a_clear_error():
    # This model asks for the tool again and again, and never gives a final answer.
    looping_model = FakeChatModel(responses=[a_tool_call("A"), a_tool_call("B"), a_tool_call("C"), a_tool_call("D")])
    agent = agents.build_agent(looping_model, [get_opening_hours], "You help people.", max_steps=2)

    with pytest.raises(RuntimeError) as error:
        agents.run_agent(agent, "When does the bakery open?")

    assert "2 steps" in str(error.value)
    assert "max_steps" in str(error.value)
    # One step is one model call: the agent stopped after 2 model calls.
    assert len(calls["model_calls"]) == 2


def test_the_default_step_limit_is_10():
    responses = []
    for number in range(15):
        responses.append(a_tool_call(f"Shop {number}"))
    agent = agents.build_agent(FakeChatModel(responses=responses), [get_opening_hours], "You help people.")

    with pytest.raises(RuntimeError) as error:
        agents.run_agent(agent, "When does the bakery open?")

    assert "10 steps" in str(error.value)
    assert len(calls["model_calls"]) == 10


def test_an_agent_with_no_tools_still_answers():
    model = FakeChatModel(responses=[AIMessage(content="Hello.")])
    agent = agents.build_agent(model, [], "You are friendly.")

    result = agents.run_agent(agent, "Hi")

    assert result["answer"] == "Hello."


# ---- Part 3: clear errors for bad input ----

def test_a_bad_max_steps_gives_a_clear_error():
    model = FakeChatModel(responses=[])
    for bad_max_steps in [0, -1, "10", 2.5]:
        with pytest.raises(ValueError) as error:
            agents.build_agent(model, [], "You are friendly.", max_steps=bad_max_steps)

        assert "max_steps" in str(error.value)


def test_an_empty_system_prompt_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        agents.build_agent(FakeChatModel(responses=[]), [], "")

    assert "system_prompt" in str(error.value)


def test_an_empty_message_gives_a_clear_error():
    agent = agents.build_agent(FakeChatModel(responses=[]), [], "You are friendly.")

    with pytest.raises(ValueError) as error:
        agents.run_agent(agent, "  ")

    assert "message" in str(error.value)


def test_without_the_libraries_build_agent_gives_the_install_command(monkeypatch):
    monkeypatch.setattr(agents, "create_agent", None)

    with pytest.raises(ImportError) as error:
        agents.build_agent(FakeChatModel(responses=[]), [], "You are friendly.")

    assert 'pip install "aicookbook[agents]"' in str(error.value)


# ---- Part 4: memory per conversation ----

def test_a_run_without_a_conversation_id_starts_a_new_conversation():
    model = FakeChatModel(responses=[AIMessage(content="Hello."), AIMessage(content="Hello again.")])
    agent = agents.build_agent(model, [], "You are friendly.")

    first = agents.run_agent(agent, "Hi")
    second = agents.run_agent(agent, "Hi")

    # uuid.UUID() raises an error if the ID is not a valid random ID.
    uuid.UUID(first["conversation_id"])
    assert first["conversation_id"] != second["conversation_id"]


def test_the_same_conversation_id_keeps_the_earlier_messages():
    model = FakeChatModel(responses=[AIMessage(content="The bakery opens at 9:00."), AIMessage(content="You asked about the bakery.")])
    agent = agents.build_agent(model, [], "You help people find opening hours.")

    first = agents.run_agent(agent, "When does the bakery open?", conversation_id="conversation-1")
    second = agents.run_agent(agent, "What did I ask?", conversation_id="conversation-1")

    assert first["conversation_id"] == "conversation-1"
    assert second["conversation_id"] == "conversation-1"
    # The second model call sees the system prompt, question 1, answer 1 and question 2.
    second_call_texts = []
    for message in calls["model_calls"][1]:
        second_call_texts.append(message.text)
    assert second_call_texts == [
        "You help people find opening hours.",
        "When does the bakery open?",
        "The bakery opens at 9:00.",
        "What did I ask?",
    ]


def test_another_conversation_id_does_not_see_the_earlier_messages():
    model = FakeChatModel(responses=[AIMessage(content="The bakery opens at 9:00."), AIMessage(content="I do not know.")])
    agent = agents.build_agent(model, [], "You help people find opening hours.")

    agents.run_agent(agent, "When does the bakery open?", conversation_id="conversation-1")
    agents.run_agent(agent, "What did I ask?", conversation_id="conversation-2")

    # System prompt and the new question only.
    assert len(calls["model_calls"][1]) == 2


def test_the_step_limit_counts_for_each_message_not_the_whole_conversation():
    model = FakeChatModel(responses=[
        a_tool_call("Bakery"), AIMessage(content="9:00."),
        a_tool_call("Bookshop"), AIMessage(content="9:00 too."),
    ])
    agent = agents.build_agent(model, [get_opening_hours], "You help people.", max_steps=2)

    agents.run_agent(agent, "When does the bakery open?", conversation_id="conversation-1")
    result = agents.run_agent(agent, "And the bookshop?", conversation_id="conversation-1")

    # 4 model calls in the conversation, but only 2 for each message: no limit error.
    assert result["answer"] == "9:00 too."


def test_a_bad_conversation_id_gives_a_clear_error():
    agent = agents.build_agent(FakeChatModel(responses=[]), [], "You are friendly.")

    for bad_conversation_id in ["", 5]:
        with pytest.raises(ValueError) as error:
            agents.run_agent(agent, "Hi", conversation_id=bad_conversation_id)

        assert "conversation_id" in str(error.value)


# ---- Part 5: human approval ----

def test_a_tool_that_needs_approval_pauses_the_agent():
    model = FakeChatModel(responses=[a_booking_call("Monday")])
    agent = agents.build_agent(model, [book_repair], "You book repairs.", tools_needing_approval=["book_repair"])

    result = agents.run_agent(agent, "Book a repair on Monday.", conversation_id="conversation-1")

    assert result == {
        "status": "waiting_for_approval",
        "conversation_id": "conversation-1",
        "tool_calls": [{"name": "book_repair", "args": {"day": "Monday"}}],
    }
    assert calls["repairs_booked"] == []


def test_approved_the_tool_runs_and_the_agent_answers():
    model = FakeChatModel(responses=[a_booking_call("Monday"), AIMessage(content="Your repair is booked for Monday.")])
    agent = agents.build_agent(model, [book_repair], "You book repairs.", tools_needing_approval=["book_repair"])
    agents.run_agent(agent, "Book a repair on Monday.", conversation_id="conversation-1")

    result = agents.resume_agent(agent, "conversation-1", approved=True)

    assert result["status"] == "done"
    assert result["answer"] == "Your repair is booked for Monday."
    assert result["conversation_id"] == "conversation-1"
    assert calls["repairs_booked"] == ["Monday"]


def test_rejected_the_tool_does_not_run_and_the_model_gets_the_reason():
    model = FakeChatModel(responses=[a_booking_call("Monday"), AIMessage(content="OK, I did not book it.")])
    agent = agents.build_agent(model, [book_repair], "You book repairs.", tools_needing_approval=["book_repair"])
    agents.run_agent(agent, "Book a repair on Monday.", conversation_id="conversation-1")

    result = agents.resume_agent(agent, "conversation-1", approved=False, reason="The customer is away on Monday.")

    assert result["status"] == "done"
    assert result["answer"] == "OK, I did not book it."
    assert calls["repairs_booked"] == []
    # The last model call saw a tool message with the person's reason.
    last_message_seen = calls["model_calls"][-1][-1]
    assert isinstance(last_message_seen, ToolMessage)
    assert "The customer is away on Monday." in last_message_seen.text


def test_a_rejected_tool_call_with_a_reason_tells_the_model_not_to_retry():
    # Found in the real check (C1): with only the reason, GPT asked for the same booking again.
    # LangChain adds "Do not retry" only when no reason is given, so the SDK adds it to the reason.
    model = FakeChatModel(responses=[a_booking_call("Monday"), AIMessage(content="OK, I did not book it.")])
    agent = agents.build_agent(model, [book_repair], "You book repairs.", tools_needing_approval=["book_repair"])
    agents.run_agent(agent, "Book a repair on Monday.", conversation_id="conversation-1")

    agents.resume_agent(agent, "conversation-1", approved=False, reason="The customer changed their mind.")

    last_message_seen = calls["model_calls"][-1][-1]
    expected = (
        "User rejected the tool call for `book_repair` with reason: The customer changed their mind. "
        "The tool was not executed. Do not retry this tool call unless the user explicitly requests it."
    )
    assert last_message_seen.text == expected


def test_a_rejected_tool_call_with_no_reason_gets_the_langchain_message_with_do_not_retry():
    model = FakeChatModel(responses=[a_booking_call("Monday"), AIMessage(content="OK, I did not book it.")])
    agent = agents.build_agent(model, [book_repair], "You book repairs.", tools_needing_approval=["book_repair"])
    agents.run_agent(agent, "Book a repair on Monday.", conversation_id="conversation-1")

    agents.resume_agent(agent, "conversation-1", approved=False)

    last_message_seen = calls["model_calls"][-1][-1]
    assert last_message_seen.text.startswith("User rejected the tool call for `book_repair`")
    assert "Do not retry this tool call unless the user explicitly requests it." in last_message_seen.text


def test_two_tool_calls_in_one_answer_wait_together_and_are_approved_together():
    two_bookings = AIMessage(content="", tool_calls=[
        {"name": "book_repair", "args": {"day": "Monday"}, "id": "booking-1"},
        {"name": "book_repair", "args": {"day": "Friday"}, "id": "booking-2"},
    ])
    model = FakeChatModel(responses=[two_bookings, AIMessage(content="Both are booked.")])
    agent = agents.build_agent(model, [book_repair], "You book repairs.", tools_needing_approval=["book_repair"])

    waiting = agents.run_agent(agent, "Book Monday and Friday.", conversation_id="conversation-1")
    result = agents.resume_agent(agent, "conversation-1", approved=True)

    assert waiting["tool_calls"] == [
        {"name": "book_repair", "args": {"day": "Monday"}},
        {"name": "book_repair", "args": {"day": "Friday"}},
    ]
    assert result["answer"] == "Both are booked."
    assert calls["repairs_booked"] == ["Monday", "Friday"]


def test_a_tool_not_in_the_approval_list_runs_without_a_pause():
    model = FakeChatModel(responses=[a_tool_call("Bakery"), AIMessage(content="9:00.")])
    agent = agents.build_agent(model, [get_opening_hours, book_repair], "You help people.", tools_needing_approval=["book_repair"])

    result = agents.run_agent(agent, "When does the bakery open?")

    assert result["status"] == "done"
    assert calls["tool_calls"] == ["Bakery"]


def test_resume_when_nothing_is_waiting_gives_a_clear_error():
    model = FakeChatModel(responses=[AIMessage(content="Hello.")])
    agent = agents.build_agent(model, [book_repair], "You book repairs.", tools_needing_approval=["book_repair"])
    agents.run_agent(agent, "Hi", conversation_id="conversation-1")

    for conversation_id in ["conversation-1", "no-such-conversation"]:
        with pytest.raises(ValueError) as error:
            agents.resume_agent(agent, conversation_id, approved=True)

        assert "waiting" in str(error.value)


def test_resume_with_approved_that_is_not_true_or_false_gives_a_clear_error():
    agent = agents.build_agent(FakeChatModel(responses=[]), [book_repair], "You book repairs.", tools_needing_approval=["book_repair"])

    with pytest.raises(ValueError) as error:
        agents.resume_agent(agent, "conversation-1", approved="yes")

    assert "approved" in str(error.value)


def test_an_approval_name_that_is_not_a_tool_gives_a_clear_error():
    with pytest.raises(ValueError) as error:
        agents.build_agent(FakeChatModel(responses=[]), [book_repair], "You book repairs.", tools_needing_approval=["book_repairs"])

    assert "book_repairs" in str(error.value)
    assert "book_repair" in str(error.value)
