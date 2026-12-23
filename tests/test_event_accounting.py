"""Synthetic native event streams for narrow Claude accounting recovery."""

import copy
import unittest

from scripts.skill_regression import claude_interleaved_read_inputs


def usage(fresh, creation, read):
    return dict(input_tokens=fresh, cache_creation_input_tokens=creation,
                cache_read_input_tokens=read)


def fixture():
    events = []

    def user(block, **extra):
        events.append(dict(type="user", message=dict(content=[block]), **extra))

    def assistant(request, counts, block):
        number = len(events)
        events.append(dict(type="assistant", request_id=f"request-{request}",
                           uuid=f"00000000-0000-4000-8000-{number:012x}",
                           timestamp=f"2026-01-01T00:00:{number:02d}+00:00",
                           message=dict(id=f"message-{request}", usage=counts.copy(), content=[block])))

    def tool(name, identifier):
        return dict(type="tool_use", name=name, id=identifier)

    def receipt(identifier):
        user(dict(type="tool_result", tool_use_id=identifier, is_error=False))

    one, two, three = usage(2, 3, 5), usage(4, 6, 8), usage(7, 9, 11)
    user(dict(type="text", text="prompt"))
    assistant(1, one, tool("Skill", "skill-1"))
    receipt("skill-1")
    user(dict(type="text", text="skill content"), isSynthetic=True)
    assistant(2, two, dict(type="thinking"))
    assistant(2, two, tool("Read", "read-1"))
    receipt("read-1")
    assistant(2, two, tool("Read", "read-2"))
    receipt("read-2")
    assistant(2, two, tool("Read", "read-3"))
    receipt("read-3")
    assistant(3, three, dict(type="thinking"))
    assistant(3, three, dict(type="text", text="answer"))
    events.append(dict(type="result", subtype="success", usage=dict(usage(13, 18, 24), output_tokens=15)))
    totals = dict(inputTokens=55, createdInputTokens=18, cachedInputTokens=24, outputTokens=15)
    return events, totals


class EventAccounting(unittest.TestCase):
    def test_interleaving_and_split_blocks_count_each_request_once(self):
        events, totals = fixture()
        before = copy.deepcopy(events)
        self.assertEqual(claude_interleaved_read_inputs(events, totals), [
            dict(input_tokens=10, cache_read_tokens=5),
            dict(input_tokens=18, cache_read_tokens=8),
            dict(input_tokens=27, cache_read_tokens=11),
        ])
        self.assertEqual(before, events)

    def test_rejects_bad_request_identity_usage_and_order(self):
        for index, field, value in (
            (7, "request_id", "wrong-request"), (7, "uuid", "invalid"),
            (7, "timestamp", "2025-01-01T00:00:00Z"),
            (7, "timestamp", "2026-01-01T00:00:07"), (7, "uuid", "00000000-0000-4000-8000-000000000005"),
            (11, "request_id", "request-1"),
        ):
            events, totals = fixture()
            events[index][field] = value
            with self.subTest(index=index, field=field), self.assertRaises(ValueError):
                claude_interleaved_read_inputs(events, totals)
        for index, field, value in ((7, "id", "new-message"), (11, "id", "message-1"),
                                    (7, "usage", usage(4, 7, 7)), (7, "usage", usage(True, 6, 8)),
                                    (7, "usage", usage(-1, 6, 8)), (7, "usage", usage(4, 6, 2**31))):
            events, totals = fixture()
            events[index]["message"][field] = value
            with self.subTest(index=index, field=field), self.assertRaises(ValueError):
                claude_interleaved_read_inputs(events, totals)

    def test_rejects_other_tool_flow_or_malformed_blocks(self):
        for index, field, value in ((6, "tool_use_id", "wrong"), (6, "is_error", True),
                                    (6, "is_error", 0), (7, "name", "Skill"), (7, "id", "read-1"),
                                    (7, "type", "thinking")):
            events, totals = fixture()
            events[index]["message"]["content"][0][field] = value
            with self.subTest(index=index, field=field), self.assertRaises(ValueError):
                claude_interleaved_read_inputs(events, totals)
        events, totals = fixture()
        events[7]["message"]["content"].append(dict(type="text"))
        with self.assertRaises(ValueError):
            claude_interleaved_read_inputs(events, totals)
        for index in (0, 3, 6, 7, 10, 13):
            events, totals = fixture()
            del events[index]
            with self.subTest(missing=index), self.assertRaises(ValueError):
                claude_interleaved_read_inputs(events, totals)

    def test_terminal_and_native_totals_must_reconcile_independently(self):
        for name in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"):
            events, totals = fixture()
            events[-1]["usage"][name] += 1
            with self.subTest(terminal=name), self.assertRaises(ValueError):
                claude_interleaved_read_inputs(events, totals)
        for name in ("inputTokens", "createdInputTokens", "cachedInputTokens", "outputTokens"):
            events, totals = fixture()
            totals[name] += 1
            with self.subTest(total=name), self.assertRaises(ValueError):
                claude_interleaved_read_inputs(events, totals)
        events, totals = fixture()
        events.append(copy.deepcopy(events[-1]))
        with self.assertRaises(ValueError):
            claude_interleaved_read_inputs(events, totals)
        events, totals = fixture()
        events[-1]["subtype"] = "error"
        with self.assertRaises(ValueError):
            claude_interleaved_read_inputs(events, totals)

    def test_fallback_requires_real_interleaving(self):
        events, totals = fixture()
        del events[7:11]
        with self.assertRaisesRegex(ValueError, "no completed interleaved"):
            claude_interleaved_read_inputs(events, totals)


if __name__ == "__main__":
    unittest.main()
