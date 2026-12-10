"""Render a nature-reader source map and reading guide as a single offline HTML."""

import argparse
import base64
import hashlib
from html import escape
import json
import math
from pathlib import Path
import re
from urllib.parse import quote

from word_math import TOKEN_RE, math_html
import manuscript_check

from reader_references import References, author_records, export_fields


TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "reader.html"
SCRIPT = TEMPLATE.with_name("reader.js")
AGENT_SCRIPT = TEMPLATE.with_name("reader_agent.js")
STUDY_SCRIPT = TEMPLATE.with_name("reader_study.js")
QUALITY_SCRIPT = TEMPLATE.with_name("reader_quality.js")
KATEX = TEMPLATE.with_name("katex")
SOURCE_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
PLACEHOLDER = re.compile(r"@@([A-Z_]+)@@")
DOI_PATTERN = re.compile(r"10\.\d{4,9}/[^\s<>\"']+", re.IGNORECASE)
CHART_TYPES = {"column", "bar", "stacked"}
SERIES_COLORS = 14


# ---------------------------------------------------------------- input helpers

def read_object(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path.name}: {error}") from error
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return data


def field(record, name):
    value = record.get(name)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{name} must be text")
    return value.strip()


def label(zh, en):
    return {"zh": zh, "en": en}


def localized(value, context, optional=False):
    # First-version guides used plain Chinese strings.
    if isinstance(value, str):
        value = {"zh": value}
    if value is None and optional:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be text or a zh/en object")
    result = {lang: field(value, lang) for lang in ("zh", "en")}
    if not optional and not any(result.values()):
        raise ValueError(f"{context} needs text")
    return result


def objects(value, context, required=False):
    if value is None and not required:
        return []
    if not isinstance(value, list) or (required and not value):
        expected = "a non-empty array" if required else "an array"
        raise ValueError(f"{context} needs {expected}")
    if not all(isinstance(entry, dict) for entry in value):
        raise ValueError(f"{context} entries must be objects")
    return value


def text_list(value):
    """Accept a string, a list of strings, or a zh/en object; return a zh/en dict."""
    if isinstance(value, list):
        joined = "; ".join(item.strip() for item in value if isinstance(item, str) and item.strip())
        return label(joined, joined)
    if isinstance(value, str):
        return label(value.strip(), value.strip())
    if isinstance(value, dict):
        return localized(value, "paper text", optional=True)
    return {}


# ---------------------------------------------------------------- HTML helpers

def bilingual(texts, css_class=""):
    """Content text: bilingual view shows both languages."""
    parts = []
    for language, html_lang in (("zh", "zh-Hans"), ("en", "en")):
        value = texts.get(language)
        if value:
            cls = f' class="{css_class}"' if css_class else ""
            switch = f' data-content-lang="{language}"' if texts.get("en") and texts.get("zh") else ""
            parts.append(f'<span{cls}{switch} lang="{html_lang}">{escape(value)}</span>')
    return "".join(parts)


def ui(zh, en=None, raw=False):
    """Interface text: Chinese in bilingual and Chinese views, English in the English view."""
    en = en if en else zh
    zh = zh if zh else en
    if not raw:
        zh, en = escape(zh), escape(en)
    if zh == en:
        return zh
    return f'<span data-ui="zh">{zh}</span><span data-ui="en">{en}</span>'


def ui_texts(texts):
    return ui(texts.get("zh", ""), texts.get("en", ""))


def paragraph(content, css="card-body"):
    return f'<div class="{css}">{bilingual(content)}</div>' if any(content.values()) else ""


def analogy(content):
    if not any(content.values()):
        return ""
    tag = ui("打个比方（假设的场景）", "An everyday comparison (made up)")
    return f'<div class="analogy"><span class="analogy-tag">{tag}</span>{paragraph(content)}</div>'


def empty(zh, en):
    return f'<p class="reader-empty">{ui(zh, en)}</p>'


def plain_title(texts):
    zh, en = texts.get("zh", ""), texts.get("en", "")
    if zh and en and zh != en:
        return f"{zh} / {en}"
    return zh or en


# ---------------------------------------------------------------- source blocks

def source_label(block):
    page = block.get("page")
    block_id = block["id"]
    texts = label(block_id, block_id)
    if type(page) is int and page > 0:
        texts = label(f"第 {page} 页 {block_id}", f"p. {page}, {block_id}")
    if block.get("confidence") == "low":
        texts["zh"] += "（待核对）"
        texts["en"] += " (verify)"
    return texts


def source_blocks(source_map):
    records = source_map.get("blocks")
    if not isinstance(records, list) or not records:
        raise ValueError("source_map.json needs a non-empty blocks array")

    blocks = {}
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("each source block must be an object")
        block_id = field(record, "id")
        if not SOURCE_ID.fullmatch(block_id):
            raise ValueError(f"invalid source block ID: {block_id!r}")
        if block_id in blocks:
            raise ValueError(f"duplicate source block ID: {block_id}")
        blocks[block_id] = {
            **record,
            "id": block_id,
            "original_text": field(record, "original_text"),
            "translation": field(record, "translation"),
        }
    return blocks


class Glossary:
    """Underline the first use of each glossary term in every block."""

    def __init__(self, source_map):
        self.entries = []
        for index, entry in enumerate(objects(source_map.get("glossary"), "glossary")):
            term = field(entry, "term")
            translation = field(entry, "translation")
            if not term and not translation:
                continue
            note = localized(entry.get("note"), f"glossary {term} note", optional=True)
            self.entries.append({"term": term, "translation": translation, "note": note})
        self.original = self._pattern("term", english=True)
        self.translated = self._pattern("translation", english=False)

    def _pattern(self, key, english):
        alternatives = []
        order = sorted(range(len(self.entries)), key=lambda i: -len(self.entries[i][key]))
        for index in order:
            value = self.entries[index][key]
            if len(value) < 2:
                continue
            body = re.escape(escape(value))
            if english:
                group = "(?:" if value.isupper() else "(?i:"
                body = f"(?<![A-Za-z0-9]){group}{body})(?![A-Za-z0-9])"
            alternatives.append(f"(?P<g{index}>{body})")
        return re.compile("|".join(alternatives)) if alternatives else None

    def annotate(self, escaped_text, original, used=None):
        pattern = self.original if original else self.translated
        if pattern is None:
            return escaped_text
        if used is None:
            used = set()

        def wrap(match):
            index = int(match.lastgroup[1:])
            if index in used:
                return match.group(0)
            used.add(index)
            return f'<span class="term" data-term="{index}" tabindex="0">{match.group(0)}</span>'

        return pattern.sub(wrap, escaped_text)

    def data(self):
        return [{"term": e["term"], "translation": e["translation"], "note": e["note"]} for e in self.entries]


class Figures:
    """Embed each figure once and let later copies reuse the same image."""

    def __init__(self, source_map, source_root):
        self.records = {}
        for figure in objects(source_map.get("figures"), "source_map.json figures"):
            fig_id = field(figure, "id")
            if not SOURCE_ID.fullmatch(fig_id) or fig_id in self.records:
                raise ValueError(f"invalid or duplicate figure ID: {fig_id!r}")
            self.records[fig_id] = figure
        self.root = source_root
        self.embedded = set()

    def by_caption(self, block_id):
        return [f for f in self.records.values() if field(f, "caption_id") == block_id]

    def after(self, block_id, captions):
        return [
            f for f in self.records.values()
            if field(f, "placed_after") == block_id and field(f, "caption_id") not in captions
        ]

    def image(self, figure):
        fig_id = figure["id"]
        alt = escape(field(figure, "alt_text") or fig_id)
        if fig_id in self.embedded:
            return f'<img data-same-as="{fig_id}" alt="{alt}" loading="lazy" data-zoom="{fig_id}">'
        src = image_data(field(figure, "image_path"), self.root)
        if not src:
            return empty("这张图没能放进网页，请看原文。", "This figure could not be included; see the original paper.")
        self.embedded.add(fig_id)
        return f'<img id="figimg-{fig_id}" src="{src}" alt="{alt}" loading="lazy" data-zoom="{fig_id}">'


def image_data(path_text, source_root):
    if not path_text or source_root is None:
        return ""
    try:
        path = source_root / path_text
        if not path.is_relative_to(source_root):
            return ""
        path = path.resolve()
        if not path.is_relative_to(source_root):
            return ""
        data = path.read_bytes()
    except (OSError, ValueError):
        return ""
    formats = {
        b"\x89PNG\r\n\x1a\n": "png",
        b"\xff\xd8\xff": "jpeg",
        b"GIF87a": "gif",
        b"GIF89a": "gif",
    }
    for signature, extension in formats.items():
        if data.startswith(signature):
            break
    else:
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            extension = "webp"
        elif data.lstrip()[:5] in (b"<?xml", b"<svg ") and b"<script" not in data.lower():
            extension = "svg+xml"
        else:
            return ""
    payload = base64.b64encode(data).decode("ascii")
    return f"data:image/{extension};base64,{payload}"


def equations_by_id(source_map):
    found = {}
    for entry in objects(source_map.get("equations"), "source_map.json equations"):
        eq_id = field(entry, "id")
        if not SOURCE_ID.fullmatch(eq_id) or eq_id in found:
            raise ValueError(f"invalid or duplicate equation ID: {eq_id!r}")
        found[eq_id] = entry
    return found


def insert_standalone_equations(ordered, blocks, equations):
    """Equations that are not blocks but name a placed_after block become their own blocks."""
    linked = set(blocks)
    for block in ordered:
        linked.update(ref for ref in block.get("refs") or [] if isinstance(ref, str))
    for eq_id, entry in equations.items():
        anchor = field(entry, "placed_after")
        if eq_id in linked or anchor not in blocks or not field(entry, "latex"):
            continue
        block = {
            "id": eq_id, "type": "equation", "page": entry.get("page"),
            "original_text": field(entry, "latex"), "translation": "",
            "confidence": entry.get("confidence"),
        }
        blocks[eq_id] = block
        ordered.insert(ordered.index(blocks[anchor]) + 1, block)


def block_actions(block):
    block_id = block["id"]
    return (
        f'<div class="block-actions"><a class="source-label" href="#source-{block_id}">{bilingual(source_label(block))}</a>'
        f'<span class="block-tools">'
        f'<button type="button" class="mini-button" data-read-block="{block_id}">{ui("讲解", "Explain")}</button>'
        f'<button type="button" class="mini-button" data-note-block="{block_id}">{ui("记笔记", "Note")}</button>'
        f'<button type="button" class="mini-button" data-copy-block="{block_id}">{ui("复制", "Copy")}</button>'
        f'<button type="button" class="mini-button" data-fav-block="{block_id}">{ui("收藏", "Save")}</button>'
        f'</span></div>'
    )


def render_equation(block, equations):
    block_id = block["id"]
    entry = equations.get(block_id)
    if entry is None:
        entry = next((equations[r] for r in block.get("refs") or [] if r in equations), {})
    latex = field(entry, "latex") or block["original_text"]
    number = field(entry, "equation_number") if entry else ""
    confidence = entry.get("confidence") or block.get("confidence")
    flag = f'<span class="low-confidence">{ui("公式可能识别有误，请对照原文", "May be misread; check the original")}</span>' if confidence == "low" else ""
    number_html = f'<span class="equation-number">({escape(number)})</span>' if number else '<span></span>'
    crop = image_data(field(entry, "image_path"), Figures.root_for_equations) if entry else ""
    image = f'<img class="equation-image" src="{crop}" alt="Equation {escape(number or block_id)}">' if crop else ""
    note = paragraph(label(block["translation"], ""), "translation-note") if block["translation"] and not TOKEN_RE.search(block["translation"]) else ""
    if TOKEN_RE.search(latex):
        drawn = with_word_math(escape(latex), display=True)
        return (
            f'<section class="source-block source-equation" id="block-{block_id}" data-source-block="{block_id}" data-page="{block.get("page") or ""}">'
            f'{block_actions(block)}'
            f'<div class="equation-row" id="source-{block_id}" tabindex="-1"><div class="equation-tex word-equation">{drawn}{flag}</div>{number_html}</div>'
            f'{note}</section>'
        )
    return (
        f'<section class="source-block source-equation" id="block-{block_id}" data-source-block="{block_id}" data-page="{block.get("page") or ""}">'
        f'{block_actions(block)}'
        f'<div class="equation-row" id="source-{block_id}" tabindex="-1"><div class="equation-tex" data-latex="{escape(latex)}"><code>{escape(latex)}</code>{flag}</div>{number_html}</div>'
        f'{image}{note}</section>'
    )


WORD_MATH = {}
PLAN = {}


def with_word_math(markup, display=False):
    """Swap ⟦M0001⟧ tokens for the formula drawn from the Word preview."""
    def swap(match):
        entry = WORD_MATH.get(match[1])
        html = math_html(entry, display) if entry else ""
        if not html:
            return f'<span class="word-math missing" title="{escape(match[1])}">{ui("［公式未能转换，请看原文］", "[formula not converted; see the original]")}</span>'
        token = escape(match[0])
        readable = escape(f"[公式 {entry.get('alt') or match[1]}]")
        return f'<span class="reader-math word-math-wrap{" display" if display else ""}"><span class="math-source" hidden>{readable}</span><span class="math-lines">{html}</span></span>'
    return TOKEN_RE.sub(swap, markup)


def clip_tokens(text, size):
    """Shorten text without cutting a ⟦M0001⟧ marker or a $...$ formula in half."""
    if len(text) <= size:
        return text
    cut = size
    for match in re.finditer(r"\u27e6[^\u27e7]*\u27e7|\$[^$\n]+\$", text):
        if match.start() < cut < match.end():
            cut = match.end()
            break
    return text[:cut]


def render_table(block):
    rows = block.get("rows")
    if not isinstance(rows, list) or not rows or not all(isinstance(r, list) for r in rows):
        return ""
    # Header rows: the first row plus any row a header cell spans into.
    header = 1
    for cell in rows[0]:
        if isinstance(cell, dict) and type(cell.get("rowspan")) is int:
            header = max(header, min(cell["rowspan"], len(rows) - 1, 6))
    out = []
    for i, row in enumerate(rows[:400]):
        cells = []
        for cell in row[:60]:
            if not isinstance(cell, dict):
                continue
            tag = "th" if i < header else "td"
            span = "".join(f' {k}="{int(cell[k])}"' for k in ("colspan", "rowspan")
                           if type(cell.get(k)) is int and 1 < cell[k] < 200)
            text = escape(str(cell.get("text", ""))).replace("\n", "<br>")
            cells.append(f"<{tag}{span}>{with_word_math(text)}</{tag}>")
        out.append("<tr>" + "".join(cells) + "</tr>")
    head, body = "".join(out[:header]), "".join(out[header:])
    return f'<div class="word-table" role="region" tabindex="0"><table><thead>{head}</thead><tbody>{body}</tbody></table></div>'


def render_block(block, glossary, figures, equations, references):
    block_id = block["id"]
    kind = block.get("type") or "paragraph"
    if kind == "equation":
        return render_equation(block, equations)
    original = with_word_math(references.annotate(block["original_text"], block_id, glossary, True)) or ui("这段原文没有提取到。", "The original text of this passage is missing.")
    translation = with_word_math(references.annotate(block["translation"], block_id, glossary, False))
    table = render_table(block) if kind in ("table", "table_row") else ""
    if table:
        original = table
    page = block.get("page") or ""
    css = {"heading": "source-heading", "caption": "source-caption", "table": "source-table",
           "table_row": "source-table", "note": "source-note"}.get(kind, "source-paragraph")
    if not block["translation"] or not block["original_text"]:
        outer, inner, css_name = ("h2", "span", "heading-row") if kind == "heading" else ("div", "div", "single-passage")
        value = translation or original
        body = (f'<{outer} class="{css_name}"><{inner} class="original" '
                f'id="source-{block_id}" tabindex="-1">{value}</{inner}></{outer}>')
    elif kind == "heading":
        body = (
            f'<h2 class="heading-row"><span class="original" id="source-{block_id}" tabindex="-1" data-content-lang="en" lang="en">{original}</span>'
            f'<span class="translation" id="translation-{block_id}" tabindex="-1" data-content-lang="zh" lang="zh-Hans">{translation}</span></h2>'
        )
    else:
        body = (
            f'<div class="bi-pair"><div class="original" id="source-{block_id}" tabindex="-1" data-content-lang="en" lang="en">{original}</div>'
            f'<div class="translation" id="translation-{block_id}" tabindex="-1" data-content-lang="zh" lang="zh-Hans">{translation}</div></div>'
        )
    pictures = ""
    for figure in figures.by_caption(block_id):
        pictures += (
            f'<figure class="source-figure" id="figure-{figure["id"]}"><span class="figure-id">{escape(figure["id"])}</span>'
            f'{figures.image(figure)}<span class="figure-hint">{ui("点击看大图", "Click to enlarge")}</span></figure>'
        )
    html = (
        f'<section class="source-block {css}" id="block-{block_id}" data-source-block="{block_id}" data-page="{page}">'
        f'{block_actions(block)}{pictures}{body}</section>'
    )
    for figure in figures.after(block_id, figures.caption_ids):
        html += (
            f'<figure class="source-figure" id="figure-{figure["id"]}"><span class="figure-id">{escape(figure["id"])}</span>'
            f'{figures.image(figure)}<span class="figure-hint">{ui("点击看大图", "Click to enlarge")}</span></figure>'
        )
    return html


def evidence(sources, blocks, context):
    if not isinstance(sources, list) or not sources or not all(isinstance(s, str) for s in sources):
        raise ValueError(f"{context} needs one or more source IDs")
    selected = []
    for block_id in dict.fromkeys(sources):
        if block_id not in blocks:
            raise ValueError(f"{context} cites unknown source block: {block_id}")
        if not blocks[block_id]["original_text"]:
            raise ValueError(f"{context} cites a block with no original text: {block_id}")
        selected.append(blocks[block_id])
    return selected


def source_links(selected):
    if not selected:
        return ""
    items = [
        f'<li><a href="#source-{block["id"]}">{bilingual(source_label(block))}</a></li>'
        for block in selected
    ]
    return f'<ul class="source-links">{"".join(items)}</ul>'


# ---------------------------------------------------------------- guide panels

def card_title(record, context, number=None):
    texts = localized(record.get("title"), f"{context} title")
    if number is not None:
        texts = {lang: f"{number}. {value}" if value else "" for lang, value in texts.items()}
    return f"<h3>{bilingual(texts)}</h3>"


def render_overview(guide, blocks, ordered, glossary):
    cards = objects(guide.get("cards"), "guide.json cards", required=True)
    html = []
    for index, card in enumerate(cards, start=1):
        context = f"guide card {index}"
        title = card_title(card, context)
        body = paragraph(localized(card.get("body"), f"{context} body"))
        example = analogy(localized(card.get("analogy"), f"{context} analogy", optional=True))
        links = source_links(evidence(card.get("sources"), blocks, context))
        html.append(f'<article class="guide-card">{title}{body}{example}{links}</article>')

    headings = [block for block in ordered if block.get("type") == "heading" and block["original_text"]]
    if headings:
        items = []
        for block in headings:
            page = block.get("page")
            page_text = f"p.{page}" if type(page) is int else ""
            name = bilingual(label(block["translation"], block["original_text"]))
            items.append(f'<li><a href="#source-{block["id"]}"><span>{name}</span><small>{page_text}</small></a></li>')
        html.append(
            f'<nav class="section-index" aria-labelledby="section-index-title"><h3 id="section-index-title">'
            f'{ui("各节一览", "Sections")}</h3><ul>{"".join(items)}</ul></nav>'
        )
    if glossary.entries:
        rows = []
        for index, entry in enumerate(glossary.entries):
            note = bilingual(entry["note"]) if any(entry["note"].values()) else ""
            rows.append(
                f'<div><dt>{escape(entry["term"] or entry["translation"])}<span>{escape(entry["translation"] if entry["term"] else "")}</span></dt>'
                f'<dd>{note}</dd></div>'
            )
        html.append(
            f'<section class="section-index"><h3>{ui("术语表", "Glossary")}</h3>'
            f'<dl class="glossary-list">{"".join(rows)}</dl></section>'
        )
    return "".join(html)


def render_close_read(guide, blocks, ordered, references):
    records = guide.get("close_read", {})
    if not isinstance(records, dict):
        raise ValueError("close_read must be an object keyed by source ID")
    for block_id, record in records.items():
        if block_id not in blocks:
            raise ValueError(f"close_read cites unknown source block: {block_id}")
        if not isinstance(record, dict):
            raise ValueError(f"close_read {block_id} must be an object")
    cards = []
    for index, block in enumerate(ordered):
        block_id = block["id"]
        context = f"close_read {block_id}"
        record = records.get(block_id, {})
        title = localized(record.get("title"), f"{context} title", optional=True)
        body = localized(record.get("body"), f"{context} body", optional=True)
        example = analogy(localized(record.get("analogy"), f"{context} analogy", optional=True))
        if not any(body.values()) and PLAN.get("depth", {}).get(block_id) == "ask":
            label_zh = PLAN.get("mode_label", "当前").split("：")[0]
            text = empty(f"按「{label_zh}」方案，这段没有预先写讲解。选中原文点「提问」，就能现问。",
                         "This reading plan leaves this passage for later. Select text and choose Ask.")
        else:
            text = paragraph(body) or empty("这段没有单独讲解，可以选中原文点「提问」。", "No explanation for this passage. Select text and choose Ask.")
        excerpt = ""
        if (block["original_text"] or block["translation"]) and block.get("type") not in {"heading", "equation"}:
            short = label(clip_tokens(block["translation"], 400), clip_tokens(block["original_text"], 600))
            parts = "".join(
                f'<span data-content-lang="{lang if all(short.values()) else "both"}" lang="{lang}">{with_word_math(references.annotate(text, block_id, None, lang == "en"))}</span>'
                for lang, text in short.items() if text
            )
            excerpt = f'<div class="excerpt" title="点击展开 / Click to expand">{parts}</div>'
        heading = bilingual(title) if any(title.values()) else bilingual(label(block["translation"], block["original_text"])) if block.get("type") == "heading" else ""
        kicker = f'<span class="card-kicker">{bilingual(source_label(block))}</span>'
        hidden = " hidden" if index else ""
        cards.append(
            f'<article class="guide-card close-card" data-close-block="{block_id}"{hidden}>'
            f'{kicker}{f"<h3>{heading}</h3>" if heading else ""}{excerpt}{text}{example}{source_links([block])}</article>'
        )
    return "".join(cards)


def render_reviews(guide, blocks):
    levels = {
        "major": label("要紧的问题", "Major"),
        "minor": label("小问题", "Minor"),
        "check": label("需要核对", "To check"),
    }
    cards = []
    for index, card in enumerate(objects(guide.get("reviews"), "reviews"), start=1):
        context = f"review item {index}"
        severity = field(card, "severity")
        if severity and severity not in levels:
            raise ValueError(f"{context} has unknown severity: {severity}")
        badge = f'<span class="review-severity">{bilingual(levels[severity])}</span>' if severity else "<span></span>"
        done = f'<label class="review-done"><input type="checkbox" data-review-done="{index}"> {ui("看过了", "Checked")}</label>'
        title = card_title(card, context)
        body = paragraph(localized(card.get("body"), f"{context} body"))
        links = source_links(evidence(card.get("sources"), blocks, context))
        cards.append(
            f'<article class="review-card" data-review="{index}" data-severity="{severity or "none"}">'
            f'<div class="review-top">{badge}{done}</div>{title}{body}{links}</article>'
        )
    return "".join(cards) or empty("这篇没有预先列出要核对的地方。", "No checks were prepared for this paper.")


def review_data(guide):
    result = []
    for card in objects(guide.get("reviews"), "reviews"):
        result.append({
            "severity": field(card, "severity"),
            "title": localized(card.get("title"), "review title"),
            "body": localized(card.get("body"), "review body"),
            "sources": [s for s in card.get("sources") or [] if isinstance(s, str)],
        })
    return result


# ---------------------------------------------------------------- writing analysis and related work

STEP_ROLES = {
    "background": label("先说大背景", "Big picture"),
    "context": label("再收窄", "Narrowing down"),
    "prior": label("别人做过什么", "What others did"),
    "gap": label("哪里还不够", "What’s missing"),
    "question": label("要回答的问题", "The question"),
    "approach": label("这篇怎么做", "What they did"),
    "evidence": label("拿什么证明", "The evidence"),
    "claim": label("得出什么", "What they claim"),
    "limit": label("还没做到的", "Limits"),
    "other": label("其他", "Other"),
}
RELATIONS = {
    "same_problem": label("同一问题", "Same problem"),
    "same_method": label("同类方法", "Similar method"),
    "baseline": label("拿来对比的", "Baseline"),
    "follow_up": label("后续工作", "Follow-up"),
    "survey": label("综述", "Survey"),
    "contrast": label("走另一条路", "Different route"),
    "other": label("有关联", "Related"),
}


def optional_sources(record, blocks, context):
    sources = record.get("sources")
    if sources in (None, []):
        return []
    return [block["id"] for block in evidence(sources, blocks, context)]


def text_or_empty(record, key, context):
    return localized(record.get(key), f"{context} {key}", optional=True)


def writing_data(guide, blocks):
    """Validate guide.writing and return a JSON-ready copy for the page script."""
    writing = guide.get("writing")
    if writing is None:
        return None
    if not isinstance(writing, dict):
        raise ValueError("writing must be an object")
    result = {}
    story = writing.get("storyline")
    if story is not None:
        if not isinstance(story, dict):
            raise ValueError("writing.storyline must be an object")
        steps = []
        for index, step in enumerate(objects(story.get("steps"), "writing.storyline steps", required=True), start=1):
            context = f"writing.storyline step {index}"
            role = field(step, "role") or "other"
            if role not in STEP_ROLES:
                raise ValueError(f"{context} has unknown role: {role}")
            name = localized(step.get("label"), f"{context} label", optional=True)
            steps.append({
                "role": role,
                "label": name if any(name.values()) else STEP_ROLES[role],
                "body": localized(step.get("body"), f"{context} body"),
                "sources": [b["id"] for b in evidence(step.get("sources"), blocks, context)],
            })
        result["storyline"] = {"pattern": text_or_empty(story, "pattern", "writing.storyline"), "steps": steps}
    funnel = writing.get("funnel")
    if funnel is not None:
        if not isinstance(funnel, dict):
            raise ValueError("writing.funnel must be an object")
        section = field(funnel, "section")
        if section and (section not in blocks or blocks[section].get("type") != "heading"):
            raise ValueError(f"writing.funnel section must be a heading block: {section}")
        levels = []
        for index, level in enumerate(objects(funnel.get("levels"), "writing.funnel levels", required=True), start=1):
            context = f"writing.funnel level {index}"
            levels.append({
                "label": localized(level.get("label"), f"{context} label"),
                "body": localized(level.get("body"), f"{context} body"),
                "template": text_or_empty(level, "template", context),
                "sources": [b["id"] for b in evidence(level.get("sources"), blocks, context)],
            })
        result["funnel"] = {"section": section, "note": text_or_empty(funnel, "note", "writing.funnel"), "levels": levels}
    pairs = []
    for index, pair in enumerate(objects(writing.get("contributions"), "writing.contributions"), start=1):
        context = f"writing.contributions item {index}"
        pairs.append({
            "gap": localized(pair.get("gap"), f"{context} gap"),
            "contribution": localized(pair.get("contribution"), f"{context} contribution"),
            "evidence": text_or_empty(pair, "evidence", context),
            "sources": [b["id"] for b in evidence(pair.get("sources"), blocks, context)],
        })
    if pairs:
        result["contributions"] = pairs
    sections = []
    seen = set()
    for index, section in enumerate(objects(writing.get("sections"), "writing.sections"), start=1):
        context = f"writing.sections item {index}"
        heading = field(section, "id")
        if heading not in blocks or blocks[heading].get("type") != "heading":
            raise ValueError(f"{context} id must be a heading block: {heading!r}")
        if heading in seen:
            raise ValueError(f"{context} repeats section {heading}")
        seen.add(heading)
        moves = []
        for move_index, move in enumerate(objects(section.get("moves"), f"{context} moves", required=True), start=1):
            move_context = f"{context} move {move_index}"
            moves.append({
                "label": localized(move.get("label"), f"{move_context} label"),
                "body": localized(move.get("body"), f"{move_context} body"),
                "template": text_or_empty(move, "template", move_context),
                "sources": [b["id"] for b in evidence(move.get("sources"), blocks, move_context)],
            })
        sections.append({
            "id": heading,
            "title": text_or_empty(section, "title", context),
            "purpose": text_or_empty(section, "purpose", context),
            "moves": moves,
            "transition": text_or_empty(section, "transition", context),
            "reuse": text_or_empty(section, "reuse", context),
        })
    if sections:
        result["sections"] = sections
    return result or None


def innovation_data(raw, items, blocks):
    if raw is None:
        return None  # Older guides still support interactive discussion.
    if not isinstance(raw, dict):
        raise ValueError("related.innovation must be an object")
    refs = {x for item in items for x in (item["doi"], item["url"], item["title"]) if x}
    result = {}
    for group, keys in (("contributions", ("title", "body")),
                        ("ideas", ("title", "gap", "transfer", "feasibility", "test", "limit", "question"))):
        rows = result[group] = []
        for n, entry in enumerate(objects(raw.get(group), group, required=True), 1):
            ctx = f"related.innovation.{group}[{n}]"
            row = {key: localized(entry.get(key), ctx + "." + key) for key in keys}
            row["sources"] = [b["id"] for b in evidence(entry.get("sources"), blocks, ctx)]
            if group == "ideas":
                ref = field(entry, "reference")
                if (refs or ref) and ref not in refs:
                    raise ValueError(f"{ctx} needs a matching related paper DOI, URL or title")
                row["reference"] = ref
            rows.append(row)
        if not rows:
            raise ValueError(f"related.innovation needs {group}")
    return result


def related_data(guide, blocks):
    related = guide.get("related")
    if related is None:
        return None
    if not isinstance(related, dict):
        raise ValueError("related must be an object")
    items = []
    for index, item in enumerate(objects(related.get("items"), "related.items"), start=1):
        context = f"related item {index}"
        title = field(item, "title")
        if not title:
            raise ValueError(f"{context} needs a title")
        relation = field(item, "relation") or "other"
        if relation not in RELATIONS:
            raise ValueError(f"{context} has unknown relation: {relation}")
        doi = doi_value(item)
        url = field(item, "url")
        if url and not re.match(r"https?://", url):
            raise ValueError(f"{context} url must start with http(s)://")
        year = item.get("year")
        items.append({
            "title": title,
            "authors": author_list(item),
            "year": year if type(year) is int else None,
            "venue": field(item, "venue"),
            "doi": doi,
            "url": url or (f"https://doi.org/{doi}" if doi else ""),
            "relation": relation,
            "similar": text_or_empty(item, "similar", context),
            "different": text_or_empty(item, "different", context),
            "borrow": text_or_empty(item, "borrow", context),
            "sources": optional_sources(item, blocks, context),
        })
    query = related.get("query")
    if query is not None and (not isinstance(query, str) or len(query) > 300):
        raise ValueError("related.query must be a short English keyword string")
    return {
        "query": (query or "").strip(),
        "note": text_or_empty(related, "note", "related"),
        "source": field(related, "source"),
        "as_of": field(related, "as_of"),
        "innovation": innovation_data(related.get("innovation"), items, blocks),
        "items": items,
    }


# ---------------------------------------------------------------- paper heading

def bibliographic_value(paper, key):
    value = paper.get(key)
    if isinstance(value, str):
        return value.strip()
    if type(value) is int:
        return str(value)
    return ""


def doi_value(paper):
    doi = bibliographic_value(paper, "doi")
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi, flags=re.IGNORECASE)
    return doi if DOI_PATTERN.fullmatch(doi) else ""


def author_list(paper):
    authors = paper.get("authors")
    if isinstance(authors, str):
        authors = [name.strip() for name in re.split(r",|;|\band\b", authors)]
    if not isinstance(authors, list):
        return []
    return [a["name"] for a in author_records(authors)]


def render_paper_head(paper, guide, blocks):
    sep = '<span class="sep">•</span>'
    items = []
    venue = bibliographic_value(paper, "venue")
    year = bibliographic_value(paper, "year")
    volume = bibliographic_value(paper, "volume")
    issue = bibliographic_value(paper, "issue")
    pages = bibliographic_value(paper, "pages")
    citation = " ".join(part for part in (venue, year) if part)
    if volume:
        citation += ("; " if citation else "") + volume + (f"({issue})" if issue else "")
    if pages:
        citation += (": " if volume else (", " if citation else "")) + pages
    published = bibliographic_value(paper, "publication_date")
    if citation or published:
        date = ui(f"，{published} 上线", f", online {published}") if published else ""
        items.append(escape(citation) + date)
    doi = doi_value(paper)
    if doi:
        doi_url = "https://doi.org/" + quote(doi, safe="/")
        items.append(f'<a href="{escape(doi_url)}" target="_blank" rel="noopener">DOI: {escape(doi)}</a>')
    rank = paper.get("journal_rank")
    if isinstance(rank, dict) and rank.get("year") is not None:
        scheme = localized(rank.get("scheme"), "journal_rank scheme", optional=True)
        value = localized(rank.get("value"), "journal_rank value", optional=True)
        rank_year = bibliographic_value(rank, "year")
        if any(scheme.values()) and any(value.values()) and rank_year:
            items.append(
                f'<span title="{escape(rank_year)}">'
                f'{ui(scheme.get("zh") + value.get("zh"), (scheme.get("en") or scheme.get("zh")) + " " + (value.get("en") or value.get("zh")))}</span>'
            )
    count = paper.get("citation_count")
    source = bibliographic_value(paper, "citation_source")
    as_of = bibliographic_value(paper, "citation_as_of")
    if type(count) is int and count >= 0 and source and as_of:
        items.append(
            f'<span title="{escape(as_of)}">{ui(f"被引 {count:,} 次（{source}）", f"Cited {count:,} times ({source})")}</span>'
        )
    for index, fact in enumerate(objects(guide.get("metadata"), "metadata"), start=1):
        context = f"metadata item {index}"
        name = localized(fact.get("label"), f"{context} label")
        value = localized(fact.get("value"), f"{context} value")
        first = evidence(fact.get("sources"), blocks, context)[0]
        items.append(
            f'<a href="#source-{first["id"]}" title="{escape(plain_title(name))}">{ui_texts(value)}</a>'
        )
    venue_line = f'<p class="venue-line">{sep.join(items)}</p>' if items else ""

    title = field(paper, "title")
    title_zh = field(paper, "title_zh")
    if title and title_zh:
        heading = (
            f'<span class="paper-title-en" data-content-lang="en" lang="en">{escape(title)}</span>'
            f'<span class="paper-title-zh" data-content-lang="zh" lang="zh-Hans">{escape(title_zh)}</span>'
        )
    else:
        heading = f'<span class="paper-title-en">{escape(title or title_zh or "论文阅读器")}</span>'
    authors = author_list(paper)
    byline = f'<p class="paper-byline">{escape(", ".join(authors))}</p>' if authors else ""
    extra = []
    affiliations = text_list(paper.get("affiliations"))
    if any(affiliations.values()):
        extra.append(f'{ui("单位：", "Affiliations: ")}{bilingual(affiliations)}')
    funding = text_list(paper.get("funding"))
    if any(funding.values()):
        extra.append(f'{ui("资助：", "Funding: ")}{bilingual(funding)}')
    affil = "".join(f'<p class="paper-affil">{line}</p>' for line in extra)

    tools = [
        '<div id="paper-export"></div>',
    ]
    if doi:
        tools.append(
            f'<a class="chip-button" href="https://doi.org/{escape(quote(doi, safe="/"))}" target="_blank" rel="noopener">'
            f'{ui("去出版社看原文", "Open publisher page")}</a>'
        )
    tools.append(f'<button type="button" class="chip-button" data-fav-paper aria-pressed="false">☆ {ui("收藏全文", "Save paper")}</button>')
    tools.append(f'<button type="button" class="chip-button" data-export-md>{ui("把笔记导出成 Markdown", "Export notes")}</button>')
    return (
        f'{venue_line}<h1 id="paper-title">{heading}</h1>{byline}{affil}'
        f'<div class="paper-tools">{"".join(tools)}</div>'
    )


# ---------------------------------------------------------------- charts

def format_number(value):
    if value is None:
        return "—"
    if float(value).is_integer() and abs(value) < 1e15:
        return f"{int(value):,}"
    return format(value, ",.6g")


def nice_step(raw):
    if raw <= 0:
        return 1
    exponent = math.floor(math.log10(raw))
    fraction = raw / 10 ** exponent
    for nice in (1, 2, 2.5, 5, 10):
        if fraction <= nice:
            return nice * 10 ** exponent
    return 10 ** (exponent + 1)


def color(index):
    return f"var(--s{(index % SERIES_COLORS) + 1})"


def svg_label(texts, x, y, anchor="middle", rotate=None, limit=16):
    parts = []
    for lang in ("zh", "en"):
        value = texts.get(lang) or texts.get("en" if lang == "zh" else "zh") or ""
        shown = value if len(value) <= limit else value[: limit - 1] + "…"
        transform = f' transform="rotate({rotate} {x:.1f} {y:.1f})"' if rotate else ""
        parts.append(
            f'<text data-ui="{lang}" x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}"{transform}>'
            f'<title>{escape(value)}</title>{escape(shown)}</text>'
        )
    if parts[0].split(">", 1)[1] == parts[1].split(">", 1)[1]:
        return parts[0].replace(' data-ui="zh"', "")
    return "".join(parts)


def legend(headings):
    items = "".join(
        f'<li><span class="swatch" style="background:{color(i)}"></span>{ui_texts(h)}</li>'
        for i, h in enumerate(headings)
    )
    return f'<ul class="chart-legend">{items}</ul>'


def render_column(categories, headings, numbers, unit):
    width, height = 600, 250
    rotate = len(categories) > 6 or max(len(c.get("zh") or c.get("en")) for c in categories) > 7
    left, right, top = 50, 8, 12
    bottom = 62 if rotate else 28
    plot_w, plot_h = width - left - right, height - top - bottom
    maximum = max((v for values in numbers for v in values if v is not None), default=0)
    step = nice_step((maximum or 1) / 4)
    ceiling = step * max(1, math.ceil((maximum or 1) / step))
    parts = []
    ticks = int(round(ceiling / step))
    for i in range(ticks + 1):
        value = step * i
        y = top + plot_h * (1 - value / ceiling)
        parts.append(f'<line class="grid" x1="{left}" x2="{width - right}" y1="{y:.1f}" y2="{y:.1f}"/>')
        parts.append(f'<text x="{left - 6}" y="{y + 3:.1f}" text-anchor="end">{escape(format_number(round(value, 10)))}</text>')
    parts.append(f'<line class="axis" x1="{left}" x2="{width - right}" y1="{top + plot_h}" y2="{top + plot_h}"/>')
    group = plot_w / len(categories)
    bar = min(group * 0.74 / len(numbers), 30)
    base = top + plot_h
    unit_text = plain_title(unit)
    for c_index, category in enumerate(categories):
        start = left + group * c_index + (group - bar * len(numbers)) / 2
        for s_index, values in enumerate(numbers):
            value = values[c_index]
            x = start + bar * s_index
            tip = escape(f"{plain_title(category)} · {plain_title(headings[s_index])}: {format_number(value)} {unit_text}")
            if value is None:
                parts.append(f'<text class="missing" x="{x + bar / 2:.1f}" y="{base - 3:.1f}" text-anchor="middle"><title>{tip}</title>×</text>')
                continue
            h = plot_h * value / ceiling
            h = max(h, 1.2)
            parts.append(
                f'<rect class="bar" x="{x + 0.6:.1f}" y="{base - h:.1f}" width="{max(bar - 1.2, 1):.1f}" height="{h:.1f}" rx="1.5" '
                f'style="fill:{color(s_index)}"><title>{tip}</title></rect>'
            )
        cx = left + group * (c_index + 0.5)
        if rotate:
            parts.append(svg_label(category, cx + 3, base + 12, "end", -40, 14))
        else:
            parts.append(svg_label(category, cx, base + 16, "middle", None, max(6, int(group / 6.5))))
    svg = f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{escape(unit_text)}">{"".join(parts)}</svg>'
    return f'<div class="chart chart-column">{svg}</div>'


def render_hbar(categories, headings, numbers):
    maximum = max((v for values in numbers for v in values if v is not None), default=0) or 1
    rows = []
    for c_index, category in enumerate(categories):
        tracks = []
        for s_index, values in enumerate(numbers):
            value = values[c_index]
            width = (value / maximum * 100) if value is not None else 0
            tracks.append(
                f'<div class="plot-track"><span class="plot-bar" style="width:{width:.3f}%;background:{color(s_index)}"></span>'
                f'<span class="plot-value">{format_number(value)}</span></div>'
            )
        rows.append(f'<div class="plot-row"><div class="plot-label">{ui_texts(category)}</div><div>{"".join(tracks)}</div></div>')
    return f'<div class="chart chart-bar">{"".join(rows)}</div>'


def render_stacked(categories, headings, numbers):
    rows = []
    for s_index, values in enumerate(numbers):
        total = sum(v for v in values if v is not None)
        segments = []
        for c_index, value in enumerate(values):
            if not value:
                continue
            share = value / total * 100 if total else 0
            tip = escape(f"{plain_title(categories[c_index])}: {format_number(value)} ({share:.1f}%)")
            segments.append(f'<span class="seg" style="width:{share:.4f}%;background:{color(c_index)}" title="{tip}"></span>')
        missing = [plain_title(categories[i]) for i, v in enumerate(values) if v is None]
        miss = f'<p class="chart-unit">{ui("没有数据：", "No data: ")}{escape("、".join(missing))}</p>' if missing else ""
        rows.append(
            f'<div class="stack-row"><div class="stack-head"><span>{ui_texts(headings[s_index])}</span>'
            f'<span class="stack-n">N = {format_number(total)}</span></div>'
            f'<div class="stack-bar">{"".join(segments)}</div>{miss}</div>'
        )
    single = len(numbers) == 1
    items = []
    for c_index, category in enumerate(categories):
        detail = ""
        if single:
            value = numbers[0][c_index]
            total = sum(v for v in numbers[0] if v is not None) or 1
            pct = f' <span class="pct">{value / total * 100:.1f}%</span>' if value is not None else ""
            detail = f" {format_number(value)}{pct}"
        items.append(f'<li><span class="swatch" style="background:{color(c_index)}"></span><span>{ui_texts(category)}{detail}</span></li>')
    return f'<div class="chart chart-stacked">{"".join(rows)}<ul class="stack-legend">{"".join(items)}</ul></div>'


def render_chart(chart, context):
    if not isinstance(chart, dict):
        raise ValueError(f"{context} chart must be an object")
    kind = field(chart, "type") or "column"
    if kind not in CHART_TYPES:
        raise ValueError(f"{context} chart type must be one of {sorted(CHART_TYPES)}")
    unit = localized(chart.get("unit"), f"{context} unit")
    category_values = chart.get("categories")
    if not isinstance(category_values, list) or not category_values:
        raise ValueError(f"{context} chart needs categories")
    categories = [localized(value, f"{context} category") for value in category_values]
    series = objects(chart.get("series"), f"{context} chart series", required=True)
    headings, numbers = [], []
    for record in series:
        headings.append(localized(record.get("label"), f"{context} series label"))
        values = record.get("values")
        if not isinstance(values, list) or len(values) != len(categories):
            raise ValueError(f"{context} series length does not match categories")
        for value in values:
            if value is None:
                continue
            if type(value) not in (float, int) or not 0 <= value <= 1.7976931348623157e308:
                raise ValueError(f"{context} chart values must be nonnegative finite numbers or null")
        numbers.append(values)

    if kind == "column":
        figure = render_column(categories, headings, numbers, unit)
        key = legend(headings)
    elif kind == "bar":
        figure = render_hbar(categories, headings, numbers)
        key = legend(headings)
    else:
        figure = render_stacked(categories, headings, numbers)
        key = ""
    unit_html = f'<p class="chart-unit">{ui("单位：", "Unit: ")}{ui_texts(unit)}</p>'

    cells = "".join(f'<th scope="col">{ui_texts(h)}</th>' for h in headings)
    body = "".join(
        f'<tr><th scope="row">{ui_texts(category)}</th>'
        + "".join(f"<td>{format_number(values[i])}</td>" for values in numbers)
        + "</tr>"
        for i, category in enumerate(categories)
    )
    table = (
        f'<details class="chart-data"><summary>{ui("看具体数字", "Show the numbers")}</summary><div class="table-wrap">'
        f'<table><caption>{ui_texts(unit)}</caption><thead><tr><th scope="col">{ui("类别", "Category")}</th>{cells}</tr></thead>'
        f'<tbody>{body}</tbody></table></div></details>'
    )
    return figure + key + unit_html + table


# ---------------------------------------------------------------- visuals panel

def figure_card(figure, figures, blocks):
    caption = blocks.get(field(figure, "caption_id"))
    caption_html = ""
    if caption:
        caption_html = f'<figcaption>{bilingual(label(caption["translation"], caption["original_text"]))}</figcaption>'
    return f'<figure class="source-figure">{figures.image(figure)}{caption_html}</figure>'


def render_visuals(guide, blocks, ordered, figures):
    cards, gallery, cited_tables = [], {}, set()
    shown_figures = set()

    def register(key, kind, title, caption, refs, category="", design=None):
        refs = list(dict.fromkeys(ref for ref in refs if ref in blocks))
        gallery.setdefault(key, {
            "id": key, "kind": kind, "title": title, "caption": caption,
            "refs": refs, "page": str(blocks[refs[0]].get("page") or "") if refs else "",
            "category": category, "design": design or {},
        })
        return f'<div class="fg-action" data-collect="{key}"></div>'

    def original(fig_id, title, extra=(), category="", design=None):
        figure = figures.records[fig_id]
        content = figure_card(figure, figures, blocks)
        if fig_id not in figures.embedded:
            return content
        caption_id = field(figure, "caption_id")
        caption = blocks.get(caption_id, {})
        text = label(caption.get("translation", ""), caption.get("original_text", "") or field(figure, "alt_text"))
        refs = [caption_id, field(figure, "placed_after"), *extra]
        return content + register("figure-" + fig_id, "figure", title, text, refs, category, design)

    for index, card in enumerate(objects(guide.get("visuals"), "visuals"), start=1):
        context = f"visual item {index}"
        selected = evidence(card.get("sources"), blocks, context)
        refs = [b["id"] for b in selected]
        title = localized(card.get("title"), f"{context} title")
        body = localized(card.get("body"), f"{context} body", True)
        design = localized(card.get("design"), f"{context} design", True)
        category = field(card, "figure_type")
        content = card_title(card, context) + paragraph(body)
        chart = card.get("chart")
        if chart is not None:
            markup = render_chart(chart, context)
            # Keep distinct redraws of one table separate, even after the guide is reordered.
            identity = json.dumps([sorted(refs), chart], sort_keys=True, ensure_ascii=False)
            key = "chart-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
            content += f'<div data-plot="{key}">{markup}</div>'
            content += register(key, "chart", title, body, refs, field(chart, "type") or "column", design)
            cited_tables.update(b["id"] for b in selected if b.get("type") in {"table", "table_row"})
        fig_id = field(card, "asset")
        if fig_id:
            if fig_id not in figures.records:
                raise ValueError(f"{context} cites unknown figure: {fig_id}")
            content += original(fig_id, title, refs, category, design)
            shown_figures.add(fig_id)
        if any(design.values()):
            content += '<aside class="fg-design"><strong>' + ui("这张图怎么画", "Design notes") + '</strong>' + paragraph(design) + '</aside>'
        cards.append(f'<article class="visual-card">{content}{source_links(selected)}</article>')
    for fig_id, figure in figures.records.items():
        if fig_id in shown_figures:
            continue
        title = label(f"原图 {fig_id}", f"Figure {fig_id}")
        picture = original(fig_id, title)
        references = (field(figure, "caption_id"), field(figure, "placed_after"))
        selected = [blocks[ref] for ref in dict.fromkeys(references) if ref in blocks]
        cards.append(f'<article class="visual-card"><h3>{ui_texts(title)}</h3>{picture}{source_links(selected)}</article>')
    for block in ordered:
        if block.get("type") not in {"table", "table_row"}:
            continue
        ref = block["id"]
        # Use the opening table label when the source provides one, keeping the full text below.
        title = label(re.split(r"[。\n]", block["translation"], 1)[0][:60] or f"原表 · {ref}",
                      re.split(r"\.\s|\n", block["original_text"], 1)[0][:90] or f"Table · {ref}")
        text = label(block["translation"], block["original_text"])
        action = register("table-" + ref, "table", title, text, [ref], "table")
        if ref not in cited_tables:
            cards.append(f'<article class="visual-card"><h3>{ui_texts(title)}</h3>{paragraph(text)}{action}{source_links([block])}</article>')
    html = "".join(cards) or empty("这篇没有可以展示的图表。", "No figures or chart data for this paper.")
    return html, list(gallery.values())


# ---------------------------------------------------------------- contents drawer

def render_toc(ordered, figures, blocks, eq_numbers=None):
    eq_numbers = eq_numbers or {}
    parts = []
    headings = [b for b in ordered if b.get("type") == "heading" and b["original_text"]]
    if headings:
        links = "".join(
            f'<li><a class="toc-link" href="#source-{b["id"]}" data-toc-block="{b["id"]}">'
            f'<span data-content-lang="zh">{escape(b["translation"] or b["original_text"])}</span>'
            f'<small data-content-lang="en">{escape(b["original_text"])}</small></a></li>'
            for b in headings
        )
        parts.append(f'<p class="toc-group">{ui("章节", "Sections")}</p><ul class="toc-list">{links}</ul>')
    visuals = []
    for fig_id, figure in figures.records.items():
        caption = blocks.get(field(figure, "caption_id"))
        text = caption["translation"] or caption["original_text"] if caption else fig_id
        original = caption["original_text"] if caption else fig_id
        visuals.append(
            f'<li><a class="toc-link" href="#figure-{fig_id}"><span data-content-lang="zh">{escape(text[:60])}</span>'
            f'<small data-content-lang="en">{escape(original[:70])}</small></a></li>'
        )
    for block in ordered:
        if block.get("type") == "table":
            visuals.append(
                f'<li><a class="toc-link" href="#source-{block["id"]}" data-toc-block="{block["id"]}">'
                f'<span data-content-lang="zh">{escape((block["translation"] or block["original_text"])[:60])}</span>'
                f'<small data-content-lang="en">{escape(block["original_text"][:70])}</small></a></li>'
            )
    if visuals:
        parts.append(f'<p class="toc-group">{ui("图和表", "Figures and tables")}</p><ul class="toc-list">{"".join(visuals)}</ul>')
    equations = [b for b in ordered if b.get("type") == "equation"]
    if equations:
        links = "".join(
            f'<li><a class="toc-link" href="#source-{b["id"]}" data-toc-block="{b["id"]}">'
            f'{ui("式 (" + eq_numbers[b["id"]] + ")", "Eq. (" + eq_numbers[b["id"]] + ")") if eq_numbers.get(b["id"]) else escape(b["id"])}'
            f'<small>p.{escape(str(b.get("page") or "?"))} · {escape(b["id"])}</small></a></li>'
            for b in equations
        )
        parts.append(f'<p class="toc-group">{ui("公式", "Equations")}</p><ul class="toc-list">{links}</ul>')
    pages = {}
    for block in ordered:
        page = block.get("page")
        if type(page) is int and page > 0 and page not in pages:
            pages[page] = block["id"]
    if pages:
        chips = "".join(
            f'<a href="#source-{block_id}" data-toc-page="{page}">p.{page}</a>' for page, block_id in sorted(pages.items())
        )
        parts.append(f'<p class="toc-group">{ui("页码", "Pages")}</p><div class="toc-pages">{chips}</div>')
    return "".join(parts) or empty("这篇没有分节标题。", "This paper has no section headings.")


# ---------------------------------------------------------------- assembly

def render_reader(source_map, guide, source_root=None, shelf_url="", badge="PAPER READER"):
    paper = source_map.get("paper", {})
    if not isinstance(paper, dict):
        raise ValueError("source_map.json paper must be an object")
    title = field(paper, "title")
    title_zh = field(paper, "title_zh")
    page_title = title_zh or title or "论文阅读器"
    if source_root is not None:
        source_root = source_root.resolve()
    Figures.root_for_equations = source_root
    WORD_MATH.clear()
    for key, entry in (source_map.get("math") or {}).items():
        if isinstance(key, str) and isinstance(entry, dict):
            WORD_MATH[key] = entry
    blocks = source_blocks(source_map)
    ordered = list(blocks.values())
    if all(type(block.get("order")) is int for block in ordered):
        ordered.sort(key=lambda block: block["order"])
    equations = equations_by_id(source_map)
    insert_standalone_equations(ordered, blocks, equations)
    glossary = Glossary(source_map)
    figures = Figures(source_map, source_root)
    figures.caption_ids = {field(f, "caption_id") for f in figures.records.values() if field(f, "caption_id") in blocks}

    identity = doi_value(paper).lower() or "\n".join([title, *(block["original_text"] for block in ordered)])
    references = References(source_map, guide, ordered, blocks)
    # Keep the original for identity and bibliographic indexing. Only the template
    # expects English first in paired passages. Legacy maps already use that order.
    if source_map.get("source_language") == "zh":
        for block in ordered:
            if block.get("type") != "equation" and block["translation"] and block["original_text"]:
                block["original_text"], block["translation"] = block["translation"], block["original_text"]
    source_html = "\n".join(render_block(block, glossary, figures, equations, references) for block in ordered)
    passages = [b for b in ordered if b.get("type", "paragraph") == "paragraph" and (b["original_text"] or b["translation"])]
    paired = sum(bool(b["original_text"] and b["translation"]) for b in passages)
    coverage = ""
    if paired < len(passages):
        coverage = '<p class="paper-affil">' + ui(
            f'正文有 {paired}/{len(passages)} 段中英对照。其余段落保留原文，可选中文字点「翻译」。',
            f'{paired}/{len(passages)} body passages have parallel text. Other passages keep the original. Select text and choose Translate.'
        ) + '</p>'
    visuals, gallery = render_visuals(guide, blocks, ordered, figures)
    reader_data = {
        "gallery": gallery,
        "references": references.data,
        "paperKey": hashlib.sha256(identity.encode("utf-8")).hexdigest(),
        "blocks": [
            {"id": b["id"], "label": source_label(b), "page": b.get("page"), "type": b.get("type") or "paragraph"}
            for b in ordered
        ],
        "paper": {
            **export_fields(paper),
            "authorDetails": author_records(paper["authors"] if isinstance(paper.get("authors"), list) else author_list(paper)),
            "title": title, "title_zh": title_zh, "authors": author_list(paper),
            "venue": bibliographic_value(paper, "venue"), "year": bibliographic_value(paper, "year"),
            "volume": bibliographic_value(paper, "volume"), "issue": bibliographic_value(paper, "issue"),
            "pages": bibliographic_value(paper, "pages"), "doi": doi_value(paper),
        },
        "glossary": glossary.data(),
        "reviews": review_data(guide),
        "writing": writing_data(guide, blocks),
        "related": related_data(guide, blocks),
        # Manuscript self-check: the reviewer's judgement from guide.json, plus counts any page can show.
        "quality": manuscript_check.validate(guide.get("quality"), blocks, evidence, localized, objects),
        "qualityMetrics": manuscript_check.metrics(source_map),
        "labels": {"roles": STEP_ROLES, "relations": RELATIONS},
    }
    data_json = json.dumps(reader_data, ensure_ascii=False).replace("<", "\\u003c")
    shelf = ""
    if shelf_url:
        shelf = f'<a class="chip-button reader-shelf-link" href="{escape(shelf_url)}" title="回到书架"><svg class="i" viewBox="0 0 16 16" aria-hidden="true"><path d="M10 3.5 5.5 8l4.5 4.5"/></svg><span class="label-text">{ui("书架", "Library")}</span></a>'
    topbar_title = ui(title_zh or title, title or title_zh)

    content = {
        "TITLE": escape(page_title),
        # A paper without equations may still receive a mathematical answer in chat.
        "MATH_STYLE": (KATEX / "katex.min.css").read_text(encoding="utf-8"),
        "MATH_SCRIPT": (KATEX / "katex.min.js").read_text(encoding="utf-8").replace("</script", "<\\/script"),
        "SHELF_LINK": shelf,
        "BADGE": escape(badge),
        "TOPBAR_TITLE": topbar_title,
        "PAPER_HEAD": render_paper_head(paper, guide, blocks) + coverage,
        "SOURCE_BLOCKS": source_html,
        "TOC": render_toc(ordered, figures, blocks, {k: field(v, "equation_number") for k, v in equations.items()}),
        "OVERVIEW": render_overview(guide, blocks, ordered, glossary),
        "CLOSE_READ": render_close_read(guide, blocks, ordered, references),
        "VISUALS": visuals,
        "CHART_STYLE": TEMPLATE.with_name("charts.css").read_text(encoding="utf-8"),
        "GALLERY_STYLE": TEMPLATE.with_name("figure_library.css").read_text(encoding="utf-8"),
        "LIBRARY_STYLE": TEMPLATE.with_name("library.css").read_text(encoding="utf-8"),
        "LIBRARY_SCRIPT": TEMPLATE.with_name("library.js").read_text(encoding="utf-8").replace("</script", "<\\/script"),
        "REF_STYLE": TEMPLATE.with_name("reader_references.css").read_text(encoding="utf-8"),
        "EXPORT_STYLE": TEMPLATE.with_name("citation_export.css").read_text(encoding="utf-8"),
        "FORMAT_SCRIPT": TEMPLATE.with_name("citation_formats.js").read_text(encoding="utf-8").replace("</script", "<\\/script"),
        "EXPORT_SCRIPT": TEMPLATE.with_name("citation_export.js").read_text(encoding="utf-8").replace("</script", "<\\/script"),
        "REF_SCRIPT": TEMPLATE.with_name("reader_references.js").read_text(encoding="utf-8").replace("</script", "<\\/script"),
        "GALLERY_SCRIPT": TEMPLATE.with_name("figure_library.js").read_text(encoding="utf-8").replace("</script", "<\\/script"),
        "REVIEWS": render_reviews(guide, blocks),
        "READER_DATA": data_json,
        "READER_SCRIPT": SCRIPT.read_text(encoding="utf-8").replace("</script", "<\\/script"),
        "AGENT_SCRIPT": AGENT_SCRIPT.read_text(encoding="utf-8").replace("</script", "<\\/script"),
        "STUDY_SCRIPT": STUDY_SCRIPT.read_text(encoding="utf-8").replace("</script", "<\\/script"),
        "QUALITY_SCRIPT": QUALITY_SCRIPT.read_text(encoding="utf-8").replace("</script", "<\\/script"),
    }
    template = TEMPLATE.read_text(encoding="utf-8")
    return PLACEHOLDER.sub(lambda match: content[match[1]], template)


def check_plan_coverage(plan, guide):
    records = guide.get("close_read", {})
    if not isinstance(records, dict):
        raise ValueError("close_read must be an object keyed by source ID")
    gaps = []
    for key, depth in (plan.get("depth") or {}).items():
        fields = ("body", "analogy") if depth == "full" else ("body",) if depth == "brief" else ()
        record = records.get(key, {}) if isinstance(records.get(key, {}), dict) else {}
        missing = [k for k in fields if not any(localized(record.get(k), f"close_read {key} {k}", optional=True).values())]
        if missing:
            gaps.append(key + " (" + ", ".join(missing) + ")")
    if gaps:
        raise ValueError("按阅读计划还有段落没写讲解，请补齐 guide.json 的 close_read 后重新生成。缺项 " + ", ".join(gaps))


def check_paragraph_coverage(source, guide):
    records = guide.get("close_read", {})
    if not isinstance(records, dict):
        raise ValueError("close_read must be an object keyed by source ID")
    gaps = []
    for key, block in source_blocks(source).items():
        if (block.get("type") or "paragraph") not in {"paragraph", "text"} or not block["original_text"]:
            continue
        record = records.get(key, {})
        if not isinstance(record, dict):
            raise ValueError(f"close_read {key} must be an object")
        missing = [k for k in ("body", "analogy") if not any(localized(
            record.get(k), f"close_read {key} {k}", optional=True).values())]
        if missing:
            gaps.append(key + " (" + ", ".join(missing) + ")")
    if gaps:
        raise ValueError("逐段精读未完成，请补齐 guide.json 的 close_read 后重新生成。缺项 " + ", ".join(gaps))


def check_writing_coverage(source, guide):
    """Require chapter cards and evidence from each substantive subsection."""
    import re
    rows = sorted(source["blocks"], key=lambda b: b.get("order", 0))
    headings, owner, errors = {}, {}, []
    parent = None
    current = None
    for b in rows:
        key = b["id"]
        if b.get("type") == "heading":
            title = b.get("original_text", "").strip().lstrip("# ").strip()
            if re.fullmatch(r"(?:\d+\.?\s*)?(参考文献|references|bibliography|致谢|acknowledg(?:e)?ments?|funding|author contributions|conflicts? of interest)\s*[:：]?", title, re.I) or b.get("writing_exclude_reason","").strip():
                current = parent = None
                continue
            nested = int(b.get("level") or 1)>1 or re.match(r"^\d+(?:\.\d+)+\b",title)
            if not nested or not parent:
                parent = key
            headings[key] = (parent,title)
            current = key
        elif current and b.get("type") in ("paragraph","table","equation","caption") and b.get("original_text","").strip():
            owner[key] = current
    if not headings:
        raise ValueError("写法检查未找到正文标题。核对导入的 heading 和层级。")
    sections = (guide.get("writing") or {}).get("sections") or []
    cards = {s.get("id") for s in sections}
    covered = set()
    def filled(v):
        if isinstance(v,dict):
            return all(str(v.get(k) or '').strip() for k in ('zh','en'))
        return isinstance(v,str) and bool(v.strip())
    for s in sections:
        sid=s.get("id")
        if sid not in headings:
            continue
        for k in ("purpose","transition","reuse"):
            if not filled(s.get(k)): errors.append(f"{sid} 缺 {k}")
        if not s.get("moves"): errors.append(f"{sid} 缺 moves")
        for i,m in enumerate(s.get("moves",[]),1):
            for k in ("label","body","template"):
                if not filled(m.get(k)): errors.append(f"{sid} 动作 {i} 缺 {k}")
            inside={owner[x] for x in m.get("sources",[]) if x in owner and headings[owner[x]][0]==headings[sid][0]}
            if not inside: errors.append(f"{sid} 动作 {i} 缺本章正文出处")
            covered.update(inside)
    required=set(owner.values())
    for key,(top,title) in headings.items():
        if key==top and key not in cards: errors.append(f"{key} {title} 缺章节卡")
        if key in required and key not in covered: errors.append(f"{key} {title} 缺本节写法及出处")
    if errors:
        raise ValueError("逐节写法未完成，请补齐 writing.sections 并重新渲染：\n"+"\n".join(errors))
    print(f"Writing: {len(cards)} cards, {len(required)} sections with text checked.")



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-map", type=Path, required=True)
    parser.add_argument("--guide", type=Path, required=True)
    parser.add_argument("--plan", type=Path, help="reading plan from depth_plan.py; only its passages must be explained")
    parser.add_argument("--partial-writing", action="store_true", help="Only for explicitly limited or omitted writing analysis")
    parser.add_argument("--partial-close-read", action="store_true", help="Allow explicitly requested excerpts or quick previews with incomplete paragraph explanations")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--shelf-url", default="", help="link for the 返回书架 button, e.g. index.html")
    parser.add_argument("--badge", default="PAPER READER", help="text of the badge in the top bar")
    args = parser.parse_args()

    if args.output.suffix.lower() != ".html":
        parser.error("--output needs an .html file")
    if args.output.resolve() in {args.source_map.resolve(), args.guide.resolve(), TEMPLATE, SCRIPT, AGENT_SCRIPT, STUDY_SCRIPT, QUALITY_SCRIPT}:
        parser.error("--output must be a separate file")
    try:
        source, guide = read_object(args.source_map), read_object(args.guide)
        PLAN.clear()
        if args.plan:
            PLAN.update(read_object(args.plan))
            if PLAN.get("format") != "nature-browser-reader-plan":
                raise ValueError(f"{args.plan.name} is not a reading plan from depth_plan.py")
        if args.partial_close_read:
            pass
        elif PLAN:
            check_plan_coverage(PLAN, guide)
        else:
            check_paragraph_coverage(source, guide)
        if not args.partial_writing:
            check_writing_coverage(source, guide)
        else:
            print("Partial writing analysis requested. Report omissions at delivery.")
        html = render_reader(
            source, guide, args.source_map.resolve().parent,
            shelf_url=args.shelf_url, badge=args.badge,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(html, encoding="utf-8")
        if guide.get("quality") is None:
            print("Manuscript check: no guide.quality yet. The panel shows the five rules and counts only; "
                  "see references/manuscript-check.md to add the review.")
        else:
            rules = {r["rule"]: r["status"] for r in guide["quality"]["rules"]}
            print("Manuscript check: " + ", ".join(f"{k} {v}" for k, v in rules.items()))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(args.output)


if __name__ == "__main__":
    main()
