"""aicookbook.settings: read settings from environment variables, with clear errors.

Public function:
    check_settings(names)   check many settings at the start of the app

Internal functions (other aicookbook modules use them, apps do not):
    _read_setting(name)                  read one text setting
    _read_number_setting(name, default)  read one whole-number setting

Example:
    from aicookbook.settings import check_settings

    check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT", "AICOOKBOOK_CHAT_DEPLOYMENT"])
"""

import os


# ---- Part 1: example values for the known settings ----
# Each error message shows the example, so the user knows what to set.
SETTING_EXAMPLES = {
    "AICOOKBOOK_FOUNDRY_ENDPOINT": "https://<resource>.services.ai.azure.com",
    "AICOOKBOOK_CHAT_DEPLOYMENT": "chat",
    "AICOOKBOOK_CHAT_API": "openai (for OpenAI, DeepSeek, Llama and others) or anthropic (for Claude)",
    "AICOOKBOOK_EMBEDDING_DEPLOYMENT": "embedding",
    "AZURE_SEARCH_ENDPOINT": "https://<name>.search.windows.net",
    "AZURE_STORAGE_ACCOUNT_URL": "https://<name>.blob.core.windows.net",
    "AICOOKBOOK_DOCUMENTS_ENDPOINT": "https://<resource>.cognitiveservices.azure.com/",
    "AZURE_COSMOS_ENDPOINT": "https://<name>.documents.azure.com:443/",
    "AICOOKBOOK_DATABASE_NAME": "aicookbook",
    "AZURE_KEYVAULT_URL": "https://<name>.vault.azure.net/",
    "AZURE_LANGUAGE_ENDPOINT": "https://<name>.cognitiveservices.azure.com/",
    "AZURE_CONTENT_SAFETY_ENDPOINT": "https://<name>.cognitiveservices.azure.com/",
    "PHOENIX_COLLECTOR_ENDPOINT": "http://localhost:6006",
    "PHOENIX_API_KEY": "(a secret: read it from the Keychain or Key Vault, never from a file)",
    "AICOOKBOOK_TIMEOUT_SECONDS": "60",
    "AICOOKBOOK_MAX_RETRIES": "3",
}


# ---- Part 2: helpers that build the error text ----

def _get_value(name):
    """Return the setting's value without spaces at the ends, or "" if it is not set."""
    value = os.environ.get(name, "")
    return value.strip()


def _describe_missing_setting(name):
    """Return one line that names a missing setting and shows an example value."""
    if name in SETTING_EXAMPLES:
        example = SETTING_EXAMPLES[name]
        return f"  - {name} (example: {example})"
    return f"  - {name}"


# ---- Part 3: the public function ----

def check_settings(names):
    """Check that every setting in `names` is set. Raise one error that lists all missing ones.

    Call it once, at the start of the app, so the app fails at once with a clear message.
    A setting that is set to an empty text ("") counts as missing.

    Example:
        check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT", "AICOOKBOOK_CHAT_DEPLOYMENT"])
    """
    # Find every missing setting first, so the user can fix them all at once.
    missing_lines = []
    for name in names:
        value = _get_value(name)
        if value == "":
            missing_lines.append(_describe_missing_setting(name))

    # All settings are set: nothing to do.
    if len(missing_lines) == 0:
        return

    # Build one error message with one line for each missing setting.
    message = "These settings are not set. Set them as environment variables:\n"
    message = message + "\n".join(missing_lines)
    raise RuntimeError(message)


# ---- Part 4: internal functions for the other aicookbook modules ----

def _read_setting(name):
    """Return the value of one setting. Raise a clear error if it is not set."""
    # check_settings gives the same clear error message for one setting.
    check_settings([name])
    return _get_value(name)


def _read_number_setting(name, default):
    """Return one whole-number setting, for example a time limit. Use `default` if it is not set.

    The number must be 1 or more.
    """
    value = _get_value(name)

    # Not set: use the default.
    if value == "":
        return default

    # Set: it must be a whole number, for example "60", not "sixty" or "1.5".
    if not value.isdecimal():
        raise RuntimeError(f"{name} must be a whole number, for example {default}. It is now: {value!r}")

    number = int(value)
    if number < 1:
        raise RuntimeError(f"{name} must be 1 or more. It is now: {number}")

    return number
