"""Check isolated v55.1.0 body edits against two independent case inventories."""

import re
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import skill_regression as gate

RELEASE = "ec6672eb25a18a869fbc171de4667ac609584c85"


def inventory(seed, references, rows, expand_negatives):
    affected = {seed}
    while True:
        size = len(affected)
        for owner, names in references.items():
            if names & affected:
                affected.add(owner)
        for row in rows.values():
            if expand_negatives or row["category"] != "negative":
                if affected.intersection(row["expected_skills"]):
                    affected.add(row["skill"])
        if size == len(affected):
            return {key for key, row in rows.items()
                    if affected.intersection([row["skill"], *row["expected_skills"]])}


def main():
    tree = gate.snapshot(RELEASE)
    files = gate.contents(tree)
    names = {m[1] for path in tree if (m := gate.CANONICAL.fullmatch(path))}
    rows = gate.cases(files[gate.CASES], names)
    references = {name: set() for name in names}
    for path, blob in files.items():
        if match := gate.SKILL.match(path):
            tokens = re.findall(r"[a-z0-9-]+", blob.lower().decode("latin1"))
            references[match[1]].update(names.intersection(tokens))

    totals = [0, 0]
    cheaper = 0
    print("skill,old_calls,body_calls,selected_case_ids")
    for name in sorted(names):
        old = inventory(name, references, rows, True)
        new = inventory(name, references, rows, False)
        # Substitute only Git reads. A trailing newline changes no named references.
        path = f"agent-plugins/skills/{name}/SKILL.md"
        edited = {**tree, path: "100644 blob synthetic"}
        bodies = {**files, path: files[path] + b"\n"}
        with patch.object(gate, "snapshot", side_effect=[tree, edited]), \
                patch.object(gate, "contents", side_effect=[files, bodies]):
            plan = gate.plan("v55.1.0", RELEASE, "synthetic")
        gate.require(plan["cases"].keys() == new <= old and plan["observations"] == 4 * len(new),
                     f"inventory mismatch for {name}")
        totals[0] += 4 * len(old)
        totals[1] += plan["observations"]
        cheaper += new < old
        ids = sorted(rows[key]["id"] for key in new)
        print(f"{name},{4 * len(old)},{plan['observations']},{' '.join(ids)}")
    print(f"{cheaper}/{len(names)} smaller plans, {totals[0]} -> {totals[1]} planned calls", file=sys.stderr)


if __name__ == "__main__":
    main()
