"""Preview a reading plan. This command never reads a paper or calls a model."""
import argparse
import json
import os
from pathlib import Path
import re

# Values express preferences, not provider entitlements. Use the host's actual list when known.
PURPOSES = {
    "scan": ("快速筛选", "none", "轻", "常", "常"),
    "study": ("理解论文", "key", "常", "常", "深"),
    "deep": ("逐段精读", "full", "常", "深", "深"),
    "reproduce": ("复现方法", "key", "常", "深", "难"),
    "review": ("审稿核查", "key", "常", "深", "难"),
}
SCOPES = {"none": "不预翻，阅读时可划线翻译", "key": "只译选定章节或段落", "full": "逐段翻译所选阅读范围内的全部正文"}
FAMILIES = {
    "codex": {"轻": "Luna", "常": "Sol", "图": "Terra", "深": "Astra", "难": "Astra"},
    "claude": {"轻": "Haiku", "常": "Sonnet", "图": "Sonnet", "深": "Opus", "难": "Fable"},
}
LEVELS = {"轻": "low", "常": "medium", "图": "medium", "深": "high", "难": "high"}
ORDER = ("low", "medium", "high", "xhigh", "max", "ultra")


def inventory(path):
    """Read only IDs and effort names. A cache is a hint, never proof of access."""
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    result = {}
    for m in raw["models"]:
        if m.get("visibility") in ("hide", "hidden") or m.get("available") is False:
            continue
        slug = m.get("slug") or m.get("id")
        if not slug or not re.fullmatch(r"[\w./:-]+", slug):
            continue
        levels = m.get("supported_reasoning_levels") or m.get("efforts") or []
        result[slug] = [v.get("effort") if isinstance(v, dict) else v for v in levels]
    return result


def choose(host, task, available, effort=None):
    family = FAMILIES[host][task]
    desired = effort or LEVELS[task]
    if available is None:
        return f"{family} · {desired}（待核对）"
    matches = [m for m in available if family.lower() in re.split(r"[-./:]", m.lower())]
    if not matches:
        return f"{family} 暂未列出，需另选"
    name = matches[0]  # keep host ordering, including custom version preferences
    allowed = [x for x in ORDER if x in available[name]]
    if not allowed:
        return name + " · 宿主默认（档位待核对）"
    level = min(allowed, key=lambda v: abs(ORDER.index(v) - ORDER.index(desired)))
    return f"{name} · {level}"


def plan(host, purpose, scope=None, available=None, figures=False, hard=False):
    title, usual, guide, analysis, audit = PURPOSES[purpose]
    scope = scope or usual
    def pick(role, effort=None):
        return choose(host, role, available, effort)
    rows = [("版面提取、生成网页", "本地 Python", "无需推理模型")]
    if scope != "none":
        rows.append(("正文翻译", pick("轻"), pick("常")))
    rows.append(("按需划线翻译", pick("轻"), pick("常", "low")))
    rows.append(("导读、类比和段落解释", pick(guide), pick("常" if guide == "轻" else "轻")))
    if figures:
        rows.append(("原图、扫描页与表格识读", pick("图"), pick("深")))
    rows.append(("方法、公式与结果核对", pick(analysis, "high" if hard else None), pick("常" if analysis == "深" else "深")))
    rows.append(("结论边界与复核", pick(audit, "xhigh" if hard and audit in ("深", "难") else None),
                 pick("深" if host == "claude" and audit == "难" else "常", "high")))
    lines = [f"用途为{title}。建议{SCOPES[scope]}。", "", "| 环节 | 推荐模型与强度 | 备选 |", "|---|---|---|"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    lines.extend(["", "可选模型与档位（以当前会话实际权限为准）"])
    if available is None:
        lines.append("尚未获得模型清单。表中是建议，请核对当前宿主能否分配这些模型和档位。")
    else:
        for name, levels in available.items():
            lines.append(f"- {name} · " + (" / ".join(x for x in ORDER if x in levels) or "宿主默认，档位待核对"))
        if not available:
            lines.append("未发现可确认的型号。可选择当前会话单模型。")
    lines.extend(["", "请选推荐分工、只用当前模型，或指定各环节的模型和强度。翻译可选不预翻、指定章节或全文。也可以修改阅读用途。此预览没有调用模型。"])
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", choices=FAMILIES, required=True)
    p.add_argument("--purpose", choices=PURPOSES, required=True)
    p.add_argument("--translation", choices=SCOPES)
    p.add_argument("--figures", action="store_true")
    p.add_argument("--hard", action="store_true", help="Difficult derivations or disputed conclusions")
    p.add_argument("--models", type=Path, help='Host list, e.g. {"models":[{"id":"sonnet","efforts":["low","medium"]}]}')
    args = p.parse_args()
    path = args.models
    if not path and args.host == "codex":
        cache = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "models_cache.json"
        if cache.is_file():
            path = cache
            print("候选来自本机 Codex 缓存，仍需与本次会话可分配清单核对。\n")
    try:
        print(plan(args.host, args.purpose, args.translation, inventory(path) if path else None,
                   args.figures, args.hard))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
