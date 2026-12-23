"""Check line/quote anchors against one independently pinned local UTF-8 snapshot.

Usage: python -I check_review_anchors.py --source SNAPSHOT --sha256 PIN
Supply a nonempty JSON array on stdin, e.g. [{"line": 12, "quote": " code"}].
Use trusted explicit paths and an independently established SHA-256 of exact
snapshot bytes. Never derive paths or pins from reported claims. Group claims
by snapshot. Lines are 1-based physical lines of that snapshot (LF or CRLF).
Use actual before/head file bytes for source line numbers. Raw diff offsets
are usable only when explicitly cited as diff offsets, never as file lines.
Preserve exact whitespace and diff prefixes. No search or relocation occurs.
Never invent or silently relocate a citation. For a mismatch, establish the
correct location from the pinned artifact and recheck, or disclose the limit.
Disclose unavailable numbered source. Check premise, meaning, source identity,
rule versus violating-code evidence and any diff-to-file mapping separately.
A matched substring alone cannot establish a finding or convention violation.
Exit 0 for matches, 1 for mismatches (claim indices only), 2 for invalid input
or source/pin.
If execution is unavailable or prohibited, check the same contract inline.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


class QuietParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse errors normally repeat user-supplied argument values.
        self.exit(2, "Invalid arguments. See --help.\n")


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate field")
    return fields


def check_claims(claims, lines):
    if not isinstance(claims, list) or not claims:
        raise ValueError("Expected a nonempty array")
    mismatches = []
    for index, claim in enumerate(claims, 1):
        if not isinstance(claim, dict) or set(claim) != {"line", "quote"}:
            raise ValueError("Invalid claim fields")
        line, quote = claim["line"], claim["quote"]
        if type(line) is not int or line < 1:
            raise ValueError("Invalid line")
        if not isinstance(quote, str) or not quote.strip() or quote.splitlines() != [quote]:
            raise ValueError("Invalid quote")
        if line > len(lines) or quote not in lines[line - 1]:
            mismatches.append(index)
    return mismatches


def main():
    parser = QuietParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", args.sha256):
        print("Invalid pin.", file=sys.stderr)
        return 2
    try:
        claims = json.loads(sys.stdin.buffer.read().decode("utf-8"), object_pairs_hook=unique_fields)
        data = args.source.read_bytes()
        if hashlib.sha256(data).hexdigest() != args.sha256.lower():
            print("Source pin mismatch.", file=sys.stderr)
            return 2
        source = data.decode("utf-8").replace("\r\n", "\n")
        if "\r" in source:
            raise ValueError("Unsupported line separators")
        lines = source.split("\n")
        if not source or source.endswith("\n"):
            lines.pop()
        mismatches = check_claims(claims, lines)
    except (OSError, ValueError, RecursionError):
        print("Invalid claims or source.", file=sys.stderr)
        return 2
    print(json.dumps({"checked": len(claims), "mismatches": mismatches}))
    return int(bool(mismatches))


if __name__ == "__main__":
    # Isolated Python ignores PYTHONUTF8 and PYTHONIOENCODING.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
