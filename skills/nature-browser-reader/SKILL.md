---
name: nature-browser-reader
description: Build an offline browser reader from nature-reader output with Chinese and English text, source-linked full-paper overview, paragraph-by-paragraph explanations and everyday analogies, figures and visualizations, and notes and review. Use for a 网页论文阅读器, 浏览器版中英对照, or an interactive guide that jumps to the original passage.
---

# 双语论文浏览器阅读器

1. 已有 `nature-reader` 的 `source_map.json` 时直接复用。如果用户提供论文文件、链接或粘贴的节选，先按 `$nature-reader` 对应的来源流程准备双语正文、稳定段落 ID 和图表资产。处理用户指定的篇幅；若已有映射漏了文字，可用 `paper.md` 中同一 ID 的内容补到工作副本。
2. 读完材料后，按 [导览和审稿的数据格式](references/guide-format.md) 写 UTF-8 `guide.json`。全篇导览依次回答核心故事、研究问题、解决方法和结果；有适用范围或明显不确定性时一并说明。为每张导览卡及每个有原文的精读块写双语解释和单独的现实类比。每项应回链到对应的来源块。核对论文信息、图表数值和审稿意见所引用的证据。
3. 运行 `python scripts/render_reader.py --source-map "<source_map.json>" --guide "<guide.json>" --output "<browser-reader.html>"`，脚本路径相对本 Skill。原图从来源映射的本地图片路径嵌入网页，并插在图注所在位置的正文里。多篇论文放在同一文件夹时，加 `--shelf-url index.html`，再运行 `python scripts/render_shelf.py --folder "<文件夹>"` 生成书架页。保留 `source_map.json` 和 `guide.json` 可重生成同一份阅读器。
4. 检查三种语言视图、三种主题（象牙/羊皮/暗夜），以及导览、精读、图表、审稿的出处跳转。交付可点击的本地 HTML。用户的笔记、划线、审稿勾选写在浏览器中，可导出 Markdown 或备份/导回 JSON；提取缺页、缺失图表或需要核对的数据，交付时点明范围。
