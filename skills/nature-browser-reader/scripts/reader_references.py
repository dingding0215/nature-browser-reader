"""Bind printed citation numbers to their bibliography, without renumbering the paper."""

from html import escape
import re
from urllib.parse import urlsplit

DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
DASH = r"[-‐‑‒–—−]"
SEP = r"[,，、;；]"
SUPER = "⁰¹²³⁴⁵⁶⁷⁸⁹"
GROUP = rf"(?:{SEP}|{DASH})"
BRACKET = rf"[\[［【]\s*\d{{1,5}}(?:\s*{GROUP}\s*\d{{1,5}})*\s*[\]］】](?!\()"
RAISED = rf"(?<![\d{SUPER}])[{SUPER}]{{1,5}}(?:\s*{GROUP}\s*[{SUPER}]{{1,5}})*(?![{SUPER}])"
MATH = r"\$\$.*?\$\$|\$[^$\n]+\$|\\\(.*?\\\)|\\\[.*?\\\]|" + r"\x60[^\x60\n]*\x60"
ENTRY = re.compile(r"(?m)^[ \t]*(?:[\[［【](\d{1,5})[\]］】]|(\d{1,5})[.)、．])[ \t]*(?=\S)")
DOI = re.compile(r"""10\.\d{4,9}/[^\s<>"']+""", re.I)
REF_TYPES = {"reference", "references", "bibliography", "reference_entry"}


def number(value):
    if not re.fullmatch(r"[1-9]\d{0,4}", str(value)):
        raise ValueError(f"invalid reference number: {value!r}")
    return str(value)


def expand(marker):
    result = []
    for piece in re.split(SEP, marker.strip("[]［］【】").translate(DIGITS)):
        ends = [int(v) for v in re.split(DASH, piece)]
        if ends[0] < 1 or not 0 <= ends[-1] - ends[0] <= 500:
            return []
        result.extend(str(n) for n in range(ends[0], ends[-1] + 1))
    return list(dict.fromkeys(result))


def url(value):
    if not value:
        return ""
    parts = urlsplit(value)
    if (parts.scheme not in {"https", "http"} or not parts.hostname or parts.username is not None
            or re.search(r"[\s\\\x00-\x1f]", value)):
        raise ValueError(f"invalid reference URL: {value!r}")
    return value


def pair(value):
    if not value:
        return {}
    if isinstance(value, str):
        return {"zh": value, "en": value}
    if not isinstance(value, dict) or any(not isinstance(value.get(k, ""), str) for k in ("zh", "en")):
        raise ValueError("reference text must be a string or zh/en object")
    return {k: value.get(k, "").strip() for k in ("zh", "en")}


def bibliography(ordered):
    """Only infer entries inside an identifiable reference list. Never use list order as ID."""
    active = False
    for block in ordered:
        text = block["original_text"]
        kind = block.get("type")
        first, _, rest = text.partition("\n")
        if re.fullmatch(r"(?:references|bibliography|literature cited|参考文献|参考资料)\s*[:：]?", first.strip(), re.I):
            active = True
            text = rest
        elif kind == "heading":
            active = False
        if not active and kind not in REF_TYPES:
            continue
        matches = list(ENTRY.finditer(text))
        for i, match in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            raw = text[match.end():end].strip()
            if raw:
                yield number(match[1] or match[2]), {"raw": raw, "source": block["id"]}


def author_records(authors):
    if isinstance(authors, str):
        authors = [authors]
    people = []
    for a in authors or []:
        if isinstance(a, str):
            a = {"name": a}
        if not isinstance(a, dict):
            raise ValueError("authors need a name")
        person = {k: str(a[k]).strip() for k in ("family", "given", "literal") if a.get(k)}
        name = a.get("name") or person.get("literal") or " ".join(
            person[k] for k in ("given", "family") if k in person)
        if not isinstance(name, str) or not name.strip():
            raise ValueError("authors need a name")
        people.append({**person, "name": name.strip(), "affiliation": pair(a.get("affiliation")), "url": url(a.get("url"))})
    return people


def export_fields(record):
    """Keep publication metadata separate from reader translations and explanatory notes."""
    fields = {k: str(record.get(k) or "").strip() for k in (
        "original_title", "language", "volume", "issue", "pages", "article_number",
        "journal_abbrev", "publication_type", "sentence_title",
    )}
    # A source map can point at a local PDF. Keep local paths out of exported references.
    target = record.get("url") or ""
    fields["url"] = url(target) if re.match(r"^https?://", target, re.I) else ""
    english = record.get("english") or {}
    if not isinstance(english, dict):
        raise ValueError("english must contain verified publication metadata")
    fields["english"] = {
        **{k: str(english.get(k) or "").strip() for k in ("title", "venue", "journal_abbrev", "sentence_title")},
        "authors": author_records(english.get("authors")),
    }
    return fields


def normalize(record, blocks):
    raw = record.get("raw", "")
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", record.get("doi", "").strip(), flags=re.I)
    if not doi and (match := DOI.search(raw)):
        doi = match[0].rstrip(".,;，。；")
        if doi.endswith(")") and doi.count(")") > doi.count("("):
            doi = doi[:-1]
    if doi and not DOI.fullmatch(doi):
        raise ValueError(f"invalid reference DOI: {doi!r}")
    people = author_records(record.get("authors"))
    links = [{"label": pair(item.get("label")), "url": url(item["url"])} for item in record.get("links", []) if item.get("url")]
    if record.get("url"):
        links.insert(0, {"label": {}, "url": url(record["url"])})
    for match in re.findall(r'https?://[^\s<>"\x27]+', raw):
        target = match.rstrip(".;,，。；")
        if not re.match(r"https?://(?:dx\.)?doi\.org/", target, re.I):
            try:
                links.append({"label": {}, "url": url(target)})
            except ValueError:
                pass
    source = record.get("source", "")
    uses = record.get("uses", {})
    if (source and source not in blocks) or not isinstance(uses, dict) or any(k not in blocks for k in uses):
        raise ValueError("unknown reference source or citation context block")
    fields = export_fields(record)
    venue = str(record.get("venue") or "")
    # Earlier guides sometimes put the example's volume, issue and pages in the journal field.
    packed = re.fullmatch(r"(.+?) · (\d+)(?:\(([^)]+)\))?, ([\w–—-]+)", venue)
    if packed and not any(fields[k] for k in ("volume", "issue", "pages", "article_number")):
        venue, fields["volume"], fields["issue"], fields["pages"] = packed.groups("")
    return {
        **fields,
        "raw": raw, "source": source, "doi": doi, "authors": people, "links": links,
        "venue": venue, "year": str(record.get("year") or ""),
        "title": pair(record.get("title")), "summary": pair(record.get("summary")),
        "basis": pair(record.get("basis")), "uses": {k: pair(v) for k, v in uses.items()}, "citedBy": [],
    }


class References:
    def __init__(self, source, guide, ordered, blocks):
        records = {}
        for key, fields in bibliography(ordered):
            if key in records:
                raise ValueError(f"duplicate bibliography number {key}; check the extracted reference list")
            records[key] = fields
        for doc in (source, guide):
            seen = set()
            for item in doc.get("references") or []:
                if not isinstance(item, dict) or "number" not in item:
                    if doc is source:
                        continue  # Unnumbered upstream metadata cannot be matched safely.
                    raise ValueError("guide.references needs numbered records")
                key = number(item["number"])
                if key in seen:
                    raise ValueError(f"duplicate reference {key}")
                seen.add(key)
                records.setdefault(key, {}).update(item)
        self.data = {key: normalize(value, blocks) for key, value in records.items()}
        self.entries = {v["source"] for v in self.data.values() if v["source"]}
        self.marks = {}
        for block_id, mapping in (guide.get("citation_marks") or {}).items():
            if block_id not in blocks or not isinstance(mapping, dict):
                raise ValueError(f"invalid citation_marks for {block_id}")
            block = blocks[block_id]
            for token, values in mapping.items():
                if not token or not isinstance(values, list) or not any(token in block[k] for k in ("original_text", "translation")):
                    raise ValueError(f"invalid citation marker {token!r} in {block_id}")
                keys = [number(n) for n in values]
                if any(k not in self.data for k in keys):
                    raise ValueError(f"unknown reference in {block_id}: {keys}")
                self.marks.setdefault(block_id, {})[token] = keys

    def annotate(self, text, block_id, glossary, original):
        used = set()

        def plain(value):
            return glossary.annotate(escape(value), original, used) if glossary else escape(value)

        explicit = self.marks.get(block_id, {})
        tokens = [re.escape(t) for t in sorted(explicit, key=len, reverse=True)]
        pattern = "|".join([f"(?P<math>{MATH})", *tokens, BRACKET, RAISED])
        parts, start = [], 0
        for match in re.finditer(pattern, text, re.S):
            token = match[0]
            if token in explicit:
                keys = explicit[token]
            elif match["math"]:
                # Glossary markup inside a TeX expression would split its delimiters.
                parts.extend((plain(text[start:match.start()]), escape(token)))
                start = match.end()
                continue
            elif token[0] in SUPER and re.search(r"(?:(?:^|[^\w])(?:mm|cm|km|m|s|h|kg|g|mol|Hz|Pa|[A-Za-z])|[\d⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]\s*[A-Za-zµ°]{1,3}|[/·]\s*[A-Za-zµ]{1,3}|\d[⁻⁺]?|[⁻⁺])$", text[:match.start()]):
                continue
            else:
                keys = expand(token)
            if not any(k in self.data for k in keys):
                continue
            for key in keys:
                if key in self.data and block_id not in self.entries and block_id not in self.data[key]["citedBy"]:
                    self.data[key]["citedBy"].append(block_id)
            parts.append(plain(text[start:match.start()]))
            parts.append(f'<button type="button" class="ref-marker" aria-controls="panel-refs" '
                         f'data-cites="{" ".join(keys)}">{escape(token)}</button>')
            start = match.end()
        parts.append(plain(text[start:]))
        return "".join(parts)
