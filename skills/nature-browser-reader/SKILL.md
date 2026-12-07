---
name: nature-browser-reader
description: Build a bilingual browser reader from nature-reader output with source-linked explanations, everyday analogies, figures, notes and review, plus writing analysis (storyline, introduction funnel, gap-to-contribution map, section moves with reusable templates), saved writing examples and a related-work comparison list from OpenAlex. Use for a 网页论文阅读器, 浏览器版中英对照, 写作思路拆解/仿写, 相似文献类比, or 划线提问 with optional local Codex Agent chat.
---

# 双语论文浏览器阅读器

1. 已有 `nature-reader` 的 `source_map.json` 时直接复用。如果用户提供论文文件、链接或粘贴的节选，先按 `$nature-reader` 对应的来源流程准备双语正文、稳定段落 ID 和图表资产。处理用户指定的篇幅；若已有映射漏了文字，可用 `paper.md` 中同一 ID 的内容补到工作副本。
2. 读完材料后，按[通俗讲解写法](references/plain-language.md)和[导览数据格式](references/guide-format.md)写 UTF-8 `guide.json`。全篇导览依次讲清核心故事、研究问题、解决方法和结果。每张导览卡及每个有原文的精读块先用读者熟悉的话给出答案，再解释需要的术语或数字，并单独写一个与原文机制对应的现实类比。中英两版都要能独立读懂。每项回链到对应的来源块，并核对原文的条件、数据口径和结论强度。
3. 用户要借鉴写法或找相似工作时（默认也做），按[写作拆解与相似工作](references/writing-analysis.md)写 `guide.json` 的 `writing` 和 `related`：思路链、引言漏斗、问题—贡献对应、逐节写作动作和可套用句式；先运行 `python scripts/find_related.py --source-map "<source_map.json>" --output "<related_candidates.json>"` 取候选，再按摘要挑选并写相同点、不同点、可借鉴。类比只依据摘要和原文。
4. 运行 `python scripts/render_reader.py --source-map "<source_map.json>" --guide "<guide.json>" --output "<browser-reader.html>"`，脚本路径相对本 Skill。原图从来源映射的本地图片路径嵌入网页，并插在图注所在位置的正文里。多篇论文放在同一文件夹时，加 `--shelf-url index.html`，再运行 `python scripts/render_shelf.py --folder "<文件夹>"` 生成书架页。保留 `source_map.json` 和 `guide.json` 可重生成同一份阅读器。
5. 试读一张方法卡、一段带术语的精读，以及一个带数字或公式的例子。检查它们是否能独立读懂，是否能在原文中找到依据。再检查语言和主题切换、导览、写作拆解、相关文献及其他面板的出处跳转。交付可点击的本地 HTML。用户的笔记、划线、审稿勾选、写法收藏、仿写草稿和类比表写在浏览器中，可导出 Markdown 或备份/导回 JSON。材料有缺页、缺图或待核对的数据时，交付时点明范围。

用户想划线提问或在阅读器里和 Agent 聊天时，按[启动 Agent 问答](references/agent-chat.md)用已登录的 Codex CLI 启动本地页面。已有旧版 HTML 时，从同一份输入重新生成，以便页面加载聊天功能。
