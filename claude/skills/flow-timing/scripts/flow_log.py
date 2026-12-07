"""Record and summarize the working time of a task in a plain-text timing.log.

Usage:
  python -I flow_log.py <task folder> start --session SESSION --stage STAGE --type TYPE [--create]
  python -I flow_log.py <task folder> end --stage STAGE [--session SESSION] [--type TYPE]
  python -I flow_log.py <task folder> open
  python -I flow_log.py <task folder> summary

TYPE is work, user (waiting for the user) or blocked (waiting for something else).
`end` closes the newest open stage with that name. It takes the session and type from the
`start` line unless given, and refuses when no such stage is open or when different sessions
have it open and none is named. A type given to `end` is the type that is counted. `open`
lists the open stages. `summary` totals minutes by type, session and stage and lists stages
that are still open. Times are local with their UTC offset. A leading `~` in the task folder is expanded.

Folders: `end`, `open` and `summary` never create anything. When the folder or its timing.log is
missing they refuse (exit 1) and print the resolved absolute path. `start` creates a missing folder
only when the path is absolute after `~` expansion, or when `--create` is given; a missing relative
path is refused, because it would land in the current directory. Pass the absolute task folder.
Lines are appended, never rewritten: `ISO8601 | session | stage | start|end | type`.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import io
import os
import sys

TYPES = ("work", "user", "blocked")
LOG_NAME = "timing.log"


def read_lines(path: str) -> list[str]:
    if not os.path.exists(path):
        return []
    with open(path, "rb") as handle:
        return handle.read().decode("utf-8-sig", "replace").splitlines()


def parse(line: str):
    """(time, session, stage, edge, type) for a valid line, else None."""
    parts = [part.strip() for part in line.split("|")]
    if len(parts) < 5 or parts[3] not in ("start", "end"):
        return None
    try:
        stamp = datetime.datetime.fromisoformat(parts[0])
        if stamp.tzinfo is None:
            stamp = stamp.astimezone()
    except (ValueError, OverflowError, OSError):  # an unparseable or out-of-range time is skipped
        return None
    return stamp, parts[1], parts[2], parts[3], parts[4]


def pair_stages(lines: list[str]):
    """Return (closed, opened). An end closes the newest open start of the same session and stage.

    closed: (started, ended, session, stage, type of the end line); opened: (started, session, stage, type).
    """
    opened: list[tuple] = []
    closed: list[tuple] = []
    for line in lines:
        row = parse(line)
        if row is None:
            continue
        stamp, session, stage, edge, kind = row
        if edge == "start":
            opened.append((stamp, session, stage, kind))
            continue
        for index in range(len(opened) - 1, -1, -1):
            if opened[index][1] == session and opened[index][2] == stage:
                closed.append((opened[index][0], stamp, session, stage, kind))
                del opened[index]
                break
    return closed, opened


def now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def clean(value: str) -> str:
    """Keep one field on one line and out of the separator."""
    return " ".join(value.replace("|", "/").split())


def append(path: str, session: str, stage: str, edge: str, kind: str) -> None:
    line = "%s | %s | %s | %s | %s\n" % (now(), clean(session), clean(stage), edge, kind)
    with open(path, "a", encoding="utf-8", newline="") as handle:
        handle.write(line)
    print(line.strip())


def is_absolute(folder: str) -> bool:
    """True for a path that names the same place from any current directory."""
    if not os.path.isabs(folder):
        return False
    return os.name != "nt" or bool(os.path.splitdrive(folder)[0])


def refuse_missing(folder: str, path: str) -> int:
    """Refuse a read command (end, open, summary) that has no log to read; nothing is created."""
    where = os.path.abspath(folder)
    if os.path.exists(folder) and not os.path.isdir(folder):
        print("refused: %s is not a folder; nothing was created. Pass the absolute task folder." % where)
    elif not os.path.isdir(folder):
        print("refused: task folder %s does not exist, so there is no %s; nothing was created. "
              "Check the path and pass the absolute task folder." % (where, LOG_NAME))
    else:
        print("refused: no %s in %s; nothing was created. Check the path and pass the absolute task folder; "
              "`start` creates the log." % (LOG_NAME, where))
    return 1


def prepare_start(folder: str, create: bool) -> int:
    """Make sure the folder for `start` exists, creating it only for an absolute path or --create."""
    where = os.path.abspath(folder)
    if os.path.isdir(folder):
        return 0
    if os.path.exists(folder):
        print("refused: %s is not a folder; nothing was created." % where)
        return 1
    if not (create or is_absolute(folder)):
        print("refused: task folder %r does not exist and is not an absolute path, so it would be created "
              "in the current directory as %s. Pass the absolute task folder, or add --create to create "
              "it there." % (folder, where))
        return 1
    os.makedirs(folder, exist_ok=True)
    return 0


def summary(path: str) -> int:
    lines = read_lines(path)
    rows = [row for row in map(parse, lines) if row]
    if not rows:
        print("timing.log has no valid lines")
        return 0
    closed, opened = pair_stages(lines)
    by_type: collections.Counter = collections.Counter()
    by_stage: collections.Counter = collections.Counter()
    by_session: collections.Counter = collections.Counter()
    for began, ended, session, stage, kind in closed:
        minutes = (ended - began).total_seconds() / 60
        by_type[kind] += minutes
        by_stage[(kind, session, stage)] += minutes
        by_session[(session, kind)] += minutes
    first, last = rows[0][0], rows[-1][0]
    print(f"span: {last - first}  ({first.isoformat()} .. {last.isoformat()})")
    print("by type, min:", {kind: round(value) for kind, value in by_type.items()})
    print("\nby session, min:")
    for (session, kind), minutes in sorted(by_session.items()):
        print(f"  {session:12} {kind:8} {round(minutes):5}")
    print("\nstages, min:")
    for (kind, session, stage), minutes in by_stage.most_common():
        print(f"  {kind:8} {round(minutes):5}  {session:12} {stage}")
    if opened:
        print("\nOPEN stages (close them):")
        for stamp, session, stage, kind in opened:
            print(f"  {stamp.isoformat()}  {session}  {stage}  {kind}")
    return 0


def entry_arguments(action: str, args: list[str]):
    starting = action == "start"
    parser = argparse.ArgumentParser(prog=f"flow_log.py <task folder> {action}", allow_abbrev=False)
    parser.add_argument("--session", required=starting)
    parser.add_argument("--stage", required=True)
    parser.add_argument("--type", choices=TYPES, required=starting)
    if starting:
        parser.add_argument("--create", action="store_true",
                            help="create a missing relative task folder in the current directory")
    values = parser.parse_args(args)
    return values.session, values.stage, values.type, getattr(values, "create", False)


def main(argv: list[str]) -> int:
    if len(argv) > 1 and argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0
    if len(argv) < 3 or argv[2] not in ("start", "end", "open", "summary"):
        print(__doc__)
        return 2
    folder, action = os.path.expanduser(argv[1]), argv[2]
    path = os.path.join(folder, LOG_NAME)
    if action in ("start", "end"):
        want_session, stage, requested, create = entry_arguments(action, argv[3:])
    if action == "start":
        refused = prepare_start(folder, create)
        if refused:
            return refused
        append(path, want_session, stage, "start", requested)
        return 0
    if not os.path.isfile(path):
        return refuse_missing(folder, path)
    if action == "summary":
        return summary(path)
    _, opened = pair_stages(read_lines(path))
    if action == "open":
        for _, session, stage, kind in opened:
            print("%s | %s | %s" % (session, stage, kind))
        return 0
    found = [item for item in opened
             if item[2] == clean(stage) and (want_session is None or item[1] == clean(want_session))]
    if not found:
        print("no open stage %r%s" % (stage, " of " + want_session if want_session else ""))
        return 1
    sessions = sorted({item[1] for item in found})
    if len(sessions) > 1:
        print("several sessions have %r open: %s; name the session" % (stage, ", ".join(sessions)))
        return 1
    _, session, _, kind = found[-1]
    append(path, session, stage, "end", requested or kind)
    return 0


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.exit(main(sys.argv))
