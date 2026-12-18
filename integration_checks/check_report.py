"""integration_checks/check_report.py: run one real check in its own trace, and print the results.

Every check script uses it:
    run_check(name, check_function, in_trace=True)   runs one check, prints PASS or FAIL, returns the trace ID
    print_report()                    prints how many checks passed, returns the number that failed

A check function takes no arguments. It returns a short text that says what it saw.
It raises an error when the check fails.
"""

import time

from aicookbook.tracing import get_trace_id, trace_request


# ---- Part 1: where the results are kept ----

# One dict for each check that ran: {"name", "status", "seconds", "detail"}.
results = []

# Long error texts are cut to this length, so the table stays readable.
MAX_DETAIL_LENGTH = 300


# ---- Part 2: run one check ----

def _run_and_catch(check_function):
    """Run the check function. Return ("PASS", its text) or ("FAIL", the error)."""
    # We catch every kind of error on purpose: one failing check must not stop the others.
    try:
        detail = check_function()
        return "PASS", detail
    except Exception as error:
        return "FAIL", f"{type(error).__name__}: {error}"


def run_check(name, check_function, in_trace=True):
    """Run one check. Record PASS or FAIL. Return the trace ID (None when in_trace is False).

    in_trace=False: do not start a trace for the check. Use it when the check
    starts its own traces, for example run_evaluation() makes one trace for each case.
    """
    start_time = time.perf_counter()
    trace_id = None

    if in_trace:
        with trace_request(f"check: {name}"):
            trace_id = get_trace_id()
            status, detail = _run_and_catch(check_function)
    else:
        status, detail = _run_and_catch(check_function)

    seconds = time.perf_counter() - start_time
    detail = str(detail)[:MAX_DETAIL_LENGTH]
    results.append({"name": name, "status": status, "seconds": seconds, "detail": detail})
    print(f"{status}  {name}  ({seconds:.1f} s)  {detail}")
    return trace_id


# ---- Part 3: the summary ----

def print_report():
    """Print how many checks passed and list the ones that failed. Return the number that failed."""
    failed = []
    for result in results:
        if result["status"] == "FAIL":
            failed.append(result)

    passed_count = len(results) - len(failed)
    print()
    print(f"{passed_count} of {len(results)} checks passed.")
    for result in failed:
        print(f"  FAIL  {result['name']}: {result['detail']}")
    return len(failed)
