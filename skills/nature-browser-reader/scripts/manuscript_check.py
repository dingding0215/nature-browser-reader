"""Manuscript self-check: five reviewer rules, objective hints, and a compact reading pack.

The five rules (ids used in guide.json "quality"):

  story        Lead with why: the problem, why it matters, why the method fits, then how.
  thread       One storyline: each problem in the introduction has a method, evidence and a conclusion.
  simplicity   No complexity for its own sake: every module answers a stated problem.
  evidence     Experiments are evidence: each figure or table answers a question and backs a claim.
  readability  Lower the reader's cost: an outsider can tell what is studied and why it is worth it.

This script never calls a model. It counts things that can be counted (sentence length,
undefined abbreviations, formulas per section, figures the text never mentions, where the
introduction first states a problem and first states the method) and writes a small pack
with only the parts a reviewer reads first, so the agent can judge the five rules without
loading the whole source map. The judgement itself goes into guide.json "quality".

  python manuscript_check.py --source-map work/source_map.json
  python manuscript_check.py --source-map work/source_map.json --pack work/quality_pack.md
"""
import argparse
import json
from pathlib import Path
import re

from depth_plan import readable, role_of, sections, tokens

RULES = {
    "story": ("先讲为什么，再讲怎么做", "Why before how"),
    "thread": ("一条主线贯穿全文", "One storyline throughout"),
    "simplicity": ("不为显得创新而堆复杂度", "No complexity for show"),
    "evidence": ("实验是证据，不是堆结果", "Experiments as evidence"),
    "readability": ("降低读者理解成本", "Easy to follow"),
}
STATUSES = ("pass", "partial", "fail", "na")

CJK = re.compile(r"[㐀-鿿]")
FORMULA = re.compile(r"⟦M[^⟧]*⟧|\$\$.+?\$\$|\$[^$\n]+\$|\\\(.+?\\\)|\\\[.+?\\\]", re.S)
SENTENCE = re.compile(r"(?<=[。！？；!?;])|(?<=[.](?=\s+[A-Z(\[]))")
ACRONYM = re.compile(r"(?<![A-Za-z0-9-])([A-Z][A-Z0-9]{1,6}s?)(?![A-Za-z0-9-])")
COMMON = {"I", "II", "III", "IV", "V", "VI", "OK", "US", "UK", "EU", "PDF", "PNG", "JPG", "URL", "DOI", "ID",
          "IEEE", "ISBN", "ISSN", "HTML", "XML", "JSON", "CPU", "GPU", "RAM", "USB", "GB", "MB", "KB", "TB",
          "CI", "SD", "SE", "RMS", "RMSE", "MAE", "MSE", "Fig", "Eq", "Tab", "AND", "OR", "NOT"}
FIGURE_NAME = re.compile(r"(?i)\b(fig(?:ure)?s?\.?|table|tab\.)\s*(\d+)|([图表])\s*(\d+)")
PROBLEM_CUE = re.compile(r"(?i)\b(however|but|yet|remain|challenge|limitation|lack|fail|cannot|unable|hide|problem|issue|"
                         r"difficult|error|unreliable|drift)\b|然而|但是|但|仍|难以|不足|缺乏|无法|问题|挑战|局限|误差|失效|掩盖")
METHOD_CUE = re.compile(r"(?i)\b(we propose|we present|we introduce|we develop|this (?:paper|work|study|article) (?:proposes|presents|introduces|develops)|"
                        r"our (?:method|approach|framework)|is proposed)\b|本文提出|本文构建|本文设计|我们提出|提出了一种|提出一种")


def sentences(text):
    text = FORMULA.sub("X", text or "")
    return [s.strip() for s in SENTENCE.split(text) if s and s.strip()]


def length(sentence):
    """Characters for Chinese text, words for English."""
    cjk = len(CJK.findall(sentence))
    return cjk if cjk > len(sentence) * 0.3 else len(re.findall(r"[A-Za-z0-9]+", sentence))


def is_long(sentence):
    cjk = len(CJK.findall(sentence)) > len(sentence) * 0.3
    return length(sentence) > (80 if cjk else 35)


def abbreviations(blocks, glossary):
    """Abbreviations used before they are spelled out, with the passage where they first appear."""
    known = set()
    for entry in glossary or []:
        for field in ("term", "translation"):
            for match in ACRONYM.finditer(entry.get(field) or ""):
                known.add(match[1].rstrip("s"))
        term = entry.get("term") or ""
        initials = "".join(w[0] for w in re.findall(r"[A-Za-z]+", term)).upper()
        if len(initials) >= 2:
            known.add(initials)
    first, defined = {}, set(known)
    for block in blocks:
        if (block.get("type") or "paragraph") in ("reference", "heading", "equation"):
            continue
        for part in (block.get("original_text") or "", block.get("translation") or ""):
            text = FORMULA.sub(" ", part)
            # Chinese manuscripts often put the expansion and acronym in one pair of parentheses.
            for match in re.finditer(r"[(（]\s*[A-Za-z][A-Za-z ,&/-]{3,}[,，]\s*([A-Z][A-Z0-9]{1,6})s?\s*[)）]", text):
                defined.add(match[1])
            for match in re.finditer(r"[(（]\s*([A-Z][A-Z0-9]{1,6})s?\s*[)）]", text):
                defined.add(match[1])
            for match in re.finditer(r"([A-Z][A-Z0-9]{1,6})s?\s*[(（]\s*[A-Za-z一-鿿][^)）]{3,}[)）]", text):
                defined.add(match[1])
            for match in ACRONYM.finditer(text):
                key = match[1].rstrip("s") if len(match[1]) > 2 else match[1]
                if key in COMMON or key.isdigit() or len(key) < 2:
                    continue
                if key not in defined and key not in first:
                    first[key] = block["id"]
    # Reported even when spelled out later: the reader meets it undefined first.
    return [{"term": k, "first": v, "later": k in defined} for k, v in first.items()]


def metrics(source):
    """Countable hints for the five rules. Every item names the passages it comes from."""
    blocks = source.get("blocks") or []
    ordered = sorted(blocks, key=lambda b: b.get("order", 0)) if all(type(b.get("order")) is int for b in blocks) else list(blocks)
    secs = [s for s in sections(source) if s["role"] != "back"]
    rows, long_sentences = [], []
    extra_equations = {e.get("placed_after"): 1 for e in source.get("equations") or [] if isinstance(e, dict)}
    for sec in secs:
        paragraphs = [b for b in sec["blocks"] if (b.get("type") or "paragraph") in ("paragraph", "text")]
        lengths, formulas = [], 0
        for b in sec["blocks"]:
            text = b.get("original_text") or ""
            formulas += len(FORMULA.findall(text)) + (1 if b.get("type") == "equation" else 0) + extra_equations.get(b["id"], 0)
            if b in paragraphs:
                for s in sentences(text):
                    lengths.append(length(s))
                    if is_long(s):
                        long_sentences.append({"id": b["id"], "length": length(s), "text": s[:120]})
        rows.append({"id": sec["id"], "title": sec["title"][:80], "role": sec["role"], "paragraphs": len(paragraphs),
                     "formulas": formulas, "mean_sentence": round(sum(lengths) / len(lengths), 1) if lengths else 0,
                     "tokens": sum(tokens(b.get("original_text") or "") for b in sec["blocks"])})
    # Figures and tables, and whether any body paragraph points to them.
    named = {}
    for b in ordered:
        if (b.get("type") or "") in ("caption", "table"):
            match = FIGURE_NAME.match((b.get("original_text") or "").strip())
            if match:
                kind = "table" if (match[1] or match[3] or "").lower().startswith(("tab", "表")) else "figure"
                named[(kind, match[2] or match[4])] = b["id"]
    cited = set()
    for b in ordered:
        if (b.get("type") or "paragraph") not in ("paragraph", "text"):
            continue
        for match in FIGURE_NAME.finditer((b.get("original_text") or "") + " " + (b.get("translation") or "")):
            kind = "table" if (match[1] or match[3] or "").lower().startswith(("tab", "表")) else "figure"
            cited.add((kind, match[2] or match[4]))
    unmentioned = [{"kind": k, "number": n, "id": i} for (k, n), i in named.items() if (k, n) not in cited]
    # Where the introduction first names a problem and first names the method.
    order_hint = None
    intro = next((s for s in secs if s["role"] == "intro"), None) or next((s for s in secs if s["blocks"]), None)
    if intro:
        paras = [b for b in intro["blocks"] if (b.get("type") or "paragraph") in ("paragraph", "text")]
        problem = next((i for i, b in enumerate(paras) if PROBLEM_CUE.search(b.get("original_text") or "")), None)
        method = next((i for i, b in enumerate(paras) if METHOD_CUE.search(b.get("original_text") or "")), None)
        order_hint = {"section": intro["id"], "paragraphs": len(paras),
                      "problem": paras[problem]["id"] if problem is not None else None,
                      "method": paras[method]["id"] if method is not None else None,
                      "problem_first": problem is not None and (method is None or problem <= method)}
    roles = {r["role"] for r in rows}
    return {
        "sections": rows,
        "long_sentences": sorted(long_sentences, key=lambda x: -x["length"])[:8],
        "long_count": len(long_sentences),
        "abbreviations": abbreviations(ordered, source.get("glossary")),
        "unmentioned_figures": unmentioned,
        "intro_order": order_hint,
        "missing_roles": [r for r in ("intro", "method", "experiment", "results", "conclusion") if r not in roles
                          and not (r == "results" and "experiment" in roles) and not (r == "experiment" and "results" in roles)],
    }


def validate(raw, blocks, evidence, localized, objects):
    """Check guide.quality and return a JSON-ready copy. Helpers come from render_reader."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("quality must be an object")

    def text(value, ctx, optional=False):
        return localized(value, ctx, optional=optional)

    def items(value, ctx, need_fix=False):
        out = []
        for n, entry in enumerate(objects(value, ctx), 1):
            c = f"{ctx}[{n}]"
            row = {"text": text(entry.get("text"), c + ".text"),
                   "sources": [b["id"] for b in evidence(entry.get("sources"), blocks, c)]}
            if need_fix:
                row["fix"] = text(entry.get("fix"), c + ".fix")
                severity = entry.get("severity") or "major"
                if severity not in ("major", "minor"):
                    raise ValueError(f"{c}.severity must be major or minor")
                row["severity"] = severity
            out.append(row)
        return out

    rules, seen = [], set()
    for n, entry in enumerate(objects(raw.get("rules"), "quality.rules", required=True), 1):
        ctx = f"quality.rules[{n}]"
        rule = entry.get("rule")
        if rule not in RULES:
            raise ValueError(f"{ctx}.rule must be one of {', '.join(RULES)}")
        if rule in seen:
            raise ValueError(f"{ctx} repeats {rule}")
        seen.add(rule)
        status = entry.get("status")
        if status not in STATUSES:
            raise ValueError(f"{ctx}.status must be one of {', '.join(STATUSES)}")
        row = {"rule": rule, "status": status, "finding": text(entry.get("finding"), ctx + ".finding"),
               "strengths": items(entry.get("strengths"), ctx + ".strengths"),
               "issues": items(entry.get("issues"), ctx + ".issues", need_fix=True)}
        if status in ("partial", "fail") and not row["issues"]:
            raise ValueError(f"{ctx} is {status} but lists no issue to fix")
        if status == "pass" and any(i["severity"] == "major" for i in row["issues"]):
            raise ValueError(f"{ctx} is pass but has a major issue")
        rules.append(row)
    missing = [r for r in RULES if r not in seen]
    if missing:
        raise ValueError("quality.rules needs all five rules; missing " + ", ".join(missing))

    chain = []
    for n, entry in enumerate(objects(raw.get("chain"), "quality.chain"), 1):
        ctx = f"quality.chain[{n}]"
        row = {"question": text(entry.get("question"), ctx + ".question"), "note": text(entry.get("note"), ctx + ".note", True)}
        for part in ("intro", "method", "evidence", "conclusion"):
            ids = entry.get(part) or []
            row[part] = [b["id"] for b in evidence(ids, blocks, f"{ctx}.{part}")] if ids else []
        if not row["intro"]:
            raise ValueError(f"{ctx}.intro must point to where the problem is raised")
        chain.append(row)

    experiments = []
    for n, entry in enumerate(objects(raw.get("experiments"), "quality.experiments"), 1):
        ctx = f"quality.experiments[{n}]"
        status = entry.get("status")
        if status not in ("serves", "weak", "orphan"):
            raise ValueError(f"{ctx}.status must be serves, weak or orphan")
        experiments.append({"item": text(entry.get("item"), ctx + ".item"), "asks": text(entry.get("asks"), ctx + ".asks"),
                            "supports": text(entry.get("supports"), ctx + ".supports", status == "orphan"),
                            "status": status, "sources": [b["id"] for b in evidence(entry.get("sources"), blocks, ctx)]})

    by_rule = {r["rule"]: r for r in rules}
    gaps = [r for r in chain if not (r["method"] and r["evidence"] and r["conclusion"])]
    if gaps and by_rule["thread"]["status"] == "pass":
        raise ValueError("quality.rules thread is pass, but quality.chain has a problem without method, evidence or conclusion")
    if any(e["status"] == "orphan" for e in experiments) and by_rule["evidence"]["status"] == "pass":
        raise ValueError("quality.rules evidence is pass, but an experiment supports no claim")
    return {"scope": text(raw.get("scope"), "quality.scope", True), "verdict": text(raw.get("verdict"), "quality.verdict"),
            "rules": [by_rule[r] for r in RULES], "chain": chain, "experiments": experiments}


def pack(source, data):
    """The parts a reviewer reads first, with formulas as one-line text. Usually a few thousand tokens."""
    math = source.get("math") or {}
    secs = [s for s in sections(source) if s["role"] != "back"]
    lines = ["# 稿件质检材料", "",
             "按 references/manuscript-check.md 的五条规则审阅，结果写进 guide.json 的 quality。下列为提纲、引言、各节首尾段、全部图表说明和结论；需要细看时按段落编号回原文。", "",
             "## 提纲", ""]
    for row in data["sections"]:
        lines.append(f"- {row['title']}（{row['role']}，{row['paragraphs']} 段，公式 {row['formulas']}）")
    lines += ["", "## 自动统计", "", json.dumps({k: v for k, v in data.items() if k != "sections"}, ensure_ascii=False, indent=1), ""]
    intro_id = (data.get("intro_order") or {}).get("section")
    body = [s for s in secs if any((b.get("type") or "paragraph") in ("paragraph", "text") for b in s["blocks"])]
    last_id = body[-1]["id"] if body and not any(s["role"] == "conclusion" for s in secs) else None
    for sec in secs:
        paragraphs = [b for b in sec["blocks"] if (b.get("type") or "paragraph") in ("paragraph", "text")]
        if not paragraphs and not any(b.get("type") in ("caption", "table") for b in sec["blocks"]):
            continue
        # The introduction and the ending carry the storyline, so they go in whole even when untitled.
        whole = sec["role"] in ("abstract", "intro", "conclusion", "discussion") or sec["id"] in (intro_id, last_id)
        lines += [f"## {sec['title']}（{sec['role']}）", ""]
        for i, b in enumerate(sec["blocks"]):
            kind = b.get("type") or "paragraph"
            keep = whole or kind in ("caption", "table") or (kind in ("paragraph", "text") and b in (paragraphs[:1] + paragraphs[-1:]))
            if keep:
                body = readable(b.get("original_text") or "", math)
                lines += [f"[{b['id']}] {body[:1200] if kind != 'table' else body[:600]}", ""]
        skipped = len(paragraphs) - (len(paragraphs) if whole else min(2, len(paragraphs)))
        if skipped > 0:
            lines += [f"（本节另有 {skipped} 段中间段落未列出）", ""]
    return "\n".join(lines)


def report(data):
    names = {"abstract": "开头", "intro": "引言", "related": "相关工作", "method": "方法", "experiment": "实验", "results": "结果",
             "discussion": "讨论", "conclusion": "结论", "appendix": "附录", "other": "其他"}
    out = ["| 章节 | 作用 | 段数 | 公式 | 平均句长 |", "|---|---|---|---|---|"]
    for r in data["sections"]:
        out.append(f"| {r['title'][:30]} | {names.get(r['role'], r['role'])} | {r['paragraphs']} | {r['formulas']} | {r['mean_sentence']} |")
    hint = data["intro_order"]
    if hint:
        out.append("")
        out.append(f"引言（{hint['section']}）：首次提问题在 {hint['problem'] or '未找到'}，首次说方法在 {hint['method'] or '未找到'}。"
                   + ("先讲问题再讲方法。" if hint["problem_first"] else "方法先于问题出现，需要人工核对。"))
    if data["missing_roles"]:
        out.append("按标题没找到这些部分：" + "、".join(names[r] for r in data["missing_roles"]) + "。")
    if data["unmentioned_figures"]:
        out.append("正文没有提到的图表：" + "、".join(f"{'表' if f['kind'] == 'table' else '图'} {f['number']}（{f['id']}）" for f in data["unmentioned_figures"]))
    if data["abbreviations"]:
        out.append("首次出现时没有展开的缩写：" + "、".join(f"{a['term']}（{a['first']}）" for a in data["abbreviations"]))
    out.append(f"过长句子（中文超过 80 字或英文超过 35 词）：{data['long_count']} 句。")
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source-map", type=Path, required=True)
    parser.add_argument("--pack", type=Path, help="write the reviewer's reading pack here")
    args = parser.parse_args()
    source = json.loads(args.source_map.read_text(encoding="utf-8-sig"))
    data = metrics(source)
    print(report(data))
    if args.pack:
        text = pack(source, data)
        args.pack.write_text(text, encoding="utf-8")
        print(f"\n审阅材料：{args.pack}，约 {tokens(text) / 1000:.1f}k tokens。")


if __name__ == "__main__":
    main()
