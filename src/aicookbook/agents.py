"""aicookbook.agents: a tool-using agent with a step limit, memory and human approval.

Needs the [agents] extra:  pip install "aicookbook[agents]"

Public functions:
    build_agent(chat_model, tools, system_prompt, max_steps=10, tools_needing_approval=None)
    run_agent(agent, message, conversation_id=None)
    resume_agent(agent, conversation_id, approved, reason="")

An agent is a model that can call tools (your Python functions) in a loop:
it asks for a tool, reads the result, and asks for another tool or gives the answer.

Step limit: one step is one model call. For each message (and each resume) the agent
stops after `max_steps` steps, so a model that loops cannot run (and cost money) for ever.

Memory: messages with the same conversation_id are kept, so the agent remembers
what was said before. The memory is kept inside the running app only: it is lost when
the app stops, and two copies of the app do not share it.

Human approval: a tool in `tools_needing_approval` does not run until a person approves it.
run_agent() then returns {"status": "waiting_for_approval", ...}, and the person's
decision goes in with resume_agent().

Both run_agent() and resume_agent() return one of:
    {"status": "done", "answer": "...", "conversation_id": "..."}
    {"status": "waiting_for_approval", "tool_calls": [{"name": ..., "args": ...}], "conversation_id": "..."}

Example:
    agent = build_agent(get_chat_model(), [book_repair], "You book repairs.", tools_needing_approval=["book_repair"])
    result = run_agent(agent, "Book a repair on Monday.")
    if result["status"] == "waiting_for_approval":
        result = resume_agent(agent, result["conversation_id"], approved=True)
    print(result["answer"])
"""

import uuid

# The agent libraries come with the [agents] extra.
# If they are missing, "import aicookbook.agents" still works.
# Each public function gives a clear error with the install command instead.
try:
    from langchain.agents import create_agent
    from langchain.agents.middleware import HumanInTheLoopMiddleware, ModelCallLimitMiddleware
    from langchain.agents.middleware.model_call_limit import ModelCallLimitExceededError
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.types import Command
except ImportError:
    create_agent = None


INSTALL_MESSAGE = 'aicookbook.agents needs extra libraries. Install them with: pip install "aicookbook[agents]"'

# Added after the person's reason when a tool call is rejected.
# LangChain says "User rejected the tool call for `name` with reason: ...". It adds "Do not retry"
# only when no reason is given. With only the reason, GPT asked for the same tool call again
# (found in the real check, C1). These are LangChain's own words for the no-reason case.
DO_NOT_RETRY = " The tool was not executed. Do not retry this tool call unless the user explicitly requests it."


# ---- Part 1: small helpers ----

def _tool_name(agent_tool):
    """Return the name of a tool: a LangChain tool has .name, a plain function has __name__."""
    if hasattr(agent_tool, "name"):
        return agent_tool.name
    return agent_tool.__name__


def _check_conversation_id(conversation_id):
    if not isinstance(conversation_id, str) or conversation_id.strip() == "":
        raise ValueError(f"conversation_id must be text, for example \"conversation-1\". You gave: {conversation_id!r}")


def _invoke(agent, agent_input, conversation_id):
    """Run the agent on a new message or a resume, in one conversation. Returns the result dict."""
    # The conversation ID is LangGraph's "thread ID": the key of this conversation's memory.
    config = {"configurable": {"thread_id": conversation_id}}

    try:
        # version="v2" gives an output with .value (the messages) and .interrupts (the pauses).
        agent_output = agent.invoke(agent_input, config, version="v2")
    except ModelCallLimitExceededError as error:
        limit_message = (
            f"The agent stopped after {error.run_limit} steps (model calls) without a final answer. "
            f"To allow more, build it with a higher max_steps, for example build_agent(..., max_steps=20)."
        )
        raise RuntimeError(limit_message) from error

    # The agent paused: one or more tool calls wait for a person's approval.
    if len(agent_output.interrupts) > 0:
        tool_calls = []
        for pause in agent_output.interrupts:
            for request in pause.value["action_requests"]:
                tool_calls.append({"name": request["name"], "args": request["args"]})
        return {"status": "waiting_for_approval", "tool_calls": tool_calls, "conversation_id": conversation_id}

    # The agent finished. The last message is the model's final answer.
    # .text gives plain text, both when the content is text (OpenAI style)
    # and when it is a list of blocks (Claude).
    final_message = agent_output.value["messages"][-1]
    return {"status": "done", "answer": final_message.text, "conversation_id": conversation_id}


# ---- Part 2: build the agent ----

def build_agent(chat_model, tools, system_prompt, max_steps=10, tools_needing_approval=None):
    """Make a tool-using agent with a step limit and memory, and optional human approval.

    chat_model:             a LangChain chat model, for example from get_chat_model()
    tools:                  a list of LangChain tools (functions with @tool). Can be empty
    system_prompt:          the instructions for the model, for example "You book repairs."
    max_steps:              the most model calls for one message (or one resume). 10 is enough for most questions
    tools_needing_approval: names of tools that wait for a person's approval, for example ["book_repair"]
    """
    if create_agent is None:
        raise ImportError(INSTALL_MESSAGE)

    # bool is a kind of int in Python (True == 1), so we refuse it on purpose.
    if not isinstance(max_steps, int) or isinstance(max_steps, bool) or max_steps < 1:
        raise ValueError(f"max_steps must be a whole number of 1 or more, for example 10. You gave: {max_steps!r}")
    if not isinstance(system_prompt, str) or system_prompt.strip() == "":
        raise ValueError(f"system_prompt must be text, for example \"You help people find opening hours.\". You gave: {system_prompt!r}")
    if tools_needing_approval is None:
        tools_needing_approval = []

    # Each name in tools_needing_approval must be one of the tools. A spelling mistake
    # would otherwise let the tool run with no approval.
    tool_names = []
    for agent_tool in tools:
        tool_names.append(_tool_name(agent_tool))
    for name in tools_needing_approval:
        if name not in tool_names:
            raise ValueError(f"tools_needing_approval has {name!r}, but there is no tool with that name. The tools are: {tool_names}")

    # The step limit. Before each model call, this middleware counts the calls in this run.
    # When the count reaches max_steps, it raises ModelCallLimitExceededError
    # (exit_behavior="error"), so the run stops at once.
    # (A middleware is a small add-on that runs before or after each model call.)
    step_limit = ModelCallLimitMiddleware(run_limit=max_steps, exit_behavior="error")
    middleware = [step_limit]

    # Human approval. Before a listed tool runs, the agent pauses and waits.
    # The person can approve or reject (not edit) the call.
    if len(tools_needing_approval) > 0:
        interrupt_on = {}
        for name in tools_needing_approval:
            interrupt_on[name] = {"allowed_decisions": ["approve", "reject"]}
        middleware.append(HumanInTheLoopMiddleware(interrupt_on=interrupt_on))

    # The memory. InMemorySaver keeps every conversation's messages, by conversation ID.
    memory = InMemorySaver()

    return create_agent(chat_model, tools, system_prompt=system_prompt, middleware=middleware, checkpointer=memory)


# ---- Part 3: run and resume the agent ----

def run_agent(agent, message, conversation_id=None):
    """Run the agent on one message.

    conversation_id: send the next message of a conversation with the same ID, and the
                     agent remembers the earlier messages. None starts a new conversation.

    Returns {"status": "done", ...} or {"status": "waiting_for_approval", ...} (see the top of this file).
    Raises a RuntimeError if the agent reaches its step limit without a final answer.
    """
    if not isinstance(message, str) or message.strip() == "":
        raise ValueError(f"message must be text, for example \"When does the bakery open?\". You gave: {message!r}")
    if conversation_id is None:
        conversation_id = str(uuid.uuid4())
    _check_conversation_id(conversation_id)

    agent_input = {"messages": [{"role": "user", "content": message}]}
    return _invoke(agent, agent_input, conversation_id)


def resume_agent(agent, conversation_id, approved, reason=""):
    """Give a person's decision to a paused agent and let it go on.

    approved: True runs the waiting tool calls. False does not run them; the model
              gets `reason` instead and answers without them.
    The same decision goes to every tool call that waits in this conversation.

    Returns the same shape as run_agent().
    """
    _check_conversation_id(conversation_id)
    if not isinstance(approved, bool):
        raise ValueError(f"approved must be True or False. You gave: {approved!r}")
    if not isinstance(reason, str):
        raise ValueError(f"reason must be text. You gave: {reason!r}")

    # Find the tool calls that wait for a decision in this conversation.
    config = {"configurable": {"thread_id": conversation_id}}
    state = agent.get_state(config)
    waiting_count = 0
    for pause in state.interrupts:
        waiting_count = waiting_count + len(pause.value["action_requests"])
    if waiting_count == 0:
        raise ValueError(f"Conversation {conversation_id!r} has no tool calls waiting for approval.")

    # One decision for each waiting tool call, in order.
    if approved:
        decision = {"type": "approve"}
    else:
        if reason.strip() == "":
            # No reason: LangChain writes the whole message, "Do not retry" included.
            decision = {"type": "reject"}
        else:
            decision = {"type": "reject", "message": reason + DO_NOT_RETRY}
    decisions = []
    for number in range(waiting_count):
        decisions.append(decision)

    # Command(resume=...) gives the decisions to the paused agent.
    return _invoke(agent, Command(resume={"decisions": decisions}), conversation_id)
