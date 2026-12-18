"""aicookbook.logs: set up logs so every line shows the app name and the request ID.

Public functions:
    setup_logging(app_name, level="INFO")   call once, at the start of the app
    start_request(request_id=None)          call at the start of each request

Internal function (other aicookbook modules use it, apps do not):
    _get_request_id()   the request ID of the current request, or "-"

A request ID is a short text that is the same in every log line of one request.
With it, you can find all the lines of one request, even when many requests run at once.

Example:
    import logging
    from aicookbook.logs import setup_logging, start_request

    setup_logging("my-agent-app")
    start_request()
    logging.getLogger(__name__).info("Searching documents")

Output:
    2026-12-15 10:30:01,123 INFO [my-agent-app] [3f2a...] my_module: Searching documents
"""

import contextvars
import logging
import uuid


# ---- Part 1: where the request ID is kept ----
# A ContextVar keeps one value for each request, even when many requests run at the
# same time (in threads or with asyncio). "-" means "no request started yet".
_current_request_id = contextvars.ContextVar("aicookbook_request_id", default="-")

# The app name is the same for the whole app, so a plain module variable is enough.
# setup_logging() sets it.
_app_name = "-"


# ---- Part 2: the request ID functions ----

def start_request(request_id=None):
    """Set the request ID for the current request, and return it.

    If `request_id` is not given, a new random ID is made.
    Use the given ID when the caller already has one, for example from a web request header.

    Example:
        request_id = start_request()
    """
    # Make a new ID if the caller did not give one.
    if request_id is None:
        request_id = str(uuid.uuid4())

    # Keep it for this request only.
    _current_request_id.set(request_id)
    return request_id


def _get_request_id():
    """Return the request ID of the current request, or "-" if no request started."""
    return _current_request_id.get()


# ---- Part 3: set up the logs ----

def _add_app_and_request_id(record):
    """Add the app name and the request ID to one log line. Runs for every line, just before it is printed.

    Returning True lets the line through. (A logging "filter" can also hide lines.)
    """
    record.app_name = _app_name
    record.request_id = _get_request_id()
    return True


def setup_logging(app_name, level="INFO"):
    """Set up logs so every line shows the time, the level, the app name and the request ID.

    Call it once, at the start of the app. Calling it again replaces the old setup,
    so log lines are never printed twice.

    `level` is the lowest level to show: "DEBUG", "INFO", "WARNING" or "ERROR".

    Example:
        setup_logging("my-agent-app", level="INFO")
    """

    # Keep the app name, so _add_app_and_request_id() can put it on every line.
    global _app_name
    _app_name = app_name

    # A handler prints log lines. This one prints them to the screen (standard error).
    handler = logging.StreamHandler()
    handler.addFilter(_add_app_and_request_id)

    # The format of each line.
    line_format = "%(asctime)s %(levelname)s [%(app_name)s] [%(request_id)s] %(name)s: %(message)s"
    handler.setFormatter(logging.Formatter(line_format))

    # Replace any earlier setup (force=True), so lines are not printed twice.
    logging.basicConfig(level=level, handlers=[handler], force=True)
