"""HTML -> structure-aware chunks with extracted, quotable facts."""
from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import datetime, date
from html.parser import HTMLParser
from urllib.parse import urljoin

from ..domain import (classify_topic, detect_products, rank_for)
from ..guard import looks_like_injection
from ..textutil import norm_ws, parse_date


@dataclass
class ParsedPage:
    title: str = ""
    lang: str = "en"
    meta: dict = field(default_factory=dict)
    canonical: str | None = None
    blocks: list[tuple] = field(default_factory=list)  # ('h', level, text) | ('p', text) | ('li', text, ordered) | ('tr', cells, is_header)
    text: str = ""


class _Parser(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.page = ParsedPage()
        self._skip = 0
        self._buf: list[str] = []
        self._tag: str | None = None
        self._in_title = False
        self._row: list[str] | None = None
        self._row_header = False
        self._cell: list[str] | None = None
        self._list_stack: list[str] = []
        self._all_text: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.SKIP:
            self._skip += 1
            return
        if tag == "html" and a.get("lang"):
            self.page.lang = a["lang"].split("-")[0].lower()
        elif tag == "title":
            self._in_title = True
        elif tag == "meta" and (a.get("name") or "").startswith("au:"):
            self.page.meta[a["name"][3:]] = a.get("content", "")
        elif tag == "link" and a.get("rel") == "canonical" and a.get("href"):
            self.page.canonical = a["href"]
        elif tag in ("h1", "h2", "h3", "h4", "p", "li"):
            self._flush()
            self._tag = tag
        elif tag in ("ul", "ol"):
            self._flush()
            self._list_stack.append(tag)
        elif tag == "tr":
            self._row, self._row_header = [], False
        elif tag in ("td", "th"):
            self._cell = []
            if tag == "th":
                self._row_header = True

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self._skip = max(0, self._skip - 1)
            return
        if tag == "title":
            self._in_title = False
        elif tag in ("h1", "h2", "h3", "h4", "p", "li"):
            self._flush()
            self._tag = None
        elif tag in ("ul", "ol") and self._list_stack:
            self._list_stack.pop()
        elif tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(norm_ws(" ".join(self._cell)))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if any(self._row):
                self.page.blocks.append(("tr", self._row, self._row_header))
            self._row = None

    def handle_data(self, data):
        if self._skip:
            return
        if self._in_title:
            self.page.title += data
            return
        if self._cell is not None:
            self._cell.append(data)
            self._all_text.append(data)
            return
        if self._tag:
            self._buf.append(data)
            self._all_text.append(data)

    def _flush(self):
        text = norm_ws(" ".join(self._buf))
        self._buf = []
        if not text or not self._tag:
            return
        if self._tag in ("h1", "h2", "h3", "h4"):
            self.page.blocks.append(("h", int(self._tag[1]), text))
        elif self._tag == "li":
            ordered = bool(self._list_stack and self._list_stack[-1] == "ol")
            self.page.blocks.append(("li", text, ordered))
        else:
            self.page.blocks.append(("p", text))


def parse_html(html: str) -> ParsedPage:
    p = _Parser()
    p.feed(html)
    p.close()
    p.page.title = norm_ws(p.page.title)
    p.page.text = norm_ws(" ".join(p._all_text))
    return p.page


_LABEL_RE = re.compile(r"^([^:]{2,45}):\s+(.+)$")
_RATE_PERIOD = re.compile(r"\brates? offered\b.*\bduring the period\b", re.I)
_DATE_TOKEN = (r"(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|"
               r"\d{1,2}[-/][A-Za-z]{3,9}[-/]\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|"
               r"[A-Za-z]{3,9}[^A-Za-z0-9]{0,5}\d{4})")
_DATE_RANGE = re.compile(rf"({_DATE_TOKEN})\s*(?:to|through|till|until|up to|upto|[-–—])\s*({_DATE_TOKEN})", re.I)
_EFFECTIVE_START = re.compile(r"\b(?:effective|applicable)\s+(?:from|date)\b|\bw\.?e\.?f\.?\b", re.I)
_MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
                "October", "November", "December")
_MONTHS = {alias: n for n, name in enumerate(_MONTH_NAMES, 1) for alias in (name.lower(), name[:3].lower())}


def _period_date(value: str, *, end: bool = False) -> date | None:
    """Parse common date forms used in official rate/charge period statements."""
    value = re.sub(r"(\d)(?:st|nd|rd|th)\b", r"\1", value.strip(), flags=re.I)
    normalized = re.sub(r"[^A-Za-z0-9./-]", " ", value).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%y", "%d/%m/%y",
                "%d.%m.%y", "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%d-%B-%Y",
                "%d/%b/%Y", "%d/%B/%Y"):
        try:
            return datetime.strptime(normalized, fmt).date()
        except ValueError:
            pass
    month_year = re.fullmatch(r"([A-Za-z]{3,9})\s*(\d{4})", normalized)
    if month_year:
        month = _MONTHS.get(month_year.group(1).lower())
        if month:
            year = int(month_year.group(2))
            return date(year, month, monthrange(year, month)[1] if end else 1)
    return parse_date(normalized)


def _explicit_period_end(text: str) -> str | None:
    match = _DATE_RANGE.search(text)
    if not match:
        return None
    end = _period_date(match.group(2), end=True)
    return end.isoformat() if end else None


def _fact(chunk_id: str, n: int, **kw) -> dict:
    return {"id": f"{chunk_id}/f{n}", "chunk_id": chunk_id, **kw}


def build_chunks(url: str, page: ParsedPage, *, last_crawled: str, today=None) -> tuple[list[dict], dict]:
    """Return (chunks, page_info). Chunks containing injection text are quarantined (dropped, flagged)."""
    meta = page.meta
    page_type = meta.get("page-type", "generic")
    canonical = urljoin(url, page.canonical) if page.canonical else url
    expiry = meta.get("expiry") or None
    effective_to = meta.get("effective-to") or None
    rank = rank_for(page_type, expiry or effective_to, today)
    page_product = meta.get("product") or None
    base = {
        "url": canonical, "canonical_url": canonical, "title": page.title, "page_type": page_type,
        "rank": rank, "published": meta.get("published"), "effective_from": meta.get("effective-from"),
        "effective_to": effective_to, "expiry": expiry,
        "reviewed": meta.get("reviewed"), "doc_version": meta.get("doc-version"),
        "last_crawled": last_crawled, "lang": page.lang,
    }

    sections: list[dict] = []
    stack: list[tuple[int, str]] = []
    cur = {"breadcrumb": [page.title], "blocks": []}

    def start(breadcrumb):
        nonlocal cur
        if cur["blocks"]:
            sections.append(cur)
        cur = {"breadcrumb": breadcrumb, "blocks": []}

    for b in page.blocks:
        if b[0] == "h":
            level, text = b[1], b[2]
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, text))
            crumbs = [page.title] + [t for _, t in stack if t != page.title]
            start(crumbs)
        else:
            cur["blocks"].append(b)
    if cur["blocks"]:
        sections.append(cur)

    chunks: list[dict] = []
    quarantined = 0
    active_rate_period_end: str | None = base["effective_to"]
    for si, sec in enumerate(sections):
        chunk_id = f"{canonical}#s{si}"
        heading = sec["breadcrumb"][-1]
        lines: list[str] = []
        facts: list[dict] = []
        header_row: list[str] = []
        n_item = 0
        def add_fact(**kw):
            fact = _fact(chunk_id, len(facts), **kw)
            if page_type in ("interest_rates", "charges_schedule") and active_rate_period_end:
                fact["effective_to"] = active_rate_period_end
            facts.append(fact)

        for blk in sec["blocks"]:
            kind = blk[0]
            block_text = " ".join(blk[1]) if kind == "tr" else str(blk[1])
            period_end = _explicit_period_end(block_text)
            if period_end:
                active_rate_period_end = period_end
            elif _EFFECTIVE_START.search(block_text):
                active_rate_period_end = None
            if kind == "tr":
                cells, is_header = blk[1], blk[2]
                if is_header:
                    header_row = cells
                    continue
                if len(cells) >= 2:
                    label, value = cells[0], " | ".join(c for c in cells[1:] if c)
                    quote = f"{label}: {value}"
                    lines.append(quote)
                    add_fact(kind="row", label=label, value=value, quote=quote, headers=header_row)
                else:
                    lines.append(cells[0])
                    add_fact(kind="sentence", label=heading, value=cells[0], quote=cells[0])
            elif kind == "li":
                n_item += 1
                text, ordered = blk[1], blk[2]
                lines.append(f"{n_item}. {text}" if ordered else f"- {text}")
                add_fact(kind="item", label=heading, value=text, quote=text, ordered=ordered)
            else:  # paragraph
                text = blk[1]
                lines.append(text)
                m = _LABEL_RE.match(text)
                if m:
                    add_fact(kind="row", label=m.group(1), value=m.group(2), quote=text)
                elif (page_type == "faq" or _in_faq(sec["breadcrumb"])) and len(sec["breadcrumb"]) >= 3:
                    add_fact(kind="qa", label=heading, value=text, quote=text)
                else:
                    add_fact(kind="sentence", label=heading, value=text, quote=text)

        text = "\n".join(lines)
        if looks_like_injection(text):
            quarantined += 1
            continue

        for f in facts:
            crumbs = " ".join(sec["breadcrumb"])
            if f["kind"] == "row":
                topic = classify_topic(f["label"]) or classify_topic(heading, crumbs)
            else:
                topic = classify_topic(heading) or classify_topic(crumbs)
            if page_type == "charges_schedule":
                topic = "schedule" if f["label"].lower().startswith("effective") or f["kind"] == "sentence" else "fees"
            elif page_type == "interest_rates":
                if f["label"].lower().startswith("effective"):
                    topic = "schedule"
                elif f["kind"] == "row" and "headers" in f:  # table row
                    topic = "interest"
                elif _RATE_PERIOD.search(f["value"]):  # "Rates offered ... during the period X to Y": the rates' period
                    topic = "interest"
                else:  # explanatory text on a rates page (formulas, examples, marketing) is not rate data
                    topic = None
            elif f["kind"] == "qa":
                f["alt_topic"] = classify_topic(f["label"])
                topic = "faq"
            f["topic"] = topic
            prods = detect_products(f["label"]) if f["kind"] == "row" else []
            f["product"] = prods[0] if len(prods) == 1 else page_product

        chunks.append({
            **base, "id": chunk_id, "breadcrumb": sec["breadcrumb"], "product": page_product,
            "text": text, "facts": facts, "flags": [],
        })

    info = {
        "url": canonical, "title": page.title, "page_type": page_type, "rank": rank, "lang": page.lang,
        "published": base["published"], "effective_from": base["effective_from"],
        "effective_to": base["effective_to"], "expiry": expiry,
        "reviewed": base["reviewed"], "doc_version": base["doc_version"], "product": page_product,
        "chunks": len(chunks), "quarantined_chunks": quarantined,
    }
    return chunks, info


def _in_faq(breadcrumb: list[str]) -> bool:
    return any("frequently asked" in b.lower() for b in breadcrumb)


def page_flags(info: dict, today) -> list[str]:
    """Mark explicit expiry and review age; dated rates/charges have no arbitrary age cutoff."""
    from ..domain import DEFAULT_REVIEW_AGE, REVIEW_AGE_DAYS

    flags: list[str] = []
    exp = parse_date(info.get("expiry") or info.get("effective_to"))
    if exp and exp < today:
        flags.append("expired")
    if info["page_type"] in ("charges_schedule", "interest_rates") and not (info.get("effective_from") or info.get("published")):
        flags.append("undated")
    reviewed = parse_date(info.get("reviewed") or info.get("published"))
    max_age = REVIEW_AGE_DAYS.get(info["page_type"])
    if max_age is None and info["page_type"] not in ("charges_schedule", "interest_rates"):
        max_age = DEFAULT_REVIEW_AGE
    if max_age is not None and reviewed and (today - reviewed).days > max_age and "expired" not in flags:
        flags.append("stale_review")
    if info.get("quarantined_chunks"):
        flags.append("injection_quarantined")
    return flags
