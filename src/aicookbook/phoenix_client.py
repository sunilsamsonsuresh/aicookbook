"""aicookbook.phoenix_client: make one Phoenix client and share it. Internal: apps do not use this file.

prompts.py, feedback.py, tracing.py (get_trace_cost) and evaluation.py (judge_answers)
all talk to the Phoenix server through this one client.

Tracing (setup_tracing) does not use it: it sends spans with OpenTelemetry instead.

Settings (environment variables):
    PHOENIX_COLLECTOR_ENDPOINT   for example http://localhost:6006
    PHOENIX_API_KEY              only if your Phoenix has sign-in turned on. Never put it in a file

Needs the [llmops] extra: pip install "aicookbook[llmops]"
"""

import threading

from aicookbook.settings import _read_setting

# The Phoenix client library is optional (the [llmops] extra).
# If it is missing, "import aicookbook.phoenix_client" still works.
try:
    from phoenix.client import Client
except ImportError:
    Client = None


# ---- Part 1: fixed values ----

INSTALL_MESSAGE = 'This needs the Phoenix client. Install it with: pip install "aicookbook[llmops]"'

# The one shared client. It is made on the first call.
_phoenix_client = None
_client_lock = threading.Lock()


# ---- Part 2: the shared client ----

def _get_phoenix_client():
    """Return the Phoenix client. It is made once and shared."""
    global _phoenix_client

    if Client is None:
        raise ImportError(INSTALL_MESSAGE)

    # Check the setting first, so a missing setting gives our clear error message.
    _read_setting("PHOENIX_COLLECTOR_ENDPOINT")

    # The lock stops two threads from making two clients at the same time.
    with _client_lock:
        if _phoenix_client is None:
            # Client() reads PHOENIX_COLLECTOR_ENDPOINT and PHOENIX_API_KEY itself,
            # so the key never passes through our code.
            _phoenix_client = Client()

    return _phoenix_client
