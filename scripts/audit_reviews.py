#!/usr/bin/env python3
"""Audit course reviews for consistency with source bundles."""

from __future__ import annotations

import json
import re
import sys
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import RAW_BUNDLES, REVIEWS_DIR, SITE_DIST, load_courses  # noqa: E402
from build_site import BASE_PATH  # noqa: E402
from credibility_score import score_field  # noqa: E402
from review_extract import TUTOR_SPAM_RE, extract_field_values  # noqa: E402

SPAM_RE = TUTOR_SPAM_RE


def load_bundles() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for path in RAW_BUNDLES.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        out[data["note_id"]] = data
    return out


def check_site() -> list[str]:
    """Every internal link in the built site must reach an existing page and anchor."""
    issues = []
    pages = {p.resolve(): p.read_text(encoding="utf-8") for p in SITE_DIST.rglob("*.html")}
    for page, text in pages.items():
        for href in re.findall(r'<a [^>]*?href="([^"]+)"', text):
            path, _, anchor = unescape(href).partition("#")
            if "://" in path:
                continue
            if path.startswith(f"{BASE_PATH}/"):
                target = SITE_DIST / path.removeprefix(f"{BASE_PATH}/")
            else:
                target = page.parent / path if path else page
            target = target.resolve()
            if target not in pages or (anchor and f'id="{anchor}"' not in pages[target]):
                issues.append(f"{page.name}: broken link {href}")
    return issues


def check_scoring() -> None:
    """Past mistakes: keyword false hits, and majority votes labelled as agreement."""
    for text in ("收卷时把草稿纸夹进试卷里", "卷积和 pooling", "老师发音不难听懂", "难度低但题量大"):
        assert extract_field_values(text).get("difficulty") != "hard", text
    assert extract_field_values("难度很高")["difficulty"] == "hard"
    assert "attendance" not in extract_field_values("随便写了几笔")
    assert extract_field_values("给分一般")["grading"] == "fair"
    assert "examFormat" not in extract_field_values("期中：闭卷")

    def score(*votes: tuple[str, str, str]) -> tuple[str, str]:
        field = score_field([{"field": "difficulty", "value": v, "noteId": n, "commentId": c} for v, n, c in votes])
        return field["value"], field["confidence"]

    assert score(("easy", "a", ""), ("easy", "a", "")) == ("easy", "reported")
    assert score(("easy", "a", ""), ("easy", "b", "")) == ("easy", "confirmed")
    assert score(("easy", "a", ""), ("easy", "a", "c1")) == ("easy", "confirmed")
    assert score(("easy", "a", ""), ("easy", "b", ""), ("hard", "c", "")) == ("easy", "disputed")
    assert score(("easy", "a", ""), ("hard", "b", "")) == ("mixed", "disputed")


def audit() -> int:
    bundles = load_bundles()
    check_scoring()
    issues: list[str] = check_site()
    courses = load_courses()

    for course in courses:
        code = course["code"]
        path = REVIEWS_DIR / f"{code}.json"
        if not path.exists():
            issues.append(f"{code}: missing review file")
            continue
        review = json.loads(path.read_text(encoding="utf-8"))
        if "fields" not in review:
            issues.append(f"{code}: not finalized (missing fields)")
            continue

        tips = review.get("tips") or []
        if len(tips) > 2:
            issues.append(f"{code}: {len(tips)} tips (want 1–2)")

        grade = review.get("gradeBreakdown") or {}
        for key in ("homework", "midterm", "final", "group"):
            if not str(grade.get(key) or "").strip():
                issues.append(f"{code}: gradeBreakdown missing {key}")

        recalls = review.get("examRecalls") or []
        for item in recalls:
            if not str(item.get("term") or "").strip():
                issues.append(f"{code}: exam recall missing term")
            if not str(item.get("summary") or "").strip():
                issues.append(f"{code}: exam recall missing summary")
            for raw in item.get("questions") or []:
                if isinstance(raw, dict):
                    if not str(raw.get("prompt") or raw.get("text") or "").strip():
                        issues.append(f"{code}: exam recall question missing prompt")
                elif not str(raw or "").strip():
                    issues.append(f"{code}: exam recall question empty")
        exam_page = SITE_DIST / "exam" / f"{code}.html"
        if recalls and SITE_DIST.exists() and (SITE_DIST / "index.html").exists() and not exam_page.exists():
            issues.append(f"{code}: missing exam recall page")
        if not recalls and exam_page.exists():
            issues.append(f"{code}: exam recall page exists without recall data")

        for fname, field in review.get("fields", {}).items():
            conf = field.get("confidence")
            sc = field.get("sourceCount", 0)
            if conf == "confirmed" and (sc < 2 or field.get("variants")):
                issues.append(f"{code}.{fname}: confirmed with {sc} source(s), variants {field.get('variants')}")
            if conf != "unknown" and sc == 0:
                issues.append(f"{code}.{fname}: {conf} but sourceCount=0")

        for kind, sources in (("post", review.get("sources", [])), ("comment", review.get("commentSources", []))):
            for src in sources:
                note_id = src.get("noteId", "")
                excerpt = src.get("excerpt", "")
                if SPAM_RE.search(excerpt) or SPAM_RE.search(src.get("postTitle", "")):
                    issues.append(f"{code}: spam {kind} from {note_id}")
                if note_id and note_id not in bundles:
                    issues.append(f"{code}: {kind} note {note_id} missing bundle")
                    continue
                if not note_id:
                    continue
                bundle = bundles[note_id]
                full = " ".join(c["text"] for c in bundle.get("chunks", []))
                if code.upper() not in full.upper() and code.upper() not in excerpt.upper():
                    issues.append(f"{code}: excerpt may not mention {code} (note {note_id})")

                if fname_hits := review.get("fields"):
                    pass  # field hits stored only in pre-finalize; skip deep verify

    print(f"Audited {len(courses)} courses, {len(issues)} issue(s)")
    for item in issues[:40]:
        print(f"  - {item}")
    if len(issues) > 40:
        print(f"  ... and {len(issues) - 40} more")
    return len(issues)


if __name__ == "__main__":
    raise SystemExit(1 if audit() else 0)
