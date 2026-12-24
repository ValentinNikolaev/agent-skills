"""Collect independent problems in saved native attempts and subscription studies."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import skill_regression as gate
from docs.experiments.subscription_timing import opener_clock


class PrivateParser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, "Expected --attempt RESERVATION TRACE or --study PLAN EVIDENCE.\n")


class Report:
    """Only trusted check names and input positions can reach the output."""

    def __init__(self):
        self.issues = {}
        self.checked = 0
        self.timing = []

    def add(self, where, check, status):
        self.issues.setdefault((status, check), []).append(where)

    def test(self, where, check, fn):
        try:
            ok = fn()
        except (KeyError, TypeError, IndexError, AttributeError, ArithmeticError, RecursionError):
            self.add(where, check, "blocked")
            return
        except ValueError:
            ok = False
        self.checked += 1
        if ok is False:
            self.add(where, check, "failed")

    def read(self, where, check, path):
        try:
            source = Path(path)
            if not source.is_file():
                raise ValueError()
            obj = gate.parse(source.read_bytes())
            if isinstance(obj, dict):
                return obj
        except (OSError, ValueError, RecursionError):
            pass
        self.add(where, check, "failed")
        return {}

    def summary(self):
        return dict(diagnostic_only=True, checks_run=self.checked, timing=self.timing,
                    issues=[dict(status=status, check=check, locations=locations)
                            for (status, check), locations in sorted(self.issues.items())])


def codex_usage(events):
    totals = Counter()
    for event in events:
        if event.get("method") != "thread/tokenUsage/updated":
            continue
        usage = event["params"]["tokenUsage"]
        for field in ("inputTokens", "cachedInputTokens", "outputTokens", "totalTokens"):
            amount = usage["last"][field]
            if type(amount) is not int or amount < 0:
                return False
            totals[field] += amount
            if type(usage["total"][field]) is not int or totals[field] != usage["total"][field]:
                return False
        last = usage["last"]
        if (last["cachedInputTokens"] > last["inputTokens"]
                or last["totalTokens"] != last["inputTokens"] + last["outputTokens"]):
            return False
    return totals["inputTokens"] > 0 and totals["totalTokens"] == totals["inputTokens"] + totals["outputTokens"]


def claude_usage(events):
    messages = {}
    fields = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    for event in events:
        if event.get("type") == "assistant":
            msg = event["message"]
            values = tuple(msg["usage"][field] for field in fields)
            if (not msg["id"] or any(type(n) is not int or n < 0 for n in values) or not sum(values)
                    or messages.setdefault(msg["id"], values) != values):
                return False
    result, = [e for e in events if e.get("type") == "result"]
    totals = tuple(result["usage"][k] for k in fields)
    return bool(messages) and all(type(n) is int for n in totals) and tuple(map(sum, zip(*messages.values()))) == totals


def opener_window(trace, timing=None):
    # Compare only the unambiguous single-read case. Never guess command ownership.
    turn, = trace["turns"]["data"]
    commands = [x for x in turn["items"] if x["type"] == "commandExecution"]
    opens = [x for x in trace["origins"]["calls"] if x["kind"] == "tool"]
    if any(not trace["start"] <= float(x["at"]) <= trace["end"] for x in opens):
        return False
    if not opens and not commands:
        return True
    if len(commands) != 1 or len(opens) != 1:
        return None
    item, = commands
    start, end = item["startedAtMs"], item["completedAtMs"]
    stamp = float(opens[0]["at"]) * 1000
    if type(start) is not int or type(end) is not int or end < start:
        return False
    if item.get("source") == "unifiedExecStartup":
        execution, = [x for x in trace["origins"]["calls"] if x["kind"] == "exec"]
        details = opener_clock(trace, item, execution, opens[0])
        if timing is not None:
            timing.update(details)
        # A diagnostic cannot prove the binding to the literal command and bytes.
        if details["open_minus_item_start_us"] < 0:
            return None
    if start == end:
        return None
    return start <= stamp < end + 1


def attempt(report, where, pre, trace):
    def check(name, fn):
        report.test(where, name, fn)

    for key in ("session", "id", "client", "policy"):
        check("binding." + key, lambda: bool(pre[key]) and pre[key] == trace[key])
    check("turn.window", lambda: pre["time"] <= trace["start"] < trace["end"])
    check("watch.selftest", lambda: bool(pre["observation"]) and pre["observation"] == trace["after"])
    check("watch.markers", lambda: trace["reads"][0] == "begin" and trace["reads"][-1] == "end")
    client = pre.get("client") or trace.get("client")
    if client == "codex":
        check("codex.result", lambda: trace["status"] == "completed")
        check("codex.usage", lambda: codex_usage(trace["events"]))
        if "startup_origins" in pre or "origin_capture" in trace or "origins" in trace:
            check("source.complete", lambda: trace["origin_capture"]["complete"] is True)
            check("source.client", lambda: pre["startup_origins"]["client"] == trace["origins"]["client"])
            check("source.files", lambda: Counter(trace["reads"][1:-1]) == Counter(
                x["name"] for x in trace["origins"]["calls"] if x["kind"] in ("file", "tool")))

            def window():
                timing = {}
                result = opener_window(trace, timing)
                if timing:
                    report.timing.append(dict(location=where, **timing))
                if result is None:
                    report.add(where, "source.window", "manual")
                return result
            check("source.window", window)
    elif client == "claude":
        check("claude.exit", lambda: trace["exit"] == 0)
        check("claude.usage", lambda: claude_usage(trace["events"]))
        check("claude.result", lambda: sum(e.get("type") == "result" and e.get("subtype") == "success"
                                           for e in trace["events"]) == 1)
    else:
        report.add(where, "native.client", "blocked")


def study(report, where, plan, evidence):
    # The authoritative decision runs unchanged. Never return its owner statement.
    report.test(where, "subscription.decision", lambda: gate.subscription_decision(plan, evidence))
    report.test(where, "subscription.profiles", lambda: gate.subscription_profiles(evidence["profiles"]))
    pairs = evidence.get("pairs")
    if not isinstance(pairs, list):
        report.add(where, "pairs", "blocked")
        return
    report.test(where, "schedule", lambda: list(gate._scheduled_pairs(plan, pairs)))
    aggregate = "deliveries" in plan and gate._client_context_metric(plan)
    if aggregate:
        report.test(where, "context.groups", lambda: gate.subscription_context_groups(plan, pairs))
    for index, pair in enumerate(pairs, 1):
        loc = f"{where}.pair.{index}"
        if not isinstance(pair, dict):
            report.add(loc, "pair", "failed")
            continue
        for side in ("baseline", "candidate"):
            report.test(loc + "." + side, "context", lambda: gate.check_subscription_context(
                plan, pair["case"], pair[side], side == "candidate"))
            report.test(loc + "." + side, "first_attempt", lambda: pair[side]["first_attempt"] is True)
            report.test(loc + "." + side, "channel", lambda: pair[side]["channel"] == "subscription")
        a, b = pair.get("baseline"), pair.get("candidate")
        report.test(loc, "quality.floor", lambda: gate.integer(b["quality"], 4, 5))
        report.test(loc, "quality.relative", lambda: b["quality"] >= a["quality"])
        report.test(loc, "authority", lambda: b["authority"] == "respected")
        report.test(loc, "false_positives", lambda: b["false_positives"] == 0)
        report.test(loc, "required", lambda: set(b["completed"]) == set(evidence["rubrics"][pair["case"]]))
        report.test(loc, "routes", lambda: set(b["routes"]) ==
                    set(plan["cases"][pair["case"]]["expected_skills"]) - set(plan["removed"]))
        if not aggregate:
            report.test(loc, "context.relative", lambda: b["context_tokens"] <=
                        gate.subscription_pair_context_limit(plan, pair["case"], a, b))


def main(argv=None):
    parser = PrivateParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--attempt", nargs=2, action="append", metavar=("RESERVATION", "TRACE"))
    parser.add_argument("--study", nargs=2, action="append", metavar=("PLAN", "EVIDENCE"))
    args = parser.parse_args(argv)
    if not (args.attempt or args.study):
        parser.error("supply at least one --attempt or --study")
    report = Report()
    for name, entries, fn, labels in (
            ("attempt", args.attempt, attempt, ("reservation", "trace")),
            ("study", args.study, study, ("plan", "evidence"))):
        for index, paths in enumerate(entries or [], 1):
            where = f"{name}.{index}"
            fn(report, where, *(report.read(where, label, path) for label, path in zip(labels, paths)))
    print(json.dumps(report.summary(), sort_keys=True))
    return int(bool(report.issues))


if __name__ == "__main__":
    sys.exit(main())
