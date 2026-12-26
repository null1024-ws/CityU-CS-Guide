#!/usr/bin/env python3
"""Generate kami-styled static site from courses.json and review data."""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import (  # noqa: E402
    COURSES_JSON,
    EDITORIAL_JSON,
    CHANGELOG_JSON,
    MSC_CURRICULUM_URL,
    PARTNER_REVIEW_NAME,
    PARTNER_REVIEW_SITE,
    REVIEWS_DIR,
    SITE_DIST,
    SITE_REPO,
    catalogue_url,
    ensure_dirs,
    load_courses,
)
from review_extract import FIELD_LABELS, clean_excerpt  # noqa: E402
from search_queries import COURSE_KEYWORDS  # noqa: E402

SITE_ASSETS = SITE_DIST.parent / "assets"
BASE_PATH = "/CityU-CS-Guide"
PAGES_URL = f"https://null1024-ws.github.io{BASE_PATH}"

CONF_LABELS = {
    "confirmed": "多源一致",
    "reported": "单源提及",
    "disputed": "存疑",
    "unknown": "暂无",
}


def link(path: str, *, depth: int = 0) -> str:
    """Site path. GitHub Pages uses /CityU-CS-Guide/...; --local uses relative links for file://."""
    path = path.lstrip("/")
    if not BASE_PATH:
        return ("../" * depth) + path
    return f"{BASE_PATH}/{path}"

KAMI_CSS = """
/* One sans family everywhere: Allo (self-hosted) for letters, digits and signs; the closest system face for Chinese. */
:root{--parchment:#f5f4ed;--ivory:#faf9f5;--brand:#1B365D;--brand-light:#2D5A8A;--brand-tint:#EEF2F7;--near-black:#141413;--olive:#504e49;--stone:#66655f;--border:#dcd9cc;--border-soft:#e5e3d8;--sans:Allo,"PingFang SC","Noto Sans SC","Source Han Sans SC","Noto Sans CJK SC","Microsoft YaHei",system-ui,sans-serif;--measure:740px}
*{box-sizing:border-box}html,body{margin:0;padding:0}html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
.visually-hidden{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
.nowrap{white-space:nowrap}
.skip-link{position:absolute;left:16px;top:-60px;z-index:9;padding:10px 16px;background:var(--brand);color:var(--ivory)}.skip-link:focus{top:12px;color:var(--ivory)}
body{background:var(--parchment);color:var(--near-black);font-family:var(--sans);font-size:16px;line-height:1.7;-webkit-font-smoothing:antialiased}
h1,h2,h3{text-wrap:balance;overflow-wrap:anywhere}
p a,.excerpt a{text-decoration:underline;text-decoration-color:rgba(27,54,93,.3);text-underline-offset:.2em}
a{color:var(--brand);text-decoration:none}a:hover{color:var(--brand-light)}
:focus-visible{outline:2px solid var(--brand);outline-offset:2px}
main:focus{outline:none}
.eyebrow{font-size:13px;letter-spacing:.3px;color:var(--stone);margin:0 0 8px}
.site-top{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px}
.site-top .eyebrow{margin:0}
.site-nav{font-size:14px;color:var(--stone);display:flex;gap:4px;align-items:center}
.site-nav a{color:var(--stone);padding:8px}.site-nav a:hover,.site-nav a[aria-current="page"]{color:var(--brand)}
.site-nav a[aria-current="page"]{font-weight:500}
.site-nav .partner-link{display:inline-flex;align-items:center;gap:5px;padding:9px 12px;margin:0 4px;border:1px solid var(--border);background:var(--ivory);font-size:13px;font-weight:500;border-radius:999px;white-space:nowrap;line-height:1;color:var(--olive)}
.partner-link:hover{border-color:var(--brand-light);background:var(--brand-tint);color:var(--brand)}
.github-star{display:inline-flex;align-items:center;color:var(--brand)}
.github-star:hover{color:var(--brand-light)}
.github-star svg{width:18px;height:18px;fill:currentColor;flex-shrink:0}
.back-link{font-size:14px;margin:0 0 14px}
.back-link a{display:inline-block;padding:6px 0;color:var(--stone);text-decoration:none}.back-link a:hover{color:var(--brand)}
.ext-link{font-size:13px;padding:6px 8px;color:var(--stone)}
.ext-link:hover{color:var(--brand)}
.page{max-width:1300px;margin:0 auto;padding:40px 40px 88px}
.hero{margin-bottom:20px}
.hero h1{font-size:36px;line-height:1.25;letter-spacing:-.01em;font-weight:600;margin:0 0 12px}
.hero p{font-size:17px;color:var(--olive);max-width:var(--measure);margin:0}
.course-hero{margin-bottom:24px}
.course-hero h1{font-size:30px;line-height:1.3;letter-spacing:-.01em;font-weight:600;margin:0 0 8px}
.course-hero h1 .code{color:var(--brand);margin-right:.3em}
.course-hero .sub{color:var(--olive);margin:0 0 4px;font-size:15px}
.course-hero .links{font-size:14px;margin:0;display:flex;flex-wrap:wrap;gap:0 18px}
.course-hero .links a{padding:5px 0}
.advice{background:var(--ivory);border:1px solid var(--border-soft);border-left:3px solid var(--brand);padding:18px 22px;margin:0 0 8px}
.prose .advice h2{margin:0 0 8px;padding:0;border:none;font-size:18px}
.empty-state{background:var(--ivory);border:1px solid var(--border-soft);padding:22px 24px}
.empty-state p{margin:0 0 8px}.empty-state p:last-child{margin:0}
.pager{display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px 24px;margin-top:48px;padding-top:16px;border-top:1px solid var(--border-soft);font-size:14px}
.pager a{padding:8px 0}.pager a:last-child:not(:first-child){text-align:right}
.resource-list{list-style:none;margin:0;padding:0}
.resource-list li{padding:12px 0;border-bottom:1px solid var(--border-soft)}
.resource-list li:last-child{border-bottom:none;padding-bottom:0}
.resource-list .muted{margin:6px 0 0}
.course-hero .updated{font-size:13px;color:var(--stone);margin:4px 0 0}
.disclaimer{background:var(--brand-tint);border-left:3px solid var(--brand);padding:12px 18px;margin:18px 0;font-size:14px;color:var(--olive);line-height:1.6}
.legend{display:flex;flex-wrap:wrap;align-items:center;gap:8px 18px;margin:0 0 16px;font-size:13px;color:var(--stone)}
.legend-item{display:flex;align-items:center;gap:6px}
.changelog{list-style:none;margin:0;padding:0}
.changelog li{display:grid;grid-template-columns:7.2em minmax(0,1fr);gap:8px 16px;align-items:baseline;margin:0;padding:11px 0;border-bottom:1px solid var(--border-soft);line-height:1.55}
.changelog li:last-child{border-bottom:none;padding-bottom:0}
.changelog time{font-size:13px;color:var(--stone);white-space:nowrap}
.filters{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:0 0 10px}
.chip{font-family:inherit;font-size:14px;line-height:1.4;padding:8px 14px;border-radius:999px;border:1px solid var(--border);background:var(--ivory);cursor:pointer;color:var(--olive);transition:background .15s,border-color .15s,color .15s}
.chip:hover{border-color:var(--brand-light);color:var(--brand)}
.chip.active{background:var(--brand);color:var(--ivory);border-color:var(--brand)}
.course-search{margin-left:auto;flex:1 1 180px;max-width:240px}
.course-search input{width:100%;font-family:inherit;font-size:14px;line-height:1.4;padding:8px 14px;border:1px solid var(--border);border-radius:999px;background:var(--ivory);color:var(--near-black)}
.course-search input::placeholder{color:var(--stone)}
.result-count{margin:0 0 8px;font-size:13px;color:var(--stone)}
.search-empty{margin:16px 0 0;color:var(--olive);font-size:15px}
.search-empty .chip{margin-left:8px}
.table-wrap{border:1px solid var(--border-soft);background:var(--ivory)}
table{width:100%;border-collapse:collapse;font-size:15px}
thead th{position:sticky;top:0;background:var(--ivory);z-index:1;box-shadow:0 1px 0 var(--border)}
th,td{padding:11px 10px;border-bottom:1px solid var(--border-soft);text-align:left;vertical-align:middle}
th{font-size:13px;color:var(--stone);font-weight:500;white-space:nowrap}
tbody tr:last-child td{border-bottom:none}
#course-table tbody tr:hover td{background:var(--brand-tint)}
#course-table td:not(.c-title){white-space:nowrap}
.c-code a,.c-src{font-variant-numeric:tabular-nums}
.c-title{line-height:1.45}
.c-title a{color:var(--near-black)}.c-title a:hover{color:var(--brand);text-decoration:underline;text-underline-offset:.2em}
.code-cell{display:inline-flex;align-items:center;gap:2px;white-space:nowrap}
.badge{display:inline-block;font-size:13px;padding:2px 10px;border:1px solid transparent;border-radius:999px;white-space:nowrap;line-height:1.5}
.badge-confirmed{background:var(--brand);color:var(--ivory)}
.badge-reported{border-color:var(--brand);color:var(--brand);background:transparent}
.badge-disputed{border:1px dashed var(--stone);color:var(--olive);background:transparent}
.badge-unknown{color:var(--stone);padding:0;border:none}
.conf-line{font-size:13px;color:var(--stone);margin-top:6px;line-height:1.5}
.conf-line .conf-tag{font-weight:500}
.conf-line .conf-tag-confirmed{color:var(--brand)}
.conf-line .conf-tag-reported{color:var(--brand-light)}
.conf-line .conf-tag-disputed{color:var(--stone)}
.layout{display:grid;grid-template-columns:clamp(260px,27vw,370px) minmax(0,1fr);gap:clamp(28px,3vw,44px);align-items:start}.layout .prose{max-width:none}
.sidebar{position:sticky;top:24px;max-height:calc(100svh - 48px);overflow:auto;padding-right:8px;scrollbar-width:thin}
.sidebar .group{margin:14px 0 4px;padding-left:14px;font-size:13px;color:var(--stone)}.sidebar .group:first-child{margin-top:0}
.sidebar nav a{display:flex;align-items:baseline;gap:8px;padding:6px 0 6px 14px;border-left:2px solid transparent;color:var(--olive);font-size:14px;line-height:1.4}
.sidebar nav a small{flex:1;font-size:13px;color:var(--stone)}
.sidebar nav a:focus-visible{outline-offset:-2px}
.sidebar nav a:hover,.sidebar nav a:hover small{color:var(--brand)}
.sidebar nav a[aria-current="page"]{border-left-color:var(--brand);color:var(--brand);font-weight:600}
.prose{max-width:var(--measure);font-size:16px}
.prose h1{font-size:30px;font-weight:600;line-height:1.3;letter-spacing:-.01em}
.prose h2{font-size:20px;font-weight:600;line-height:1.35;margin:36px 0 14px;padding-top:18px;border-top:1px solid var(--border-soft);scroll-margin-top:16px}
.prose h3{font-size:17px;font-weight:600;margin:24px 0 10px}
.prose p,.prose li{color:var(--near-black)}
.prose .muted{color:var(--stone)}
.prose code,.prose pre{font-family:Consolas,"Courier New",monospace}
.prose code{font-size:.9em;background:var(--ivory);padding:2px 6px;border:1px solid var(--border-soft)}
.prose pre{background:var(--ivory);padding:16px 18px;border:1px solid var(--border-soft);font-size:13px;line-height:1.55;overflow-x:auto;margin:16px 0}
.meta-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:16px 0}
.meta-card{background:var(--ivory);border:1px solid var(--border-soft);padding:14px 16px;border-top:2px solid var(--border)}
.meta-card-disputed{border-top-color:var(--stone)}
.meta-card:has(.badge-confirmed){border-top-color:var(--brand)}
.meta-card .label{font-size:13px;color:var(--stone)}
.meta-card .value{margin-top:6px}
.meta-card .badge{font-size:15px;font-weight:500}.meta-card .badge-unknown{font-weight:400}
.meta-card .note{font-size:13px;color:var(--olive);margin-top:8px;line-height:1.5;padding-top:8px;border-top:1px solid var(--border-soft)}
.source-list{list-style:none;padding:0;margin:0}
.source-list li{padding:20px 0;border-bottom:1px solid var(--border-soft)}
.source-list li:last-child{border-bottom:none;padding-bottom:0}
.source-head{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 14px;margin-bottom:10px;font-size:13px;color:var(--stone)}
.source-head a{color:var(--brand)}
.source-head a{padding:3px 0}
.post-title{font-size:16px;font-weight:600;color:var(--near-black);line-height:1.45}
.excerpt{color:var(--near-black);line-height:1.75}
.excerpt p{margin:0 0 8px}.excerpt p:last-child{margin-bottom:0}
.tips{list-style:none;margin:0;padding:0;padding-inline-start:0}
.tips li{display:grid;grid-template-columns:1em minmax(0,1fr);align-items:start;margin:0 0 0.5em;padding:0;line-height:1.7;border:none;text-indent:0}
.tips li:last-child{margin-bottom:0}
.tips li::before{content:"·";color:var(--stone);line-height:inherit}
.grade-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:10px;margin:0 0 12px}
.grade-card{background:var(--ivory);border:1px solid var(--border-soft);padding:12px 14px}
.grade-card .label{font-size:13px;color:var(--stone)}
.grade-card .value{font-size:18px;font-weight:600;margin-top:2px;font-variant-numeric:tabular-nums}
.grade-note{font-size:14px;color:var(--olive);margin:0 0 8px}
.recall-list{list-style:none;padding:0;margin:0}
.recall-list li{padding:16px 0;border-bottom:1px solid var(--border-soft)}
.recall-list li:last-child{border-bottom:none;padding-bottom:0}
.recall-term{display:inline-block;font-size:13px;padding:2px 10px;border-radius:999px;background:var(--brand);color:var(--ivory);margin:0 0 8px}
.recall-index{display:inline-flex;flex-direction:column;align-items:flex-start;gap:4px}
.recall-index a:hover .badge{background:var(--brand);color:var(--ivory)}
.exam-term{margin:0 0 40px;padding:0}
.exam-questions{margin:16px 0 0;padding:0;list-style:none}
.exam-q{display:grid;grid-template-columns:5em minmax(0,1fr);column-gap:12px;margin:0;padding:16px 0;border-bottom:1px solid var(--border-soft)}
.exam-q>*{grid-column:2}.exam-q>h3{grid-column:1;grid-row:1/span 9}
.exam-q:last-child{border-bottom:none;padding-bottom:4px}
.prose .exam-q h3{font-size:14px;line-height:1.95;margin:0;font-weight:600;color:var(--brand)}
.exam-q p{margin:0 0 8px}
.exam-q p:last-child{margin-bottom:0}
.exam-parts{margin:8px 0 0;padding:0 0 0 1.4em}
.exam-parts li{margin:0 0 10px;padding:0;line-height:1.62}
.exam-parts li:last-child{margin-bottom:0}
.exam-parts p{margin:0 0 6px}
.exam-options{margin:8px 0 0;padding:0 0 0 1.2em}
.exam-options li{margin:0 0 4px}
.exam-note,.exam-missing{font-size:14px;color:var(--olive);margin:8px 0 0}
.exam-missing{color:var(--stone)}
.exam-figure{margin:12px 0 0;overflow-x:auto}
.exam-figure figcaption{font-size:13px;color:var(--stone);margin:8px 0 0;line-height:1.5}
.exam-matrix{border-collapse:collapse;margin:8px 16px 8px 0;display:inline-table;background:transparent;width:auto;min-width:0;font-size:13px}
.exam-matrix th,.exam-matrix td{border:1px solid var(--border-soft);padding:6px 10px;text-align:center;font-size:13px;white-space:nowrap;text-transform:none;letter-spacing:0;color:var(--near-black);background:transparent}
.exam-matrix thead th{position:static;box-shadow:none;background:transparent}
.exam-schema{display:flex;flex-wrap:wrap;gap:16px 28px;margin-top:8px}
.exam-schema .schema-card,.exam-schema .schema-table{border:none;background:transparent;padding:0;min-width:0}
.exam-schema .schema-name{font-size:13px;color:var(--stone);margin:0 0 6px}
.exam-svg{max-width:100%;height:auto;background:transparent;border:none}
.recall-more{font-size:14px;margin:8px 0 0}
.official-notes{margin:0;padding:0;list-style:none}
.official-notes li{margin:0 0 8px;line-height:1.65}
.pick-slot{display:inline-flex;width:10px;height:1em;flex:0 0 10px;align-items:center;justify-content:center;vertical-align:middle}
.pick-dot{display:inline-block;width:7px;height:7px;margin:0;border-radius:50%;background:var(--brand);flex-shrink:0;vertical-align:middle}
.pick-dot-live{box-shadow:0 0 0 0 rgba(27,54,93,.4);animation:pick-pulse 2.4s ease-out infinite}
@keyframes pick-pulse{0%{box-shadow:0 0 0 0 rgba(27,54,93,.45)}70%{box-shadow:0 0 0 7px rgba(27,54,93,0)}100%{box-shadow:0 0 0 0 rgba(27,54,93,0)}}
.legend .pick-dot{flex-shrink:0}
.site-footer{margin-top:56px;padding-top:28px;border-top:1px solid var(--border-soft);font-size:14px;color:var(--stone)}
.site-footer .visit-count{margin:0 0 10px;font-size:13px;color:var(--stone)}
/* Text columns align left (the code header skips the pick-dot slot); badge and count columns are centred. */
@media not all and (max-width:960px){#course-table th:first-child::before{content:"";display:inline-block;width:12px}#course-table :is(th,td):nth-child(n+5){text-align:center}#course-table .recall-index{align-items:center}}
@media(max-width:1100px){#course-table th,#course-table td{padding-left:4px;padding-right:4px}}
@media(max-width:960px){.page{padding:24px 22px 64px}.layout{display:block}.sidebar{display:none}.hero h1{font-size:30px}.course-hero h1,.prose h1{font-size:26px}.site-nav{margin-left:-8px}.site-nav a{padding:10px 8px}.chip{padding:10px 14px}.course-search{margin-left:0;max-width:none;flex:1 1 170px}.course-search input{font-size:16px;padding:9px 14px}
/* Course table becomes one card per course; column names come from data-label. */
#course-table,#course-table tbody{display:block}#course-table thead{display:none}
#course-table tbody tr{display:flex;flex-wrap:wrap;align-items:baseline;padding:12px 14px 14px;border-bottom:1px solid var(--border)}#course-table tbody tr:last-child{border-bottom:none}
#course-table td{border:none;padding:0}#course-table tbody tr:hover td{background:none}
#course-table .is-none{display:none}
.c-code a{display:inline-block;padding:6px 0}.c-code .ext-link{padding:6px 12px}.c-code .pick-slot:empty{display:none}.c-type,.c-stream{font-size:13px;color:var(--stone);margin-right:8px}
.c-src{margin-left:auto;font-size:13px;color:var(--stone)}.c-src::after{content:" 条来源"}
.c-title{order:1;flex:0 0 100%}.c-title a{display:block;padding:0 0 6px;font-size:16px}
#course-table td[data-label]{order:2;flex:0 0 33.33%;padding:4px 0}#course-table .recall-index{flex-direction:row;flex-wrap:wrap}#course-table td[data-label]::before{content:attr(data-label);display:block;font-size:13px;color:var(--stone);margin-bottom:2px}
#course-table .no-data td[data-label]{display:none}.no-data .c-title::after{content:"暂无评价结论";font-size:13px;color:var(--stone)}}
@media(max-width:480px){.page{padding:14px 16px 56px}.hero h1{font-size:28px}.hero p{font-size:16px}.course-hero h1,.prose h1{font-size:25px}.meta-grid,.grade-grid{grid-template-columns:1fr 1fr;gap:10px}.meta-card{padding:12px}.advice{padding:14px 16px}.legend{gap:6px 14px}.exam-q{display:block}}
@media(prefers-reduced-motion:reduce){*{transition:none!important}.pick-dot-live{animation:none}}
"""


def esc(text: str | None) -> str:
    return html.escape(str(text or ""), quote=True)


def render_excerpt_html(text: str) -> str:
    return f'<div class="excerpt"><p>{esc(clean_excerpt(str(text or ""), max_len=2000))}</p></div>'


ROLE_LABELS = {"supplement": "补充", "correction": "更正"}


TERM_YEAR = {
    "25 Fall": "2025/26 Sem A",
    "26 Fall": "2026/27 Sem A",
}


def badge(field: dict | None) -> str:
    if not field or field.get("confidence") == "unknown":
        return '<span class="badge badge-unknown">暂无</span>'
    conf = field.get("confidence", "reported")
    label = field.get("label") or field.get("value") or "—"
    cls = f"badge-{conf}"
    return f'<span class="badge {cls}" title="{esc(CONF_LABELS.get(conf, conf))}">{esc(label)}</span>'


def term_id(term: str) -> str:
    return term.replace(" ", "-")


def exam_href(code: str, *, depth: int = 0) -> str:
    return link(f"exam/{code}.html", depth=depth)


def recall_terms(review: dict | None) -> list[str]:
    terms = []
    for item in (review or {}).get("examRecalls") or []:
        term = str(item.get("term") or "").strip()
        if term and term not in terms:
            terms.append(term)
    return terms


def recall_index_cell(review: dict | None, code: str) -> str:
    terms = recall_terms(review)
    if not terms:
        return '<span class="badge badge-unknown">暂无</span>'
    labels = []
    for term in terms:
        year = TERM_YEAR.get(term, "")
        title = f"{term}（{year}）" if year else term
        labels.append(
            f'<a href="{exam_href(code)}#{esc(term_id(term))}" title="查看 {esc(title)} 期末回忆">'
            f'<span class="badge badge-reported">{esc(term)}</span></a>'
        )
    return f'<span class="recall-index">{"".join(labels)}</span>'


def question_prompt(raw) -> str:
    if isinstance(raw, dict):
        return str(raw.get("prompt") or raw.get("text") or "").strip()
    return str(raw or "").strip()


def render_figure(figure: dict | None) -> str:
    if not figure:
        return ""
    kind = figure.get("type")
    caption = str(figure.get("caption") or "").strip()
    body = ""
    if kind == "table":
        headers = figure.get("headers") or []
        rows = figure.get("rows") or []
        head = "".join(f"<th>{esc(h)}</th>" for h in headers)
        body_rows = []
        for row in rows:
            body_rows.append("<tr>" + "".join(f"<td>{esc(cell)}</td>" for cell in row) + "</tr>")
        body = f'<table class="exam-matrix"><thead><tr>{head}</tr></thead><tbody>{"".join(body_rows)}</tbody></table>'
    elif kind == "matrices":
        parts = []
        for item in figure.get("items") or []:
            label = str(item.get("label") or "").strip()
            rows = item.get("rows") or []
            table_rows = "".join(
                "<tr>" + "".join(f"<td>{esc(cell)}</td>" for cell in row) + "</tr>" for row in rows
            )
            label_html = f'<div class="schema-name">{esc(label)}</div>' if label else ""
            parts.append(f'<div>{label_html}<table class="exam-matrix"><tbody>{table_rows}</tbody></table></div>')
        body = f'<div class="exam-schema">{"".join(parts)}</div>'
    elif kind == "schema":
        cards = []
        for table in figure.get("tables") or []:
            headers = "".join(f"<th>{esc(col)}</th>" for col in (table.get("columns") or []))
            cards.append(
                f'<div class="schema-table"><p class="schema-name">{esc(table.get("name") or "表")}</p>'
                f'<table class="exam-matrix"><thead><tr>{headers}</tr></thead></table></div>'
            )
        body = f'<div class="exam-schema">{"".join(cards)}</div>'
    elif kind == "svg":
        body = render_svg(str(figure.get("id") or ""))
    if not body:
        return ""
    cap = f"<figcaption>{esc(caption)}</figcaption>" if caption else ""
    return f'<figure class="exam-figure">{body}{cap}</figure>'


def render_svg(fig_id: str) -> str:
    if fig_id == "cs5222-mail":
        return """<svg class="exam-svg" viewBox="0 0 720 120" role="img" aria-label="邮件传输回忆配图">
<rect x="16" y="36" width="110" height="48" rx="6" fill="#EEF2F7" stroke="#1B365D"/>
<text x="71" y="65" text-anchor="middle" font-size="13" fill="#1B365D">user agent</text>
<rect x="200" y="28" width="90" height="64" rx="6" fill="#EEF2F7" stroke="#1B365D"/>
<text x="245" y="65" text-anchor="middle" font-size="13" fill="#1B365D">mail server</text>
<rect x="370" y="28" width="90" height="64" rx="6" fill="#EEF2F7" stroke="#1B365D"/>
<text x="415" y="65" text-anchor="middle" font-size="13" fill="#1B365D">mail server</text>
<rect x="540" y="36" width="110" height="48" rx="6" fill="#EEF2F7" stroke="#1B365D"/>
<text x="595" y="65" text-anchor="middle" font-size="13" fill="#1B365D">user agent</text>
<line x1="126" y1="60" x2="200" y2="60" stroke="#1B365D" marker-end="url(#arrow)"/>
<text x="163" y="50" text-anchor="middle" font-size="12" fill="#1B365D">SMTP</text>
<line x1="290" y1="60" x2="370" y2="60" stroke="#1B365D"/>
<text x="330" y="50" text-anchor="middle" font-size="12" fill="#1B365D">SMTP</text>
<line x1="460" y1="60" x2="540" y2="60" stroke="#1B365D"/>
<text x="500" y="42" text-anchor="middle" font-size="11" fill="#1B365D">mail access</text>
<text x="500" y="78" text-anchor="middle" font-size="11" fill="#1B365D">POP / IMAP</text>
</svg>"""
    if fig_id == "cs6382-q4":
        return """<svg class="exam-svg" viewBox="0 0 640 280" role="img" aria-label="选址与市场回忆配图">
<text x="90" y="24" text-anchor="middle" font-size="13" fill="#504e49">玩家 N</text>
<text x="300" y="24" text-anchor="middle" font-size="13" fill="#504e49">地点 L</text>
<text x="520" y="24" text-anchor="middle" font-size="13" fill="#504e49">市场 M</text>
<rect x="30" y="70" width="120" height="40" rx="8" fill="#EEF2F7" stroke="#1B365D"/>
<text x="90" y="95" text-anchor="middle" font-size="13">玩家 1</text>
<rect x="30" y="170" width="120" height="40" rx="8" fill="#EEF2F7" stroke="#1B365D"/>
<text x="90" y="195" text-anchor="middle" font-size="13">玩家 2</text>
<rect x="240" y="50" width="120" height="40" rx="8" fill="#EEF2F7" stroke="#1B365D"/>
<text x="300" y="75" text-anchor="middle" font-size="13">ℓ1</text>
<rect x="240" y="120" width="120" height="40" rx="8" fill="#EEF2F7" stroke="#1B365D"/>
<text x="300" y="145" text-anchor="middle" font-size="13">ℓ2</text>
<rect x="240" y="190" width="120" height="40" rx="8" fill="#EEF2F7" stroke="#1B365D"/>
<text x="300" y="215" text-anchor="middle" font-size="13">ℓ3</text>
<rect x="450" y="70" width="140" height="48" rx="8" fill="#EEF2F7" stroke="#1B365D"/>
<text x="520" y="90" text-anchor="middle" font-size="13">M1</text>
<text x="520" y="108" text-anchor="middle" font-size="12" fill="#504e49">价值 v1 = 4</text>
<rect x="450" y="170" width="140" height="48" rx="8" fill="#EEF2F7" stroke="#1B365D"/>
<text x="520" y="190" text-anchor="middle" font-size="13">M2</text>
<text x="520" y="208" text-anchor="middle" font-size="12" fill="#504e49">价值 v2 = 4</text>
<line x1="150" y1="90" x2="240" y2="70" stroke="#1B365D"/>
<line x1="150" y1="90" x2="240" y2="140" stroke="#1B365D"/>
<line x1="150" y1="190" x2="240" y2="140" stroke="#1B365D"/>
<line x1="150" y1="190" x2="240" y2="210" stroke="#1B365D"/>
<line x1="360" y1="70" x2="450" y2="94" stroke="#1B365D"/>
<text x="405" y="72" text-anchor="middle" font-size="12">2</text>
<line x1="360" y1="140" x2="450" y2="94" stroke="#1B365D"/>
<text x="400" y="112" text-anchor="middle" font-size="12">1</text>
<line x1="360" y1="140" x2="450" y2="194" stroke="#1B365D"/>
<text x="410" y="178" text-anchor="middle" font-size="12">3</text>
<line x1="360" y1="210" x2="450" y2="194" stroke="#1B365D"/>
<text x="405" y="214" text-anchor="middle" font-size="12">1</text>
</svg>"""
    return ""


def render_question_extras(raw) -> tuple[str, str, str, str]:
    options_html = ""
    note_html = ""
    missing_html = ""
    figure_html = ""
    if not isinstance(raw, dict):
        return options_html, figure_html, note_html, missing_html
    options = [str(opt).strip() for opt in (raw.get("options") or []) if str(opt).strip()]
    if options:
        options_html = "<ul class='exam-options'>" + "".join(f"<li>{esc(opt)}</li>" for opt in options) + "</ul>"
    note = str(raw.get("note") or "").strip()
    missing = str(raw.get("missing") or "").strip()
    if note:
        prefix = "" if note.startswith(("回忆备注", "补充：")) else "回忆备注："
        note_html = f'<p class="exam-note">{prefix}{esc(note)}</p>'
    if missing:
        missing_html = f'<p class="exam-missing">缺漏：{esc(missing)}</p>'
    figure_html = render_figure(raw.get("figure") if isinstance(raw.get("figure"), dict) else None)
    return options_html, figure_html, note_html, missing_html


def render_parts(parts) -> str:
    items = []
    for part in parts or []:
        prompt = question_prompt(part)
        if not prompt:
            continue
        options_html, figure_html, note_html, missing_html = render_question_extras(part)
        items.append(
            f"<li><p>{esc(prompt)}</p>{options_html}{figure_html}{note_html}{missing_html}</li>"
        )
    if not items:
        return ""
    return "<ol class='exam-parts'>" + "".join(items) + "</ol>"


def question_heading_format(detail: str | None, questions: list) -> str:
    """Only call an item「第 N 题」when N can be the real question number."""
    if detail == "topics":
        return "要点 {}"
    if any(re.match(r"Q\d", question_prompt(q)) for q in questions):
        return "条目 {}"
    return "第 {} 题"


def render_question_block(raw, index: int, heading_format: str = "第 {} 题") -> str:
    prompt = question_prompt(raw)
    parts_html = render_parts(raw.get("parts") if isinstance(raw, dict) else None)
    if not prompt and not parts_html:
        return ""
    options_html, figure_html, note_html, missing_html = render_question_extras(raw)
    label = ""
    if isinstance(raw, dict):
        label = str(raw.get("label") or "").strip()
    heading = label or heading_format.format(index)
    prompt_html = f"<p>{esc(prompt)}</p>" if prompt else ""
    return (
        f'<article class="exam-q"><h3>{esc(heading)}</h3>'
        f"{prompt_html}{parts_html}{options_html}{figure_html}{note_html}{missing_html}</article>"
    )


def format_field_note(field: dict, field_key: str) -> str:
    variants = field.get("variants")
    if variants:
        label_map = FIELD_LABELS.get(field_key, {})
        parts = [
            f"{label_map.get(value, value)}×{count}"
            for value, count in sorted(variants.items(), key=lambda item: (-item[1], item[0]))
        ]
        return "来源说法不一：" + "、".join(parts)
    note = field.get("note", "")
    if note.startswith("存疑:"):
        return "来源说法不一，详见下方帖子来源"
    return note


def meta_field(field: dict | None, field_key: str) -> str:
    if not field or field.get("confidence") == "unknown":
        return '<div class="value"><span class="badge badge-unknown">暂无数据</span></div>'

    conf = field.get("confidence", "reported")
    label = field.get("label") or field.get("value") or "—"
    conf_text = CONF_LABELS.get(conf, conf)
    src_n = field.get("distinctSources") or field.get("sourceCount") or 0
    src_html = f' · <span class="conf-src">{src_n} 篇来源</span>' if src_n else ""
    if field.get("official"):
        conf_text, src_html = "官方说明", ""
    note = format_field_note(field, field_key)
    note_html = f'<div class="note">{esc(note)}</div>' if note else ""
    return (
        f'<div class="value"><span class="badge badge-{conf}">{esc(label)}</span></div>'
        f'<div class="conf-line">{"依据" if field.get("official") else "置信度"}：<span class="conf-tag conf-tag-{conf}">{esc(conf_text)}</span>{src_html}</div>'
        f"{note_html}"
    )


def load_review(code: str) -> dict | None:
    path = REVIEWS_DIR / f"{code}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if "fields" in data:
        return data
    return None


@lru_cache
def data_updated() -> str:
    """Newest review date. The build date would change on every deploy, even with old data."""
    return max(((load_review(c["code"]) or {}).get("lastUpdated") or "" for c in load_courses()), default="")


def load_picks() -> dict:
    if not EDITORIAL_JSON.exists():
        return {"title": "选修推荐", "note": "", "courses": []}
    data = json.loads(EDITORIAL_JSON.read_text(encoding="utf-8"))
    picks = data.get("_picks") or {}
    return {
        "title": picks.get("title") or "选修推荐",
        "note": picks.get("note") or "",
        "courses": picks.get("courses") or [],
    }


def load_changelog() -> list[dict]:
    if not CHANGELOG_JSON.exists():
        return []
    entries = json.loads(CHANGELOG_JSON.read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        return []
    return sorted(
        [e for e in entries if e.get("date") and e.get("text")],
        key=lambda e: str(e["date"]),
        reverse=True,
    )


def render_changelog() -> str:
    entries = load_changelog()
    if not entries:
        return ""
    items = "".join(
        f'<li><time datetime="{esc(e["date"])}">{esc(e["date"])}</time>'
        f'<span>{esc(e["text"])}</span></li>'
        for e in entries
    )
    return f'<h2>更新日志</h2>\n<ul class="changelog">{items}</ul>'


def pick_mark(*, live: bool = True) -> str:
    cls = "pick-dot pick-dot-live" if live else "pick-dot"
    return (
        f'<span class="{cls}" role="img" title="选修推荐" '
        f'aria-label="选修推荐"></span>'
    )


FAVICON = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='6' fill='%231B365D'/%3E"
    "%3Ctext x='16' y='23' font-family='Georgia,serif' font-size='20' fill='%23faf9f5' text-anchor='middle'%3EC%3C/text%3E%3C/svg%3E"
)


def head(title: str, desc: str, path: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="generator" content="Kami · CityU-CS-Guide">
<link rel="canonical" href="{PAGES_URL}/{path}">
<link rel="icon" href="{FAVICON}">
<style>@font-face{{font-family:Allo;src:url("{link("assets/Allo-subset.woff2", depth=path.count("/"))}") format("woff2");font-weight:400 700;font-display:swap;unicode-range:U+0020-007E,U+00B7,U+00C0-00FF,U+2013,U+2026,U+2190,U+2192,U+2193,U+2197,U+2212,U+221E,U+2264,U+2265}}
{KAMI_CSS}</style>
</head>"""


GITHUB_MARK_SVG = (
    '<svg viewBox="0 0 16 16" aria-hidden="true" focusable="false">'
    '<path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z"/>'
    "</svg>"
)


def partner_link(*, compact: bool = False) -> str:
    label = "复习资料 ↗" if compact else f"{PARTNER_REVIEW_NAME} ↗"
    return (
        f'<a class="partner-link" href="{esc(PARTNER_REVIEW_SITE)}" target="_blank" rel="noopener" '
        f'title="友情站点：课程复习资料与 past paper">{esc(label)}</a>'
    )


def site_header(active: str = "", *, depth: int = 0) -> str:
    links = [
        ("index.html", "课程列表"),
        ("about.html", "关于"),
    ]
    nav = "".join(
        f'<a href="{link(href, depth=depth)}"{" aria-current=\"page\"" if name == active else ""}>{name}</a>'
        for href, name in links
    )
    star = (
        f'<a class="github-star" href="{esc(SITE_REPO)}" target="_blank" rel="noopener" '
        f'aria-label="在 GitHub 上 Star 本项目">{GITHUB_MARK_SVG}</a>'
    )
    return (
        f'<a class="skip-link" href="#main">跳到正文</a>'
        f'<header class="site-top">'
        f'<div class="eyebrow">CityU MSc CS · 选课参考</div>'
        f'<nav class="site-nav" aria-label="站点导航">{nav}{partner_link(compact=True)}{star}</nav>'
        f"</header>"
    )

def site_back_link(href: str = "index.html", *, depth: int = 0) -> str:
    return f'<p class="back-link"><a href="{link(href, depth=depth)}">← 返回课程列表</a></p>'


BUSUANZI_SCRIPT = '<script src="https://cdn.busuanzi.cc/busuanzi/3.6.9/busuanzi.min.js" defer></script>'


def site_footer() -> str:
    return (
        f'<footer class="site-footer">'
        f'<p class="visit-count">Total visits: <span id="busuanzi_site_pv">—</span></p>'
        f"<p>CityU-CS-Guide · 非官方选课参考 · 数据更新 {data_updated()}</p>"
        f"</footer>"
        f"{BUSUANZI_SCRIPT}"
    )


def render_index(courses: list[dict], picks: dict) -> str:
    pick_codes = {item["code"] for item in picks.get("courses") or [] if item.get("code")}
    rows = []
    for c in courses:
        review = load_review(c["code"]) or {"fields": {}}
        f = review.get("fields", {})
        stream = c.get("stream") or "—"
        cat = "必修" if c["category"] == "core" else f"选修 {c.get('group') or ''}"
        src_n = len(review.get("sources", [])) + len(review.get("commentSources", []))
        cat_url = catalogue_url(c["code"])
        mark = pick_mark() if c["code"] in pick_codes else ""
        has_recall = "yes" if recall_terms(review) else "no"
        # Chinese course names only live in the collector's keyword list; "期末" there is a query word, not a name.
        aliases = [k for k in COURSE_KEYWORDS.get(c["code"], []) if not k.startswith("期末")]
        search = " ".join([c["code"], c["title"], *aliases]).lower()
        known = any((f.get(key) or {}).get("confidence", "unknown") != "unknown" for key in f)
        row_cls = "" if known or has_recall == "yes" else ' class="no-data"'
        course_href = link(f"course/{c['code']}.html")
        cells = "".join(
            f'<td data-label="{label}">{badge(f.get(key))}</td>'
            for key, label in [
                ("difficulty", "难度"), ("grading", "给分"), ("workload", "作业量"),
                ("hasRecording", "回放"), ("attendance", "考勤"),
            ]
        )
        rows.append(
            f'<tr{row_cls} data-category="{esc(c["category"])}" data-stream="{esc(c.get("stream") or "none")}" data-recall="{has_recall}" data-search="{esc(search)}">'
            f'<td class="c-code"><span class="code-cell"><span class="pick-slot">{mark}</span>'
            f'<a href="{course_href}"><strong>{esc(c["code"])}</strong></a>'
            f'<a class="ext-link" href="{esc(cat_url)}" target="_blank" rel="noopener" title="CityU 官方课程页" aria-label="{esc(c["code"])} 官方课程页">↗</a></span></td>'
            # Same target as the code link, so keep it out of the tab order.
            f'<td class="c-title"><a href="{course_href}" tabindex="-1">{esc(c["title"])}</a></td>'
            f'<td class="c-type">{esc(cat)}</td>'
            f'<td class="c-stream{"" if c.get("stream") else " is-none"}">{esc(stream)}</td>'
            f"{cells}"
            f'<td data-label="期末回忆">{recall_index_cell(review, c["code"])}</td>'
            f'<td class="c-src{"" if src_n else " is-none"}">{src_n or "—"}</td>'
            f"</tr>"
        )

    return f"""{head("城大 MSc CS 选课参考", "香港城市大学计算机科学硕士课程评价与选课攻略，数据来自小红书")}
<body>
<div class="page">
{site_header("课程列表")}
<main id="main" tabindex="-1">
<section class="hero">
<h1>城大 MSc CS 选课参考</h1>
<p>汇总 CityU 计算机科学硕士课程的小红书评价与评论区补充，涵盖难度、给分、作业量、回放、考勤与期末回忆等信息。MSc CS 课纲见 <a href="{MSC_CURRICULUM_URL}" target="_blank" rel="noopener">CityU CS 官网</a>，各课官方说明见课程代码旁的 ↗ 链接。</p>
<div class="disclaimer">信息来自小红书帖子及评论区，未经城大官方核实。请结合最新学期信息自行判断。最后更新：{data_updated()}</div>
</section>
<div class="legend" role="group" aria-label="表格说明">
<span class="legend-item">列表仅显示评价结论；详情页含置信度与来源</span>
<span class="legend-item"><span class="badge badge-confirmed">实色</span> 多源一致</span>
<span class="legend-item"><span class="badge badge-reported">描边</span> 单源提及</span>
<span class="legend-item"><span class="badge badge-disputed">虚线</span> 存疑</span>
<span class="legend-item"><span class="pick-dot pick-dot-live" aria-hidden="true"></span> 选修推荐</span>
</div>
<div class="filters">
<button type="button" class="chip active" data-filter="all" aria-pressed="true">全部</button>
<button type="button" class="chip" data-filter="core" aria-pressed="false">必修</button>
<button type="button" class="chip" data-filter="elective" aria-pressed="false">选修</button>
<button type="button" class="chip" data-filter="AI" aria-pressed="false">AI Stream</button>
<button type="button" class="chip" data-filter="DS" aria-pressed="false">DS Stream</button>
<button type="button" class="chip" data-filter="IS" aria-pressed="false">IS Stream</button>
<button type="button" class="chip" data-filter="recall" aria-pressed="false">有期末回忆</button>
<label class="course-search">
<span class="visually-hidden">搜索课程</span>
<input type="search" id="course-search" placeholder="搜索课号或课名" autocomplete="off" enterkeyhint="search">
</label>
</div>
<p id="result-count" class="result-count" role="status">共 {len(courses)} 门课</p>
<div class="table-wrap">
<table id="course-table">
<thead><tr>
{"".join(f'<th scope="col">{name}</th>' for name in ("课程", "名称", "类型", "Stream", "难度", "给分", "作业量", "回放", "考勤", "期末回忆", "来源"))}
</tr></thead>
<tbody>
{"".join(rows)}
</tbody>
</table>
</div>
<p id="search-empty" class="search-empty" hidden>没有匹配的课程。<button type="button" class="chip" id="reset">清除搜索和筛选</button></p>
</main>
{site_footer()}
</div>
<script>
(function(){{
  const rows=[...document.querySelectorAll('#course-table tbody tr')];
  const chips=[...document.querySelectorAll('.chip[data-filter]')];
  const input=document.getElementById('course-search');
  const count=document.getElementById('result-count');
  const empty=document.getElementById('search-empty');
  const norm=s=>s.normalize('NFKC').trim().toLowerCase();
  let filter='all';
  function apply(){{
    const words=norm(input.value).split(/\\s+/);
    let n=0;
    rows.forEach(row=>{{
      const d=row.dataset;
      const inFilter=filter==='all'||d.category===filter||d.stream===filter||(filter==='recall'&&d.recall==='yes');
      const ok=inFilter&&words.every(w=>d.search.includes(w));
      row.style.display=ok?'':'none';
      if(ok) n++;
    }});
    chips.forEach(c=>{{
      const on=c.dataset.filter===filter;
      c.classList.toggle('active',on);
      c.setAttribute('aria-pressed',on);
    }});
    count.textContent=n===rows.length?`共 ${{n}} 门课`:`显示 ${{n}} / ${{rows.length}} 门课`;
    empty.hidden=n>0;
    // Keep the view in the hash so Back, reload and shared links restore it (also works on file://).
    const state=new URLSearchParams();
    if(filter!=='all') state.set('f',filter);
    if(input.value.trim()) state.set('q',input.value.trim());
    history.replaceState(null,'','#'+state);
  }}
  function restore(){{
    const state=new URLSearchParams(location.hash.slice(1));
    const f=state.get('f');
    filter=chips.some(c=>c.dataset.filter===f)?f:'all';
    input.value=state.get('q')||'';
    apply();
  }}
  chips.forEach(c=>c.addEventListener('click',()=>{{filter=c.dataset.filter;apply();}}));
  input.addEventListener('input',apply);
  document.getElementById('reset').addEventListener('click',()=>{{filter='all';input.value='';apply();input.focus();}});
  input.addEventListener('keydown',e=>{{
    if(e.key!=='Enter'||e.isComposing) return;
    const visible=rows.filter(r=>r.style.display!=='none');
    const code=norm(input.value).replace(/\\s+/g,'');
    const target=visible.find(r=>r.querySelector('strong').textContent.toLowerCase()===code)||(visible.length===1?visible[0]:null);
    if(target) location.href=target.querySelector('.c-code a').href;
  }});
  addEventListener('hashchange',()=>{{if(location.hash!=='#main') restore();}});
  if(location.hash.length>1&&location.hash!=='#main') restore();
}})();
</script>
</body></html>"""


def render_course(course: dict, courses: list[dict], pick: dict | None = None) -> str:
    code = course["code"]
    review = load_review(code) or {"fields": {}, "tips": [], "sources": [], "commentSources": []}
    f = review.get("fields", {})
    nav, group = "", ""
    for c in courses:
        c_group = "必修" if c["category"] == "core" else f"选修 {c.get('group') or ''}"
        if c_group != group:
            group = c_group
            nav += f'<p class="group">{esc(group)}</p>'
        current = ' aria-current="page"' if c["code"] == code else ""
        nav += (
            f'<a href="{link(f"course/{c["code"]}.html", depth=1)}" title="{esc(c["title"])}"{current}>'
            f'{esc(c["code"])} <small>{esc(c["title"])}</small></a>'
        )
    pos = courses.index(course)
    pager = "".join(
        f'<a href="{link(f"course/{c["code"]}.html", depth=1)}">{label.format(esc(c["code"] + " " + c["title"]))}</a>'
        for c, label in [
            (courses[pos - 1] if pos else None, "← {}"),
            (courses[pos + 1] if pos + 1 < len(courses) else None, "{} →"),
        ]
        if c
    )

    meta_cards = ""
    for key, label in [
        ("difficulty", "难度"), ("grading", "给分"), ("workload", "作业量"),
        ("hasRecording", "回放"), ("attendance", "考勤"), ("examFormat", "考试"),
    ]:
        field = f.get(key, {})
        conf = (field or {}).get("confidence", "unknown")
        card_cls = "meta-card meta-card-disputed" if conf == "disputed" else "meta-card"
        meta_cards += f'<div class="{card_cls}"><div class="label">{label}</div>{meta_field(field, key)}</div>'

    tips_html = ""
    if review.get("tips"):
        tips_html = "<section class='advice'><h2>选课建议</h2><ul class='tips'>" + "".join(
            f"<li>{esc(clean_excerpt(str(t), max_len=500))}</li>" for t in review["tips"]
        ) + "</ul></section>"

    official_notes = [str(item).strip() for item in (review.get("officialNotes") or []) if str(item).strip()]
    official_html = ""
    if official_notes:
        official_html = (
            "<h2>官方说明</h2>"
            "<p class='muted'>整理自系里发布的 AY2026-27 课程指引，选课与考核仍以当学期正式通知为准。</p>"
            "<ul class='official-notes'>"
            + "".join(f"<li>{esc(note)}</li>" for note in official_notes)
            + "</ul>"
        )

    grade = review.get("gradeBreakdown") or {}
    grade_cards = ""
    for key, label in [
        ("homework", "平时作业"),
        ("midterm", "期中考试"),
        ("final", "期末考试"),
        ("group", "小组作业"),
    ]:
        grade_cards += (
            f'<div class="grade-card"><div class="label">{label}</div>'
            f'<div class="value">{esc(grade.get(key) or "暂无")}</div></div>'
        )
    grade_note_bits = [str(grade.get("other") or "").strip(), str(grade.get("note") or "").strip()]
    grade_note = "。".join(bit.rstrip("。") for bit in grade_note_bits if bit)
    if grade_note:
        grade_note += "。"
    has_grade = any(str(grade.get(key) or "暂无") != "暂无" for key in ("homework", "midterm", "final", "group"))
    grade_html = (
        (f'<div class="grade-grid">{grade_cards}</div>' if has_grade else "")
        + (f'<p class="grade-note">{esc(grade_note)}</p>' if grade_note else "")
    )

    recalls = review.get("examRecalls") or []
    if recalls:
        recall_items = []
        for item in recalls:
            term = str(item.get("term") or "学期未标注")
            year = str(item.get("academicYear") or TERM_YEAR.get(term, "")).strip()
            term_label = f"{term} · {year}" if year else term
            recall_items.append(
                f'<li><div class="recall-term">{esc(term_label)}</div>'
                f'<div class="excerpt"><p>{esc(item.get("summary") or "")}</p></div></li>'
            )
        recall_html = (
            "<p class='muted'>来自考生回忆整理，不是官方试卷。请按学期核对，课程考核可能已改。</p>"
            f"<ul class='recall-list'>{''.join(recall_items)}</ul>"
            f'<p class="recall-more"><a href="{exam_href(code, depth=1)}">查看完整题目</a></p>'
        )
    else:
        recall_html = '<p class="muted">暂无带学期标注的期末回忆。</p>'

    resources = []
    for item in review.get("resources") or []:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        url = str(item.get("url") or "").strip()
        if label and url:
            resources.append({
                "label": label,
                "url": url,
                "note": str(item.get("note") or "").strip(),
            })
    resource_html = ""
    hero_resource_links = ""
    if resources:
        resource_items = []
        hero_bits = []
        for item in resources:
            note_html = f'<p class="muted">{esc(item["note"])}</p>' if item["note"] else ""
            resource_items.append(
                f'<li><div class="source-head"><a href="{esc(item["url"])}" target="_blank" rel="noopener">{esc(item["label"])} ↗</a></div>{note_html}</li>'
            )
            hero_bits.append(
                f'<a href="{esc(item["url"])}" target="_blank" rel="noopener">{esc(item["label"])} ↗</a>'
            )
        resource_html = (
            "<h2>复习资料</h2>"
            f"<ul class='resource-list'>{''.join(resource_items)}</ul>"
        )
        hero_resource_links = "".join(hero_bits)

    def render_sources(sources: list, title: str) -> str:
        if not sources:
            return ""
        items = []
        for s in sources:
            url = s.get("url") or "#"
            excerpt_html = render_excerpt_html(s.get("excerpt", ""))
            post_title = s.get("postTitle")
            title_html = f'<div class="post-title">{esc(clean_excerpt(str(post_title), max_len=200))}</div>' if post_title else ""
            role = f'<span>{esc(ROLE_LABELS.get(s["role"], s["role"]))}</span>' if s.get("role") else ""
            items.append(
                f'<li>{title_html}<div class="source-head">'
                f'<a href="{esc(url)}" target="_blank" rel="noopener">查看原帖 ↗</a>'
                f'{role}</div>'
                f'{excerpt_html}</li>'
            )
        return f"<h2>{title}</h2><p class='muted'>以下为整理摘要，原帖见链接。</p><ul class='source-list'>{''.join(items)}</ul>"

    cat = "必修 Core" if course["category"] == "core" else f"选修 Group {course.get('group', '')}"
    facts = [cat, f"{course['stream']} Stream" if course.get("stream") else "", f"{course['credits']} 学分", "选修推荐" if pick else ""]
    cat_url = catalogue_url(code)
    post_n = len(review.get("sources", []))
    comment_n = len(review.get("commentSources", []))
    source_bits = [f"{post_n} 篇帖子" if post_n else "", f"{comment_n} 条评论" if comment_n else ""]
    source_text = "、".join(bit for bit in source_bits if bit)
    listed = {s.get("noteId") for s in [*review.get("sources", []), *review.get("commentSources", [])]}
    unlisted_n = len({n for field in f.values() for n in field.get("noteIds") or []} - listed)
    newest = review.get("lastUpdated")
    updated_bits = [
        f"收录 {source_text}的摘要" if source_text else "",
        f"标签统计另参考 {unlisted_n} 篇未列出的帖子" if unlisted_n else "",
        f'<span class="nowrap">最新来源发布于 {esc(newest)}</span>' if newest else "",
    ]
    updated_line = f'<p class="updated">{" · ".join(bit for bit in updated_bits if bit)}</p>' if any(updated_bits) else ""
    official_text = "；「官方说明」整理自系里发布的课程指引" if official_notes else ""
    disclaimer = (
        f'<div class="disclaimer">课评来自小红书社区整理{official_text}。Programme 课纲见 '
        f'<a href="{MSC_CURRICULUM_URL}" target="_blank" rel="noopener">MSc CS 官网</a>。摘要不是原文，请点链接自行判断。</div>'
    )

    known = any((field or {}).get("confidence", "unknown") != "unknown" for field in f.values())
    if known or source_text or recalls or official_notes or review.get("tips"):
        content = f"""{tips_html}
<h2>课程概况</h2>
<div class="meta-grid">{meta_cards}</div>
{disclaimer}
<h2>成绩构成</h2>
{grade_html}
{official_html}
<h2>期末回忆</h2>
{recall_html}
{resource_html}
{render_sources(review.get("sources", []), "帖子来源")}
{render_sources(review.get("commentSources", []), "评论区补充")}"""
    else:
        search_url = "https://www.xiaohongshu.com/search_result?keyword=" + quote(f"{code} 城大")
        content = f"""<div class="empty-state">
<p><strong>这门课暂时没有可用的课评。</strong></p>
<p>可以先看 <a href="{esc(cat_url)}" target="_blank" rel="noopener">官方课程页 ↗</a>，或到 <a href="{esc(search_url)}" target="_blank" rel="noopener">小红书搜索 {esc(code)} ↗</a>。有可靠来源，欢迎到 <a href="{esc(SITE_REPO)}" target="_blank" rel="noopener">GitHub ↗</a> 补充。</p>
</div>
{resource_html}"""

    return f"""{head(f"{code} · {course['title']}", f"CityU {code} {course['title']} 课程评价：难度、给分、作业量、考试形式与选课建议", f"course/{code}.html")}
<body>
<div class="page">
{site_header(depth=1)}
{site_back_link(depth=1)}
<div class="layout">
<aside class="sidebar"><nav aria-label="全部课程">{nav}</nav></aside>
<main id="main" class="prose" tabindex="-1">
<div class="course-hero">
<h1><span class="code">{esc(code)}</span>{esc(course["title"])}</h1>
<p class="sub">{" · ".join(esc(fact) for fact in facts if fact)}</p>
<p class="links"><a href="{esc(cat_url)}" target="_blank" rel="noopener">CityU 官方课程页 ↗</a>{hero_resource_links}</p>
{updated_line}
</div>
{content}
<nav class="pager" aria-label="相邻课程">{pager}</nav>
</main>
</div>
<script>
// The course list is taller than the screen: start it at the current course.
(function(){{const box=document.querySelector('.sidebar'),cur=box.querySelector('[aria-current]');box.scrollTop=cur.offsetTop-box.clientHeight/2;}})();
</script>
{site_footer()}
</div>
</body></html>"""


def render_exam(course: dict) -> str:
    code = course["code"]
    review = load_review(code) or {"examRecalls": []}
    recalls = review.get("examRecalls") or []
    sections = []
    for item in recalls:
        term = str(item.get("term") or "学期未标注")
        year = str(item.get("academicYear") or TERM_YEAR.get(term, "")).strip()
        term_label = f"{term} · {year}" if year else term
        url = item.get("url") or ""
        link_label = "回忆原文 ↗" if "yuque.com" in str(url) else "原帖 ↗"
        source_html = ""
        if url:
            source_html = (
                f'<div class="source-head"><span>来源</span>'
                f'<a href="{esc(url)}" target="_blank" rel="noopener">{link_label}</a></div>'
            )
        detail = item.get("detailLevel")
        detail_note = ""
        if detail == "topics":
            detail_note = "<p class='muted'>这一学期目前只有题型或考点回忆，没有完整题干。缺漏处已标明，未补造条件或答案。</p>"
        elif detail == "questions":
            detail_note = "<p class='muted'>以下按考生回忆整理题面。选项顺序、措辞与原卷可能有出入。</p>"
        questions = [
            q for q in (item.get("questions") or [])
            if question_prompt(q) or (isinstance(q, dict) and q.get("parts"))
        ]
        heading_format = question_heading_format(detail, questions)
        q_html = "".join(render_question_block(q, i, heading_format) for i, q in enumerate(questions, start=1))
        if q_html:
            q_html = f'<div class="exam-questions">{q_html}</div>'
        else:
            q_html = "<p class='muted'>暂无逐题整理。</p>"
        sections.append(
            f'<section class="exam-term" id="{esc(term_id(term))}">'
            f'<h2>{esc(term_label)}</h2>'
            f'<div class="excerpt"><p>{esc(item.get("summary") or "")}</p></div>'
            f"{detail_note}{q_html}{source_html}</section>"
        )
    body = "".join(sections) if sections else "<p class='muted'>暂无带学期标注的期末回忆。</p>"
    resource_html = ""
    resource_items = []
    for item in review.get("resources") or []:
        label = str(item.get("label") or "").strip()
        url = str(item.get("url") or "").strip()
        if not (label and url):
            continue
        note = str(item.get("note") or "").strip()
        note_html = f'<p class="muted">{esc(note)}</p>' if note else ""
        resource_items.append(
            f'<li><div class="source-head"><a href="{esc(url)}" target="_blank" rel="noopener">{esc(label)} ↗</a></div>{note_html}</li>'
        )
    if resource_items:
        resource_html = (
            "<h2>复习资料</h2>"
            f"<ul class='resource-list'>{''.join(resource_items)}</ul>"
        )
    terms = recall_terms(review)
    jump_html = ""
    if len(terms) > 1:
        jump_html = '<p class="links">' + "".join(f'<a href="#{esc(term_id(t))}">{esc(t)} ↓</a>' for t in terms) + "</p>"
    return f"""{head(f"{code} 期末回忆 · {course['title']}", f"CityU {code} {course['title']} 考生期末回忆整理", f"exam/{code}.html")}
<body>
<div class="page">
{site_header(depth=1)}
<p class="back-link"><a href="{link(f"course/{code}.html", depth=1)}">← 返回 {esc(code)} 课程页</a></p>
<main id="main" class="prose" tabindex="-1">
<div class="course-hero">
<h1><span class="code">{esc(code)}</span>期末回忆</h1>
<p class="sub">{esc(course["title"])}</p>
{jump_html}
</div>
<div class="disclaimer">以下内容来自考生考后回忆整理，不是官方试卷，也不能当作标准答案。请按学期核对，课程考核可能已改。缺图、缺数值或题干不全处保持原样，不补造条件。</div>
{resource_html}
{body}
</main>
{site_footer()}
</div>
</body></html>"""


def render_about() -> str:
    return f"""{head("关于 · 城大 MSc CS 选课参考", "数据来源、可信度说明与免责声明", "about.html")}
<body>
<div class="page">
{site_header("关于")}
{site_back_link()}
<main id="main" class="prose" tabindex="-1">
<h1>关于本站</h1>
<h2>数据来源</h2>
<p>课程信息来自 <a href="https://www.cs.cityu.edu.hk/en/academic-programmes/msc-computer-science/curriculum/structures">CityU CS 官网</a>。评价来自小红书帖子及评论区，由 <a href="https://github.com/jackwener/xhs-cli" target="_blank" rel="noopener">xhs-cli</a> 采集后整理成摘要；每条仍保留原帖链接，便于核对。</p>
<h2>形成性参考说明</h2>
<p>本站标签描述的是<strong>来源之间的说法一致程度</strong>，不是对课程质量的最终评判。选课请结合官方课纲、个人背景与整理后的来源摘要。</p>
<h2>可信度说明</h2>
<ul>
<li><span class="badge badge-confirmed">多源一致</span> — 2 篇及以上独立帖子说法一致，或帖子与评论区相互印证</li>
<li><span class="badge badge-reported">单源提及</span> — 仅 1 篇来源提及，或同一帖子内重复提及</li>
<li><span class="badge badge-disputed">存疑</span> — 帖子与评论区或其他来源说法冲突；显示票数最多的说法，打平时显示「说法不一」</li>
</ul>
<p>同一种说法，每篇帖子或每条评论只算一票。标签由关键词自动提取，可能有误，请以原帖为准。</p>
{render_changelog()}
<h2>免责声明</h2>
<p>本站为非官方选课参考，不保证信息完整或最新。选课请以 CityU 官方通知与课程大纲为准。期末回忆来自考生整理，不是官方试卷。</p>
</main>
{site_footer()}
</div>
</body></html>"""


def main() -> None:
    global BASE_PATH
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true", help="Build for local preview (root paths, no /CityU-CS-Guide prefix)")
    args = parser.parse_args()
    if args.local:
        BASE_PATH = ""

    ensure_dirs()
    courses = load_courses()
    picks = load_picks()
    pick_codes = {item["code"] for item in picks.get("courses") or [] if item.get("code")}
    SITE_DIST.mkdir(parents=True, exist_ok=True)
    (SITE_DIST / ".nojekyll").write_text("", encoding="utf-8")
    shutil.copytree(SITE_ASSETS, SITE_DIST / "assets", dirs_exist_ok=True)
    course_dir = SITE_DIST / "course"
    course_dir.mkdir(exist_ok=True)
    exam_dir = SITE_DIST / "exam"
    exam_dir.mkdir(exist_ok=True)

    (SITE_DIST / "index.html").write_text(render_index(courses, picks), encoding="utf-8")
    (SITE_DIST / "about.html").write_text(render_about(), encoding="utf-8")
    exam_n = 0
    for course in courses:
        (course_dir / f"{course['code']}.html").write_text(
            render_course(course, courses, {"code": course["code"]} if course["code"] in pick_codes else None),
            encoding="utf-8",
        )
        review = load_review(course["code"]) or {}
        exam_path = exam_dir / f"{course['code']}.html"
        if review.get("examRecalls"):
            exam_path.write_text(render_exam(course), encoding="utf-8")
            exam_n += 1
        elif exam_path.exists():
            exam_path.unlink()

    print(f"Built site to {SITE_DIST}: {len(courses)} course pages + {exam_n} exam pages + index + about")


if __name__ == "__main__":
    main()
