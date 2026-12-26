#!/usr/bin/env python3
"""Apply credibility scoring to extracted review hits."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_editor import load_editorial  # noqa: E402
from review_extract import FIELD_LABELS  # noqa: E402
from _paths import REVIEWS_DIR, ensure_dirs, load_courses  # noqa: E402


def score_field(hits: list[dict]) -> dict:
    """One vote per value from each source (a post, or a single comment), however often it repeats itself.

    disputed: sources disagree. confirmed: 2+ posts agree, or a post and a comment do.
    """
    if not hits:
        return {"value": "unknown", "confidence": "unknown", "sourceCount": 0, "label": "暂无数据"}

    backers: dict[str, set[tuple[str, str]]] = {}
    for h in hits:
        backers.setdefault(h["value"], set()).add((h["noteId"], h.get("commentId") or ""))
    votes = Counter({value: len(sources) for value, sources in backers.items()})
    ranked = votes.most_common()
    value = ranked[0][0]
    label = FIELD_LABELS.get(hits[0]["field"], {}).get(value, value)
    notes = {note for note, _ in backers[value]}
    kinds = {bool(comment) for _, comment in backers[value]}

    if len(ranked) > 1:
        confidence = "disputed"
        if ranked[0][1] == ranked[1][1]:
            value, label = "mixed", "说法不一"
    elif len(notes) > 1 or len(kinds) > 1:
        confidence = "confirmed"
    else:
        confidence = "reported"

    all_notes = sorted({h["noteId"] for h in hits})
    result = {
        "value": value,
        "label": label,
        "confidence": confidence,
        "sourceCount": len(set().union(*backers.values())),
        "distinctSources": len(all_notes),
        "noteIds": all_notes,
    }
    if confidence == "disputed":
        result["variants"] = dict(ranked)
    return result


def note_date(note_id: str) -> str:
    """XHS note ids start with the creation time as 8 hex digits."""
    try:
        return datetime.fromtimestamp(int(note_id[:8], 16), timezone.utc).strftime("%Y-%m-%d")
    except ValueError:
        return ""


def without_dropped(raw: dict, entry: dict) -> dict:
    """Notes the editor rejected must not count as evidence either."""
    drop = {*(entry.get("dropNoteIds") or []), *(entry.get("dropCommentIds") or [])}
    keep = lambda item: item["noteId"] not in drop and item.get("commentId") not in drop
    return {
        **raw,
        "field_hits": {k: [h for h in hits if keep(h)] for k, hits in raw["field_hits"].items()},
        "post_sources": [s for s in raw["post_sources"] if keep(s)],
        "comment_sources": [s for s in raw["comment_sources"] if keep(s)],
    }


def finalize_review(raw: dict) -> dict:
    fields = {}
    for field_name, hits in raw.get("field_hits", {}).items():
        if hits:
            hit_copy = [{**h, "field": field_name} for h in hits]
            fields[field_name] = score_field(hit_copy)

    for fname in ("difficulty", "grading", "workload", "hasRecording", "attendance", "examFormat"):
        fields.setdefault(fname, score_field([]))

    seen_posts = {}
    for src in raw.get("post_sources", []):
        key = src.get("noteId")
        if not key:
            continue
        prev = seen_posts.get(key)
        if not prev or len(src.get("excerpt", "")) > len(prev.get("excerpt", "")):
            seen_posts[key] = src

    seen_comments = {}
    for src in raw.get("comment_sources", []):
        key = (src.get("noteId"), src.get("commentId"))
        if key not in seen_comments:
            seen_comments[key] = src

    return {
        "courseCode": raw["courseCode"],
        "fields": fields,
        "tips": raw.get("tips", []),
        "sources": list(seen_posts.values()),
        "commentSources": list(seen_comments.values()),
        # Newest post used, not the day this script ran.
        "lastUpdated": max(
            (note_date(s["noteId"]) for s in [*raw["post_sources"], *raw["comment_sources"], *sum(raw["field_hits"].values(), [])]),
            default="",
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    args = parser.parse_args()
    ensure_dirs()
    courses = load_courses()

    editorial = load_editorial()
    index_entries = []
    for course in courses:
        code = course["code"]
        raw_path = REVIEWS_DIR / f"{code}.json"
        if not raw_path.exists():
            continue
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
        if "field_hits" not in raw:
            continue
        final = finalize_review(without_dropped(raw, editorial.get(code) or {}))
        raw_path.write_text(json.dumps(final, indent=2, ensure_ascii=False), encoding="utf-8")
        covered = sum(1 for f in final["fields"].values() if f.get("confidence") != "unknown")
        index_entries.append({"code": code, "coveredFields": covered, "sourceCount": len(final["sources"]) + len(final["commentSources"])})

    (REVIEWS_DIR / "_index.json").write_text(json.dumps(index_entries, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Finalized {len(index_entries)} course reviews.")


if __name__ == "__main__":
    main()
