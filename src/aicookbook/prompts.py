"""aicookbook.prompts: load a saved prompt from Phoenix by name and version, and fill in its variables.

Public function:
    get_prompt(name, version=None, variables=None)

Why: when prompts live in Phoenix, you can change a prompt without a new release of the app,
and each prompt version has an ID. Keep that ID with your results, so you know which
prompt gave which answer.

A prompt has variables in double curly brackets, for example "You help people fix {{ item }}."
get_prompt() fills them in and returns messages ready for any chat model.

Settings (environment variables):
    PHOENIX_COLLECTOR_ENDPOINT   for example http://localhost:6006
    PHOENIX_API_KEY              only if your Phoenix has sign-in turned on. Never put it in a file

Needs the [llmops] extra: pip install "aicookbook[llmops]"

Example:
    from aicookbook.prompts import get_prompt

    prompt = get_prompt("repair-helper", variables={"item": "taps", "question": "How do I stop a drip?"})
    print(prompt["messages"])   # [{"role": "system", "content": "You help people fix taps. ..."}, ...]
    print(prompt["version"])    # the version ID, for example "UHJvbXB0VmVyc2lvbjoz"
"""

from aicookbook.phoenix_client import _get_phoenix_client

# The error Phoenix raises when a variable has no value. It is in the optional [llmops] extra.
try:
    from phoenix.client.utils.template_formatters import TemplateFormatterError
except ImportError:
    TemplateFormatterError = None


# ---- Part 1: get_prompt ----

def get_prompt(name, version=None, variables=None):
    """Load a prompt from Phoenix and fill in its variables.

    name: the prompt name in Phoenix, for example "repair-helper".
    version: a version ID. None gives the newest version.
    variables: a dict, for example {"item": "taps"}. Every variable in the prompt needs a value.

    Returns {"messages": [{"role": ..., "content": ...}, ...], "version": the version ID}.
    """
    if not isinstance(name, str) or name.strip() == "":
        raise ValueError(f'name must be a prompt name, for example "repair-helper". You gave: {name!r}')

    if variables is None:
        variables = {}
    if not isinstance(variables, dict):
        raise ValueError(f'variables must be a dict, for example {{"item": "taps"}}. You gave: {variables!r}')

    client = _get_phoenix_client()

    # Ask Phoenix for the prompt. With no version ID, Phoenix gives the newest version.
    # The Phoenix client turns "404 not found" into ValueError("Prompt not found: ...") itself.
    # Other errors (for example 401, no sign-in) are not caught, so they keep their own message.
    try:
        prompt_version = client.prompts.get(prompt_identifier=name, prompt_version_id=version)
    except ValueError as error:
        raise RuntimeError(f'Phoenix has no prompt "{name}" (version: {version or "newest"}). Check the name in the Phoenix "Prompts" page.') from error

    # Fill in the variables. sdk="openai" gives plain {"role", "content"} dicts.
    # Both of our model clients accept that shape.
    try:
        filled_prompt = prompt_version.format(variables=variables, sdk="openai")
    except TemplateFormatterError as error:
        raise ValueError(f'Prompt "{name}" could not be filled in. {error}. Give each one in variables=.') from error

    messages = list(filled_prompt.messages)
    return {"messages": messages, "version": prompt_version.id}
