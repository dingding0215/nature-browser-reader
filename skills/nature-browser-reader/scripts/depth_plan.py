"""Decide how deeply to explain each part of a paper, so tokens go where the reader needs them.

Nothing here calls a model. It reads an imported source_map.json, groups passages by
section, recognises what each section is for (introduction, method, results ...), and
assigns every passage one of three depths for the chosen reading mode:

  full   explanation + everyday analogy, written in advance
  brief  one or two sentences, no analogy, written in advance
  ask    nothing written in advance; the reader selects text and asks while reading

The output is a plan file that render_reader.py --plan uses to check coverage, plus a
short report with a token estimate the agent shows the user before starting.

  python depth_plan.py --source-map work/source_map.json --mode skim
  python depth_plan.py --source-map work/source_map.json --mode deep --budget lean --guide work/guide.json
"""
import argparse
import json
from pathlib import Path
import re

MODES = {
    # label, translation default, writing analysis, related work, review points
    "skim": ("泛读：快速了解讲了什么", "none", False, False, False),
    "study": ("通读：理解主线和关键方法", "key", False, True, False),
    "deep": ("精读：逐段吃透", "full", True, True, True),
    "reproduce": ("复现：方法、参数和实验细节", "key", False, False, True),
    "review": ("审稿：设计、证据和结论边界", "key", False, True, True),
    "write": ("学写法：结构、引言和贡献怎么写", "none", True, True, False),
}
BUDGETS = {"lean": "省额度", "balanced": "均衡", "deep": "深入"}

ROLES = [
    ("back", r"reference|bibliograph|acknowledg|funding|author contribution|conflict|参考文献|致\s*谢|基金|作者贡献"),
    ("abstract", r"abstract|summary|摘\s*要|概\s*要"),
    ("intro", r"introduction|background|motivation|引\s*言|前\s*言|绪\s*论|研究背景"),
    ("related", r"related work|literature|prior work|state of the art|研究现状|相关工作|文献综述|国内外"),
    ("appendix", r"appendix|supplement|附\s*录|补充材料"),
    ("conclusion", r"conclusion|future work|outlook|结\s*论|总\s*结|结\s*语|展望"),
    ("discussion", r"discussion|limitation|讨论|局限|不足"),
    ("results", r"result|performance|comparison|ablation|结果|对比|比较|性能|精度"),
    ("experiment", r"experiment|simulation|setup|implementation|dataset|evaluation|validation|"
                   r"实验|仿真|试验|实测|数据|设置|测试|验证|评估"),
    ("method", r"method|approach|model|algorithm|theory|framework|formulation|design|principle|"
               r"方法|模型|算法|原理|理论|框架|设计|建模|推导|策略|机制|估计|描述"),
]

# depth by mode for each role, at the "balanced" budget
DEPTH = {
    "skim":      dict(abstract="brief", intro="brief", related="ask", method="brief", experiment="ask",
                      results="brief", discussion="ask", conclusion="brief", appendix="ask", other="ask"),
    "study":     dict(abstract="full", intro="full", related="brief", method="full", experiment="brief",
                      results="full", discussion="brief", conclusion="brief", appendix="ask", other="brief"),
    "deep":      dict(abstract="full", intro="full", related="full", method="full", experiment="full",
                      results="full", discussion="full", conclusion="full", appendix="brief", other="full"),
    "reproduce": dict(abstract="brief", intro="brief", related="ask", method="full", experiment="full",
                      results="full", discussion="brief", conclusion="ask", appendix="full", other="brief"),
    "review":    dict(abstract="full", intro="brief", related="brief", method="full", experiment="full",
                      results="full", discussion="full", conclusion="full", appendix="brief", other="brief"),
    "write":     dict(abstract="full", intro="full", related="brief", method="brief", experiment="ask",
                      results="brief", discussion="brief", conclusion="full", appendix="ask", other="ask"),
}
ORDER = ["ask", "brief", "full"]
# rough output tokens per passage for each depth, for one language; bilingual adds ~80 %
OUT = {"full": 260, "brief": 70, "ask": 0}
CJK = re.compile(r"[㐀-鿿豈-﫿]")
FORMULA = re.compile(r"⟦M[^⟧]*⟧|\$[^$\n]+\$|\\\(|\\\[")
NUMBER = re.compile(r"\d+(?:\.\d+)?\s*(?:%|dB|m|s|Hz|km|cm|mm|kg|ms)?")


def tokens(text):
    """Rough count: one token per CJK character, one per four other characters."""
    cjk = len(CJK.findall(text))
    return cjk + max(0, len(text) - cjk) // 4


def role_of(title):
    title = re.sub(r"^\s*(?:\d+(?:[.．]\d+)*|[IVX]+[.．]|[（(]?[一二三四五六七八九十]+[）)、.]|第[一二三四五六七八九十\d]+[章节部分])[\s.、．]*",
                   "", title or "").lower()
    for role, pattern in ROLES:
        if re.search(pattern, title, re.I):
            return role
    return "other"


def sections(source):
    blocks = sorted(source.get("blocks") or [], key=lambda b: b.get("order", 0)) if all(
        type(b.get("order")) is int for b in source.get("blocks") or []) else list(source.get("blocks") or [])
    current = {"id": None, "title": "（正文开头）", "role": "abstract", "blocks": []}
    out = [current]
    seen_body = False
    top = "other"
    for b in blocks:
        text = (b.get("original_text") or "").strip()
        kind = b.get("type") or "paragraph"
        if kind == "heading" and text:
            role = role_of(text)
            sub = re.match(r"^\s*\d+[.．]\d+", text)
            if not sub:
                top = role
            # A sub-section takes its chapter's role unless its own title is more specific:
            # "6.1.2 参数估计" under "6 实验" is experiment work, not method.
            elif top in ("experiment", "results") and role not in ("results", "experiment", "discussion"):
                role = top
            elif role == "other" and top not in ("back", "abstract", "other"):
                role = top
            current = {"id": b["id"], "title": text, "role": role, "blocks": []}
            out.append(current)
            seen_body = True
            continue
        if kind == "reference":
            continue
        # Before the first heading, skip title, author, affiliation and keyword lines.
        if not seen_body and kind in ("paragraph", "text") and len(text) < 80 and not re.match(r"(?i)\s*(abstract|摘\s*要)", text):
            continue
        current["blocks"].append(b)
    if out[0]["blocks"] and not seen_body:
        out[0]["role"] = "other"
    return [s for s in out if s["blocks"] or s["id"]]


def explainable(block):
    return (block.get("type") or "paragraph") in ("paragraph", "text") and (block.get("original_text") or "").strip()


def signals(block):
    text = block.get("original_text") or ""
    return {"formulas": len(FORMULA.findall(text)), "numbers": len(NUMBER.findall(text)), "tokens": tokens(text)}


def make_plan(source, mode, budget="balanced", languages=("zh",), guide=None, focus=()):
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    shift = {"lean": -1, "balanced": 0, "deep": 1}[budget]
    done = set()
    for key, record in ((guide or {}).get("close_read") or {}).items():
        if isinstance(record, dict) and record.get("body"):
            done.add(key)
    plan_sections, depth = [], {}
    focus = [f.lower() for f in focus]
    for sec in sections(source):
        if sec["role"] == "back":
            continue
        base = DEPTH[mode].get(sec["role"], DEPTH[mode]["other"])
        if focus and any(f in sec["title"].lower() for f in focus):
            base = "full"
        level = ORDER[max(0, min(2, ORDER.index(base) + shift))] if not (focus and base == "full") else "full"
        paragraphs = [b for b in sec["blocks"] if explainable(b)]
        picked = {}
        for i, b in enumerate(paragraphs):
            sig = signals(b)
            d = level
            # Inside a brief or ask section, still prepare the passages most readers stumble on:
            # the opening claim, formula-dense or number-dense paragraphs.
            if level == "ask" and (sig["formulas"] >= 3 or (i == 0 and sec["role"] in ("method", "results"))):
                d = "brief"
            elif level == "brief" and budget != "lean" and mode not in ("skim", "write") and sig["formulas"] >= 4:
                d = "full"
            elif level == "brief" and budget == "lean" and i not in (0, len(paragraphs) - 1) and sig["formulas"] < 2 and sig["numbers"] < 4:
                d = "ask"
            picked[b["id"]] = d
        depth.update(picked)
        counts = {k: sum(1 for v in picked.values() if v == k) for k in ORDER}
        plan_sections.append({"id": sec["id"], "title": sec["title"][:80], "role": sec["role"], "depth": level,
                              "paragraphs": len(paragraphs), "counts": counts,
                              "tokens": sum(signals(b)["tokens"] for b in sec["blocks"])})
    label, translation, writing, related, review = MODES[mode]
    lang_factor = 1.8 if len(languages) > 1 else 1.0
    todo = {k: v for k, v in depth.items() if v != "ask" and k not in done}
    read_tokens = sum(s["tokens"] for s in plan_sections if s["counts"]["full"] + s["counts"]["brief"])
    estimate = round(read_tokens * 1.15 + sum(OUT[v] for v in todo.values()) * lang_factor
                     + 900 * lang_factor + (2600 if writing else 0) * lang_factor
                     + (1600 if related else 0) * lang_factor + (700 if review else 0) * lang_factor)
    body = sum(s["tokens"] for s in plan_sections)
    paragraphs = sum(s["paragraphs"] for s in plan_sections)
    # What "explain every paragraph in two languages, with every extra" would cost on this paper.
    everything = round(body * 1.15 + paragraphs * OUT["full"] * 1.8 + (900 + 2600 + 1600 + 700) * 1.8)
    share = {"none": 0, "key": 0.35, "full": 1.0}[translation]
    return {
        "format": "nature-browser-reader-plan", "version": 1,
        "mode": mode, "mode_label": label, "budget": budget, "languages": list(languages),
        "translation": translation, "writing": writing, "related": related, "review": review,
        "depth": depth, "already_written": sorted(done & set(depth)),
        "sections": plan_sections,
        "estimate": {"tokens": estimate, "full_every_paragraph": everything, "translation_tokens": round(body * 1.1 * share),
                     "passages": {k: sum(1 for v in depth.values() if v == k) for k in ORDER}},
    }


def report(plan):
    p = plan["estimate"]["passages"]
    names = {"full": "讲解+比方", "brief": "一两句", "ask": "读时再问"}
    roles = {"abstract": "摘要/开头", "intro": "引言", "related": "相关工作", "method": "方法", "experiment": "实验/数据",
             "results": "结果", "discussion": "讨论", "conclusion": "结论", "appendix": "附录", "other": "其他"}
    lines = [f"阅读方式：{plan['mode_label']}（{BUDGETS[plan['budget']]}）。讲解语言：{'中英' if len(plan['languages']) > 1 else '只写' + ('中文' if plan['languages'][0] == 'zh' else '英文')}。", "",
             "| 部分 | 段数 | 怎么讲 |", "|---|---|---|"]
    for s in plan["sections"]:
        if not s["paragraphs"]:
            continue
        mix = "，".join(f"{names[k]} {v}" for k, v in s["counts"].items() if v)
        lines.append(f"| {s['title'][:28]}（{roles[s['role']]}） | {s['paragraphs']} | {mix} |")
    est, naive = plan["estimate"]["tokens"], plan["estimate"]["full_every_paragraph"]
    lines += ["", f"预先写好讲解的段落：{p['full'] + p['brief']} 段（其中详细 {p['full']} 段），{p['ask']} 段留到阅读时选中再问。",
              f"写讲解预计约 {est / 1000:.0f}k tokens，是「每段都详细讲、中英双语、附全部功能」（约 {naive / 1000:.0f}k）的 {est / max(naive, 1):.0%}。按字数粗算，实际以宿主计费为准。"]
    if plan["estimate"].get("translation_tokens"):
        lines.append(f"正文翻译另需约 {plan['estimate']['translation_tokens'] / 1000:.0f}k，可交给轻量模型。")
    if plan["already_written"]:
        lines.append(f"已有讲解 {len(plan['already_written'])} 段会直接沿用，不再重写。")
    extra = [n for n, on in (("写作拆解", plan["writing"]), ("同类论文对比", plan["related"]), ("审稿核对点和稿件质检", plan["review"])) if on]
    lines.append("会附带：" + ("、".join(extra) if extra else "只有导读和逐段讲解") + f"。正文翻译：{ {'none': '不预翻，读时划线翻译', 'key': '只译重点章节', 'full': '全文翻译'}[plan['translation']] }。")
    return "\n".join(lines)


def required(plan):
    """Fields render_reader must find for each passage."""
    need = {}
    for key, depth in plan.get("depth", {}).items():
        if depth == "full":
            need[key] = ("body", "analogy")
        elif depth == "brief":
            need[key] = ("body",)
    return need


def readable(text, math):
    """Formula markers become short readable stand-ins, so packs stay small (no SVG)."""
    def swap(m):
        entry = math.get(m[1]) or {}
        alt = re.sub(r"\s+", " ", entry.get("alt", "")).strip()
        return f"[公式 {m[1]}: {alt[:80]}]" if alt else f"[公式 {m[1]}]"
    return re.sub("⟦(M[^⟧]*)⟧", swap, text or "")


def write_packs(source, plan, folder):
    """One small Markdown file per section with only the passages that still need writing.

    Hand each file to whichever model writes that section. It answers with
    <same name>.json: {"S0012": {"body": {...}, "analogy": {...}}, ...}. Merge with --merge.
    """
    folder.mkdir(parents=True, exist_ok=True)
    math = source.get("math") or {}
    langs = plan["languages"]
    shape = ('{"zh": "…", "en": "…"}' if len(langs) > 1 else '{"zh": "…"}' if langs == ["zh"] else '{"en": "…"}')
    done = set(plan.get("already_written") or [])
    written = []
    by_id = {b["id"]: b for b in source.get("blocks") or []}
    for n, sec in enumerate(sections(source), start=1):
        todo = [b for b in sec["blocks"] if plan["depth"].get(b["id"]) in ("full", "brief") and b["id"] not in done]
        if not todo:
            continue
        name = f"{n:02d}-{re.sub(r'[^0-9A-Za-z一-鿿]+', '-', sec['title'])[:24].strip('-') or 'part'}"
        lines = [f"# {sec['title']}", "",
                 f"为下列段落写逐段讲解，按 references/plain-language.md 的口径。每个值写成 {shape}。",
                 "标 [full] 的段写 body（先说结论，再解释难点，3–5 句）和 analogy（一个生活场景）；"
                 "标 [brief] 的段只写 body，一两句。只依据原文，不要补原文没有的数字。",
                 f"把结果保存为 {name}.json，格式 {{\"S0001\": {{\"body\": {shape}, \"analogy\": {shape}}}}}。", ""]
        heading = by_id.get(sec["id"]) if sec["id"] else None
        if heading and heading.get("translation"):
            lines += [f"（本节中文标题：{heading['translation']}）", ""]
        for b in sec["blocks"]:
            depth = plan["depth"].get(b["id"])
            text = readable(b.get("original_text"), math)
            if depth in ("full", "brief") and b["id"] not in done:
                lines += [f"## {b['id']} [{depth}]", text, ""]
            elif b.get("type") in ("equation", "table", "caption"):
                lines += [f"<!-- 上下文 {b['id']} -->", text[:400], ""]
        (folder / f"{name}.md").write_text("\n".join(lines), encoding="utf-8")
        written.append((name, len(todo), sum(tokens(l) for l in lines)))
    return written


def merge(folder, guide_path, plan=None):
    guide = json.loads(guide_path.read_text(encoding="utf-8-sig")) if guide_path.exists() else {}
    close = guide.setdefault("close_read", {})
    added, problems = 0, []
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            problems.append(f"{path.name}: {exc}")
            continue
        for key, record in data.items():
            if not isinstance(record, dict) or not record.get("body"):
                problems.append(f"{path.name}: {key} 没有 body")
                continue
            if plan and key not in plan["depth"]:
                problems.append(f"{path.name}: {key} 不在计划里")
                continue
            close[key] = {**close.get(key, {}), **{k: v for k, v in record.items() if k in ("title", "body", "analogy")}}
            added += 1
    guide_path.write_text(json.dumps(guide, ensure_ascii=False, indent=2), encoding="utf-8")
    return added, problems


INTAKE = {
    "questions": [
        {"header": "阅读方式", "question": "这篇论文你打算怎么读？", "multiSelect": False, "options": [
            {"label": "通读理解（推荐）", "description": "导读 + 引言、方法、结果的段落讲解，其余读到再问。用量中等。", "value": "study"},
            {"label": "泛读筛选", "description": "只要四张导读卡和每节一两句话，判断值不值得细读。最省。", "value": "skim"},
            {"label": "精读", "description": "每一段都写讲解和生活比方，附写作拆解和审稿要点。最费。", "value": "deep"},
            {"label": "复现 / 审稿 / 学写法", "description": "方法和实验细讲（复现、审稿），或重点拆引言和贡献的写法（学写法）。在下一步说明是哪种。", "value": "reproduce|review|write"},
        ]},
        {"header": "用量", "question": "额度方面怎么取舍？", "multiSelect": False, "options": [
            {"label": "均衡（推荐）", "description": "按上面的方式安排，公式多的段落自动加细。", "value": "balanced"},
            {"label": "尽量省", "description": "再降一档：只讲每节首尾和难段，只写中文。", "value": "lean"},
            {"label": "不在乎，讲透", "description": "再升一档，中英都写。", "value": "deep"},
        ]},
        {"header": "翻译", "question": "正文要不要先翻好？", "multiSelect": False, "options": [
            {"label": "按阅读方式定（推荐）", "description": "泛读不预翻，通读只译重点，精读全文翻译。", "value": "auto"},
            {"label": "不预翻", "description": "读的时候选中句子点「翻译」。", "value": "none"},
            {"label": "全文翻译", "description": "所有正文段落都翻好，用量最大的一项。", "value": "full"},
        ]},
    ],
    "free_text": "也可以直接写需求，比如「只精读第 3 节方法，其他泛读」「不要写作拆解」「讲解只要中文」。",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--intake", action="store_true", help="print the questions to ask before starting, as JSON")
    parser.add_argument("--source-map", type=Path)
    parser.add_argument("--mode", choices=MODES, default="study")
    parser.add_argument("--budget", choices=BUDGETS, default="balanced")
    parser.add_argument("--languages", default="", help="zh, en or zh,en (default: zh for lean, zh,en otherwise)")
    parser.add_argument("--translation", choices=("auto", "none", "key", "full"), default="auto")
    parser.add_argument("--focus", action="append", default=[], help="heading text to explain in full, e.g. --focus 方法")
    parser.add_argument("--no-writing", action="store_true")
    parser.add_argument("--no-related", action="store_true")
    parser.add_argument("--guide", type=Path, help="existing guide.json; its passages are reused, not rewritten")
    parser.add_argument("--output", type=Path, help="plan file for render_reader.py --plan")
    parser.add_argument("--packs", type=Path, help="write one small Markdown per section with only the passages to explain")
    parser.add_argument("--merge", type=Path, help="merge the section answers (*.json) from this folder into --guide")
    args = parser.parse_args()
    if args.intake:
        print(json.dumps(INTAKE, ensure_ascii=False, indent=2))
        return
    if args.merge:
        if not args.guide:
            parser.error("--merge needs --guide")
        plan = json.loads(args.output.read_text(encoding="utf-8")) if args.output and args.output.exists() else None
        added, problems = merge(args.merge, args.guide, plan)
        print(f"合并了 {added} 段讲解到 {args.guide}")
        for line in problems:
            print("  需要检查：" + line)
        return
    if not args.source_map:
        parser.error("--source-map is required unless --intake or --merge is given")
    source = json.loads(args.source_map.read_text(encoding="utf-8-sig"))
    guide = json.loads(args.guide.read_text(encoding="utf-8-sig")) if args.guide and args.guide.exists() else None
    languages = tuple(x for x in (args.languages or ("zh" if args.budget == "lean" else "zh,en")).split(",") if x in ("zh", "en")) or ("zh",)
    plan = make_plan(source, args.mode, args.budget, languages, guide, args.focus)
    if args.translation != "auto":
        plan["translation"] = args.translation
    if args.no_writing:
        plan["writing"] = False
    if args.no_related:
        plan["related"] = False
    print(report(plan))
    if args.output:
        args.output.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n计划已保存：{args.output}。生成时加 --plan {args.output.name}，渲染器只检查计划里要写的段落。")
    if args.packs:
        packs = write_packs(source, plan, args.packs)
        total = sum(t for _n, _c, t in packs)
        print(f"\n分节材料 {len(packs)} 份，共约 {total / 1000:.0f}k tokens（公式只留文字说明，不含图形数据）：")
        for name, count, t in packs:
            print(f"  {name}.md  {count} 段，约 {t / 1000:.1f}k")


if __name__ == "__main__":
    main()
