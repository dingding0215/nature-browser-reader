"""Find candidate related works for a paper on OpenAlex and rank them by text similarity.

The output is a candidate list for writing guide.json "related": read the abstracts,
keep the works that are really comparable, and write similar / different / borrow
for each from the abstract and the paper. Nothing here is copied into the reader
automatically.
"""

import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

API = "https://api.openalex.org"
FIELDS = "id,doi,display_name,publication_year,cited_by_count,primary_location,authorships,abstract_inverted_index"
STOP = set("""a an the and or of to in on for with by from as at is are was were be been being this that these those it its
we our their they which who whom whose than then there here into onto over under via using use used based can may might will
would should could also such not no nor only both each more most less least very much many other others new novel paper study
propose proposed approach method methods results result show shows shown present presents presented problem problems system
systems model models data however while when where after before during between within without about through among two three one
first second high higher low lower large small different same well due further thus therefore since because either any all some
per non describe described whether especially possible known help continue address addressed examine recent explicitly alone run
real value change made make makes including include includes provide provides provided achieve achieved obtain obtained consider
considered""".split())


def tokens(text):
    words = []
    for word in re.split(r"[^a-z0-9]+", text.lower()):
        if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        if len(word) <= 2 or word in STOP or word.isdigit():
            continue
        words.append(word)
    return words + [f"{a} {b}" for a, b in zip(words, words[1:])]


def short_id(value):
    return re.sub(r"^https?://openalex\.org/", "", value or "", flags=re.I)


def clean_doi(value):
    return re.sub(r"^https?://(dx\.)?doi\.org/|^doi:\s*", "", (value or "").strip(), flags=re.I)


def abstract(index):
    if not isinstance(index, dict):
        return ""
    words = {}
    for word, positions in index.items():
        for position in positions:
            words[position] = word
    return " ".join(words[i] for i in sorted(words))[:2500]


class OpenAlex:
    def __init__(self, api_key="", mailto=""):
        self.api_key = api_key
        self.mailto = mailto

    def get(self, path, **params):
        if self.api_key:
            params["api_key"] = self.api_key
        if self.mailto:
            params["mailto"] = self.mailto
        url = f"{API}{path}?{urlencode(params)}" if params else f"{API}{path}"
        request = Request(url, headers={"Accept": "application/json", "User-Agent": "nature-browser-reader/1.0"})
        try:
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code == 404:
                return None
            if error.code == 429:
                raise SystemExit("OpenAlex rate limit reached. Try later or pass --api-key.") from error
            raise SystemExit(f"OpenAlex returned HTTP {error.code}.") from error
        except URLError as error:
            raise SystemExit(f"Could not reach OpenAlex: {error.reason}") from error


def normalize(work, kind):
    location = work.get("primary_location") or {}
    source = location.get("source") or {}
    doi = clean_doi(work.get("doi"))
    return {
        "openalex": short_id(work.get("id")),
        "title": (work.get("display_name") or "").strip(),
        "authors": [a["author"]["display_name"] for a in (work.get("authorships") or [])[:8] if a.get("author")],
        "year": work.get("publication_year"),
        "venue": source.get("display_name") or location.get("raw_source_name") or "",
        "doi": doi,
        "url": f"https://doi.org/{doi}" if doi else location.get("landing_page_url") or work.get("id") or "",
        "cited_by_count": work.get("cited_by_count") or 0,
        "found_by": [kind],
        "abstract": abstract(work.get("abstract_inverted_index")),
    }


def collect(client, paper, query, with_refs):
    found = {}

    def add(works, kind):
        for work in works or []:
            item = normalize(work, kind)
            if not item["title"] or not item["openalex"]:
                continue
            if item["openalex"] in found:
                if kind not in found[item["openalex"]]["found_by"]:
                    found[item["openalex"]]["found_by"].append(kind)
            else:
                found[item["openalex"]] = item

    seed_id = ""
    doi = clean_doi(paper.get("doi"))
    if doi:
        seed = client.get(f"/works/doi:{quote(doi, safe='/')}", select="id,related_works,referenced_works")
        if seed:
            seed_id = short_id(seed["id"])
            related = [short_id(i) for i in seed.get("related_works") or []]
            refs = [short_id(i) for i in seed.get("referenced_works") or []][:60] if with_refs else []
            ids = list(dict.fromkeys(related + refs))
            for start in range(0, len(ids), 50):
                batch = ids[start:start + 50]
                page = client.get("/works", filter="openalex:" + "|".join(batch), **{"per-page": 50, "select": FIELDS})
                for work in (page or {}).get("results", []):
                    add([work], "related" if short_id(work["id"]) in related else "refs")
            page = client.get("/works", filter=f"cites:{seed_id}", sort="cited_by_count:desc", **{"per-page": 25, "select": FIELDS})
            add((page or {}).get("results"), "cites")
        else:
            print(f"DOI {doi} is not in OpenAlex; using keywords only.", file=sys.stderr)
    if query:
        page = client.get("/works", search=query, **{"per-page": 30, "select": FIELDS})
        add((page or {}).get("results"), "search")
    found.pop(seed_id, None)
    return [item for item in found.values() if not doi or item["doi"].lower() != doi.lower()]


def score(items, seed_text):
    seed = Counter(tokens(seed_text))
    docs = [Counter(tokens(f'{i["title"]} {i["title"]} {i["abstract"]}')) for i in items]
    df = Counter(term for doc in [seed, *docs] for term in doc)
    n = len(docs) + 1

    def weigh(doc):
        return {t: (1 + math.log(tf)) * (math.log((n + 1) / (df[t] + 1)) + 1) * (1.4 if " " in t else 1) for t, tf in doc.items()}

    seed_vector = weigh(seed)
    seed_norm = math.sqrt(sum(v * v for v in seed_vector.values())) or 1
    for item, doc in zip(items, docs):
        vector = weigh(doc)
        norm = math.sqrt(sum(v * v for v in vector.values())) or 1
        shared = sorted(((w * seed_vector[t], t) for t, w in vector.items() if t in seed_vector), reverse=True)
        item["similarity"] = round(sum(w for w, _ in shared) / (seed_norm * norm), 4)
        terms = []
        for _, term in shared:
            if not any(term in prev or prev in term for prev in terms):
                terms.append(term)
            if len(terms) == 6:
                break
        item["shared_terms"] = terms
    items.sort(key=lambda i: i["similarity"], reverse=True)


def seed_text(source_map, query):
    paper = source_map.get("paper") or {}
    parts = [paper.get("title", "")] * 3 + [query] * 2
    parts += [g.get("term", "") for g in source_map.get("glossary") or [] if isinstance(g, dict)] * 2
    parts += [b.get("original_text", "") for b in source_map.get("blocks") or [] if isinstance(b, dict)]
    return "\n".join(p for p in parts if isinstance(p, str))[:60000]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source-map", type=Path, required=True)
    parser.add_argument("--query", default="", help="English keywords; defaults to the paper title")
    parser.add_argument("--output", type=Path, required=True, help="candidate JSON to read before writing guide.json")
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--no-references", action="store_true", help="skip the paper's own reference list")
    parser.add_argument("--api-key", default=os.environ.get("OPENALEX_API_KEY", ""))
    parser.add_argument("--mailto", default=os.environ.get("OPENALEX_MAILTO", ""))
    args = parser.parse_args()

    source_map = json.loads(args.source_map.read_text(encoding="utf-8-sig"))
    paper = source_map.get("paper") or {}
    query = args.query.strip() or paper.get("title", "")
    items = collect(OpenAlex(args.api_key, args.mailto), paper, query, not args.no_references)
    score(items, seed_text(source_map, query))
    result = {
        "source": "OpenAlex",
        "query": query,
        "doi": clean_doi(paper.get("doi")),
        "note": "Similarity is TF-IDF text overlap of title and abstract; use it for ranking only.",
        "candidates": items[: max(1, args.limit)],
    }
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{args.output} ({len(result['candidates'])} of {len(items)} candidates)")


if __name__ == "__main__":
    main()
