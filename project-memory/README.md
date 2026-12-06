# Local review memory

[MEMORY.md](notes/MEMORY.md) is the index for the project’s verified review lessons. Each note records the revision, source and conditions under which the observation holds. Check the current run and its evidence before applying a lesson. Publication still requires the bound review records and the coordinator’s approval.

Codex sessions in the Orca worktree receive the search entry point from the root `AGENTS.md`. Run from the worktree root with Python 3.10 or later.

```powershell
python -I -B project-memory/search.py 'SessionEnd hook timeout clamp'
python -I -B project-memory/search.py -- 'Почему таймаут обработчика завершения сессии ограничен тремя секундами?'
python -I -B project-memory/search.py --method bm25 'The green test output is visually identical after converting LF to CRLF.'
```

The default matches Unicode-normalized terms in names and descriptions. Use BM25 on the note body as a follow-up when different wording produces no useful result. Each call defaults to three complete notes and a 4,096-byte UTF-8 note budget. `context_bytes` counts note text only. An empty `results` list means there was no match within the chosen limits.

The tool reads one note directory and deduplicates matching bodies after normalization. For queries containing Russian letters (`а` through `я` or `ё`, in either case), it loads `notes/search-ru.json` to add curated term prefixes. During that load, it reports invalid dictionary keys and skips valid filenames for removed notes. The dictionary covers the review vocabulary represented in the corpus.

Each note retains its provenance. Local archive sources use `local-evidence/sha256/<digest>` identifiers. Corroborating a cited archive requires access to the matching artifact. The tool uses Python’s standard library.
