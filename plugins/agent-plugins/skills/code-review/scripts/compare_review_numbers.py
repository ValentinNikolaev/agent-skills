"""Compare observed numeric outputs to independently established expectations."""

import argparse
import json
import sys
from decimal import Decimal, InvalidOperation


def compare(rows):
    if not isinstance(rows, list):
        raise ValueError("expected a JSON array of observations")
    mismatches = []
    for index, row in enumerate(rows, start=1):
        fields = ("location", "input", "basis", "expected", "actual")
        if not isinstance(row, dict) or any(
            not isinstance(row.get(field), str) or not row[field].strip() for field in fields
        ):
            raise ValueError(f"row {index} needs nonempty strings for {', '.join(fields)}")
        try:
            expected = Decimal(row["expected"])
            actual = Decimal(row["actual"])
        except (ValueError, InvalidOperation) as error:
            raise ValueError(f"row {index} contains an invalid decimal number") from error
        if not expected.is_finite() or not actual.is_finite():
            raise ValueError(f"row {index} needs finite decimal numbers")
        if expected != actual:
            mismatches.append({field: row[field] for field in fields})
    return {"checked": len(rows), "mismatches": mismatches}


def main():
    parser = argparse.ArgumentParser(
        description="Read a JSON array from stdin and report exact finite decimal mismatches."
    )
    parser.parse_args()
    try:
        result = compare(json.load(sys.stdin))
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    # python -I ignores PYTHONUTF8 and PYTHONIOENCODING, so set the encodings here.
    getattr(sys.stdin, "reconfigure", lambda **_: None)(encoding="utf-8-sig")
    for _stream in (sys.stdout, sys.stderr):
        getattr(_stream, "reconfigure", lambda **_: None)(encoding="utf-8", errors="replace")
    sys.exit(main())
