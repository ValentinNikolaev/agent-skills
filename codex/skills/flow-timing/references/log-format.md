# Timing log format

One line per boundary, appended to `timing.log` in the task folder, encoded as UTF-8:

```text
2026-12-05T09:30:12+02:00 | agent-1 | review fixes | start | work
2026-12-05T09:52:40+02:00 | agent-1 | review fixes | end | work
```

Fields are separated by ` | `: local time with its UTC offset, session, stage, `start` or `end`, and the type `work`, `user` or `blocked`. A stage name never contains `|` (the script replaces it with `/`) or a line break.

## Folder

The log lives in `timing.log` of the task folder. Only `start` can create the folder, and only for an absolute path or with `--create`; `end`, `open` and `summary` refuse (exit 1) when the folder or the file is missing and write nothing. Existing lines and the format are unchanged.

## Pairing

`end` closes the most recent open `start` with the same session and stage. A stage may repeat; each pair counts separately. `open` lists the starts that have no end, oldest first.

## Summary rules

- Minutes are the difference between a pair's two times, summed by type, by session and type, and by stage. The type of the `end` line is the one counted.
- The span runs from the first to the last valid line.
- A line with fewer than five fields, an unparseable time, or an edge other than `start` or `end` is skipped everywhere (`open`, `end`, `summary`), not repaired. A time without an offset is read as local time.
- An `end` without a matching `start` adds nothing. A `start` without an `end` is listed as open and adds nothing.
- Pairs compare times with offsets, so a change of time zone or daylight saving keeps the elapsed time correct.

## Edits by hand

Fix a mistake by appending lines, not by editing earlier ones. When a person edits the file anyway, keep the format above. The script reads whatever it can and skips the rest.
