"""Translate only missing passages using an explicitly chosen reader provider."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil

from reader_models import AgentError
from render_reader import read_object, source_blocks
from serve_reader import translation_models


def batches(source, ids=None, limit=4200):
    blocks = source_blocks(source)
    if ids is not None:
        unknown = set(ids) - blocks.keys()
        if unknown:
            raise ValueError("Unknown passage IDs: " + ", ".join(sorted(unknown)))
    group, size = {}, 0
    for key, block in blocks.items():
        if ids is not None and key not in ids:
            continue
        if block.get("type") in ("reference", "equation") or block["translation"]:
            continue
        text = block["original_text"]
        if not text:
            continue
        if len(text) > limit:
            raise ValueError(f"Split long block {key} before translating, or translate it separately.")
        if group and (len(group) >= 12 or size + len(text) > limit):
            yield group
            group, size = {}, 0
        group[key] = text
        size += len(text)
    if group:
        yield group


def unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"Repeated translation ID: {key}")
        out[key] = value
    return out


def decode(text, passages):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    result = json.loads(text, object_pairs_hook=unique)
    if not isinstance(result, dict) or result.keys() != passages.keys():
        raise ValueError("Returned IDs differ from requested IDs. Check " + ", ".join(passages))
    if not all(isinstance(v, str) and v.strip() for v in result.values()):
        raise ValueError("Empty or non-text translation. Check " + ", ".join(passages))
    return {key: val.strip() for key, val in result.items()}


def translate(source, groups, model, save):
    records = {b["id"]: b for b in source["blocks"]}
    target = "en" if source.get("source_language") == "zh" else "zh"
    for passages in groups:
        text = "\n".join(passages.values()).casefold()
        glossary = {x["term"]: x["translation"] for x in source.get("glossary", [])
                    if x.get("term") and x.get("translation") and
                    (x["term"].casefold() in text or x["translation"].casefold() in text)}
        request = dict(target=target, passages=passages)
        if glossary:
            request["glossary"] = glossary
        response = "".join(e["text"] for e in model.answer(request) if e["type"] == "delta")
        result = decode(response, passages)
        for key, value in result.items():
            records[key]["translation"] = value
            # Differences can be legitimate (e.g. a localized decimal separator). Flag for review.
            tokens = r"\d+(?:\.\d+)?|\\[A-Za-z]+|[%±≤≥]|(?:\[[0-9, –-]+\])|\u27e6[^\u27e7]+\u27e7"
            if Counter(re.findall(tokens, passages[key])) != Counter(re.findall(tokens, value)):
                print(f"Review numbers, citations or notation: {key}")
        save(source)
        print("Translated " + ", ".join(result))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-map", type=Path, required=True)
    scope = p.add_mutually_exclusive_group(required=True)
    scope.add_argument("--all", action="store_true")
    scope.add_argument("--ids", nargs="+", help="Exact passage IDs separated by spaces")
    p.add_argument("--provider", help="Explicit provider ID, e.g. codex, claude-code or local")
    p.add_argument("--model", help="Exact CLI model ID, otherwise provider default")
    p.add_argument("--effort", help="CLI reasoning effort, otherwise provider default")
    p.add_argument("--output", type=Path, help="New JSON beside source map. Omit to preview without calling any model.")
    args = p.parse_args()
    try:
        source = read_object(args.source_map)
        if source.get("source_language", "en") not in ("en", "zh"):
            p.error("source_language must be en or zh")
        groups = list(batches(source, set(args.ids) if args.ids else None))
        count = sum(map(len, groups))
        print(f"{count} missing passages, {len(groups)} batches. Existing translations, equations and references are kept.")
        if not args.output:
            print("Preview only. No model was called.")
            return
        if not args.provider:
            p.error("Choose --provider before translating")
        path = args.output.resolve()
        if path.parent != args.source_map.resolve().parent or path.suffix.lower() != ".json" or path.exists():
            p.error("Use a new .json file beside the source map. Resume from the last saved map to another new file.")
        if not groups:
            p.error("Nothing to translate. Keep the existing map.")
        exe = shutil.which("codex.exe") or shutil.which("codex")
        model = translation_models(exe, None, args.provider, args.model, args.effort)[args.provider]
        print("Requested translator: " + model.label)
        def save(data):
            temp = path.with_name(path.name + ".tmp")
            with temp.open("x", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
            temp.replace(path)
        translate(source, groups, model, save)
    except (AgentError, OSError, ValueError) as exc:
        p.exit(1, f"Translation stopped: {exc}. Completed batches, if any, remain in the output map.\n")


if __name__ == "__main__":
    main()
