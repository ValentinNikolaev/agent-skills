"""Retrieve bounded project notes from one local memory root."""

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import unicodedata


STOP_WORDS = set(
    "a an and are as at be but by for from had has have how i in is it its of on or "
    "should that the their there these this to use was what when where which who "
    "why will with would can do does if after before about whether my we you "
    "а без в где для до и из как к ли на не о по при с что это".split()
)


def terms(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return [word for word in re.findall(r"[^\W_]+", normalized) if word not in STOP_WORDS]


def russian_prefixes(root, filenames):
    path = root / "search-ru.json"
    if path.is_symlink():
        raise ValueError(f"{path.name}: expected a local file")
    if not path.exists():
        return {}
    aliases = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(aliases, dict):
        raise ValueError(f"{path.name}: expected a mapping from note filenames")
    active_aliases = {}
    for filename, prefixes in aliases.items():
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*[.]md", filename):
            raise ValueError(f"{path.name}: invalid note filename {filename!r}")
        if filename not in filenames:
            continue
        if not isinstance(prefixes, list) or not all(
            isinstance(prefix, str) and re.fullmatch(r"[а-я]{3,}", prefix) for prefix in prefixes
        ):
            raise ValueError(f"{path.name}: invalid Russian prefixes for {filename}")
        active_aliases[filename] = prefixes
    return active_aliases


def query_terms(query, aliases):
    prefixes = sorted({prefix for group in aliases.values() for prefix in group},
                      key=lambda prefix: (-len(prefix), prefix))
    tokens = set()
    for word in terms(query):
        normalized = word.replace("ё", "е")
        match = next((prefix for prefix in prefixes if normalized.startswith(prefix)), None)
        tokens.add(f"ru:{match}" if match else word)
    return tokens


def metadata_scalar(raw):
    value = raw.strip()
    if value.startswith('"') or value.endswith('"'):
        parsed = json.loads(value)
        if isinstance(parsed, str):
            return parsed
    elif value.startswith("'") or value.endswith("'"):
        if len(value) >= 2 and value[0] == value[-1] == "'":
            return value[1:-1].replace("''", "'")
    else:
        return value
    raise ValueError("invalid quoted memory scalar")


@dataclass(frozen=True)
class Note:
    filename: str
    text: str
    body: str
    metadata_terms: Counter
    full_terms: Counter

    @classmethod
    def read(cls, path, prefixes):
        text = path.read_bytes().decode("utf-8")
        lines = text.splitlines()
        if not lines or lines[0] != "---" or "---" not in lines[1:]:
            raise ValueError(f"{path.name}: expected memory frontmatter")
        end = lines.index("---", 1)
        metadata = {}
        try:
            for line in lines[1:end]:
                key, _, value = line.partition(":")
                if key in {"name", "description"}:
                    metadata[key] = metadata_scalar(value)
        except ValueError as error:
            raise ValueError(f"{path.name}: {error}") from error
        if metadata.get("name") != path.stem or not metadata.get("description"):
            raise ValueError(f"{path.name}: invalid memory name or description")
        body = "\n".join(lines[end + 1:]).strip()
        index_terms = Counter(terms(f"{path.stem} {metadata['description']}"))
        index_terms.update({f"ru:{prefix}": 1 for prefix in prefixes})
        return cls(path.name, text, body, index_terms, index_terms + Counter(terms(body)))


def rank(notes, query, method, aliases):
    query = query_terms(query, aliases)
    min_matches = min(2, len(query))
    if not query or not notes:
        return []

    frequencies = [note.metadata_terms if method == "metadata" else note.full_terms for note in notes]
    average_length = sum(sum(counts.values()) for counts in frequencies) / len(notes)
    idf = {}
    if method == "bm25":
        for word in sorted(query):
            document_count = sum(word in counts for counts in frequencies)
            idf[word] = math.log1p((len(notes) - document_count + 0.5) / (document_count + 0.5))

    ranking = []
    for note, counts in zip(notes, frequencies):
        matched = sorted(query.intersection(counts))
        if len(matched) < min_matches:
            continue
        score = len(matched)
        if method == "bm25":
            length_penalty = 1.2 * (0.25 + 0.75 * sum(counts.values()) / average_length)
            score = sum(idf[word] * counts[word] * 2.2 / (counts[word] + length_penalty) for word in matched)
        ranking.append((score, note, matched))
    return sorted(ranking, key=lambda item: (-item[0], item[1].filename))


def retrieve(root, query, method, limit, byte_budget):
    if not root.is_dir():
        raise ValueError(f"memory root is not a directory: {root}")
    paths = [
        path
        for path in sorted(root.glob("*.md"))
        if path.name != "MEMORY.md" and not path.is_symlink() and path.is_file()
    ]
    aliases = {}
    if re.search(r"[а-яё]", query, re.IGNORECASE):
        aliases = russian_prefixes(root, {path.name for path in paths})
    notes = [Note.read(path, aliases.get(path.name, ())) for path in paths]
    results = []
    seen_bodies = set()
    context_bytes = 0
    for score, note, matched in rank(notes, query, method, aliases):
        body_key = " ".join(unicodedata.normalize("NFKC", note.body).casefold().split())
        size = len(note.text.encode("utf-8"))
        if body_key in seen_bodies or context_bytes + size > byte_budget:
            continue
        results.append({"file": note.filename, "score": score, "matched": matched, "text": note.text})
        seen_bodies.add(body_key)
        context_bytes += size
        if len(results) == limit:
            break
    return {"method": method, "context_bytes": context_bytes, "results": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query")
    parser.add_argument("--root", type=Path, default=Path(__file__).with_name("notes"))
    parser.add_argument("--method", choices=("metadata", "bm25"), default="metadata")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--byte-budget", type=int, default=4096)
    args = parser.parse_args()
    if args.limit < 1 or args.byte_budget < 0:
        parser.error("--limit must be positive and --byte-budget cannot be negative")
    try:
        result = retrieve(args.root, args.query, args.method, args.limit, args.byte_budget)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
