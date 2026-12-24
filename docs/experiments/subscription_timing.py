"""Check timing of an already matched Codex command and skill read."""

import re
from decimal import Decimal


def micros(stamp):
    if not isinstance(stamp, str) or not re.fullmatch(r"[0-9]{1,12}\.[0-9]{6}", stamp):
        raise ValueError("expected syscall timestamp in seconds with six decimals")
    return int(stamp.replace(".", ""))


def opener_clock(trace, item, execution, opening):
    """Check time only. The caller must independently verify argv, identity and bytes."""
    lo, hi = item["startedAtMs"], item["completedAtMs"]
    if type(lo) is not int or type(hi) is not int or not 0 <= lo <= hi:
        raise ValueError("invalid native item timestamps")
    if (execution["kind"] != "exec" or execution["site"] != "cat-execve"
            or opening["kind"] != "tool" or opening["site"] != "cat"
            or type(execution["tid"]) is not int or execution["tid"] <= 0
            or type(opening["tid"]) is not int or execution["tid"] != opening["tid"]):
        raise ValueError("unmatched opener")
    start, opened = micros(execution["at"]), micros(opening["at"])
    if any(type(trace[k]) not in (int, float) for k in ("start", "end")):
        raise ValueError("invalid turn endpoints")
    begin, end = (Decimal(str(trace[k])) * 1_000_000 for k in ("start", "end"))
    # Native millisecond timestamps denote buckets. The upper endpoint is exclusive.
    if not (begin.is_finite() and end.is_finite() and begin <= start < opened <= end
            and opened < (hi + 1) * 1000 and begin < (lo + 1) * 1000 and hi * 1000 <= end):
        raise ValueError("outside command completion or turn")
    if opened < lo * 1000:
        # In Codex 0.177.4 unified exec can launch the process before publishing Begin.
        # Neither the item span nor durationMs measures the interval from execve.
        if (item["source"] != "unifiedExecStartup" or item["type"] != "commandExecution"
                or item["status"] != "completed" or item["exitCode"] != 0
                or not isinstance(item["processId"], str) or not item["processId"]
                or type(item["durationMs"]) is not int or item["durationMs"] < 0):
            raise ValueError("unverified early open")
        turn, = trace["turns"]["data"]
        user, = [x for x in turn["items"] if x["type"] == "userMessage"]
        sent = user["completedAtMs"]
        if (type(sent) is not int or not begin < (sent + 1) * 1000 or sent * 1000 > start
                or turn["items"].count(item) != 1 or turn["items"].index(user) >= turn["items"].index(item)):
            raise ValueError("missing prior request")
        events = [e for e in trace["events"] if e.get("method") in ("item/started", "item/completed")
                  and e["params"]["item"]["id"] == item["id"]]
        if [e["method"] for e in events] != ["item/started", "item/completed"]:
            raise ValueError("unmatched item events")
        first, last = (e["params"] for e in events)
        if (any(p["threadId"] != trace["session"] or p["turnId"] != trace["turn"] for p in (first, last))
                or first["startedAtMs"] != lo or last["completedAtMs"] != hi or last["item"] != item
                or any(first["item"][k] != item[k] for k in
                       ("type", "source", "command", "processId", "startedAtMs"))):
            raise ValueError("conflicting command identity")
    return dict(item_span_ms=hi - lo, exec_to_open_us=opened - start,
                open_minus_item_start_us=opened - lo * 1000)
