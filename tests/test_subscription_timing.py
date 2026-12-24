"""Clock boundaries for a matched command, independently of release authority."""

import copy
import unittest

from docs.experiments import subscription_diagnostics as diag
from docs.experiments.subscription_timing import opener_clock


class OpenerClock(unittest.TestCase):
    def setUp(self):
        self.item = dict(type="commandExecution", source="unifiedExecStartup", id="a", processId="42",
                         command="cat /sample", status="completed", exitCode=0,
                         startedAtMs=3001, completedAtMs=3002, durationMs=0)
        first = dict(self.item, status="inProgress", completedAtMs=None, exitCode=None, durationMs=None)
        events = [dict(method="item/started", params=dict(threadId="s", turnId="t", item=first, startedAtMs=3001)),
                  dict(method="item/completed", params=dict(threadId="s", turnId="t",
                                                            item=copy.deepcopy(self.item), completedAtMs=3002))]
        self.launch = dict(kind="exec", site="cat-execve", tid=32, at="2.989288")
        self.read = dict(kind="tool", site="cat", tid=32, at="2.994113")
        items = [dict(type="userMessage", completedAtMs=2100), self.item]
        self.trace = dict(start=2, end=4, session="s", turn="t", events=events,
                          turns=dict(data=[dict(items=items)]), origins=dict(calls=[self.launch, self.read]))

    def measure(self):
        return opener_clock(self.trace, self.item, self.launch, self.read)

    def test_pre_notification_read_is_manual_in_the_public_report(self):
        timing = {}
        self.assertIsNone(diag.opener_window(self.trace, timing))
        self.assertEqual(timing, dict(item_span_ms=1, exec_to_open_us=4825, open_minus_item_start_us=-6887))
        self.assertNotIn("sample", str(timing))

    def test_zero_duration_cannot_extend_completion_even_when_stamps_coincide(self):
        self.item["completedAtMs"] = 3001
        self.read["at"] = "3.001999"
        self.assertEqual(self.measure()["open_minus_item_start_us"], 999)
        self.read["at"] = "3.002000"
        with self.assertRaises(ValueError):
            self.measure()

    def test_early_requires_native_binding(self):
        for key, value in (("source", "other"), ("processId", ""), ("status", "failed"),
                           ("durationMs", False), ("startedAtMs", 3002), ("command", "cat /different")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                opener_clock(self.trace, dict(self.item, **{key: value}), self.launch, self.read)

    def test_missing_duplicate_reversed_or_mismatched_event(self):
        events = self.trace["events"]
        for alternate in (events[:1], events + events, events[::-1]):
            with self.assertRaises(ValueError):
                opener_clock(dict(self.trace, events=alternate), self.item, self.launch, self.read)
        events[0]["params"]["threadId"] = "other"
        with self.assertRaises(ValueError):
            self.measure()

    def test_wrong_actor_or_out_of_turn_is_rejected(self):
        for update in (dict(at="1.999999"), dict(at="2.050000"), dict(at="2.994113"),
                       dict(tid=33), dict(at="NaN"), dict(site="other")):
            with self.subTest(update=update), self.assertRaises(ValueError):
                opener_clock(self.trace, self.item, dict(self.launch, **update), self.read)
