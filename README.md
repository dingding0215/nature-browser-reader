# Nature Browser Reader

把论文做成可在浏览器里打开的双语阅读器。左侧是原文与译文，右侧的导览、精读、图表和审稿要点都能跳到对应的原文。

An interactive Chinese–English paper reader with a source-linked guide, close reading, charts, and browser-local notes.

## 试用

下载或克隆此仓库，用浏览器直接打开 `demo/index.html`。书架里有一篇虚构的水下机器人案例。示例包含双语导览、现实情境类比、图表、公式和审稿要点。

导览和逐段精读默认面向第一次接触这个领域的读者。先用常用词讲清动机和做法，再给专业词，并用一个能对回原文的生活场景解释机制。

顶部可切换双语、中文和英文，以及象牙、羊皮和暗夜主题。支持全文搜索、划线、按段落记笔记和记录审稿意见。阅读进度和笔记保存在当前浏览器，笔记可导出为 Markdown 或备份为 JSON。

## 写作拆解、收藏与相似工作

「写作拆解」面板把论文的写法拆成可以照着写的步骤：全文思路链、引言怎样从大背景收窄到问题（漏斗）、每条贡献对应哪个缺口和证据，以及每一节的写作动作和可套用句式。句式下可以直接写仿写草稿。

全文、整节、单段或划选的句子都能收藏，选“漏斗式引言”“问题引出”“贡献陈述”等标签并记下好在哪里。收藏跨论文保存在同一浏览器，书架页汇总，可导出成按标签分组的写作素材库 Markdown。

「相关文献」面板列出生成时核对过的类比表（相同点、不同点、可借鉴），也能联网到 OpenAlex 检索相似工作（DOI 关联、引用本文、本文参考文献和关键词），按与本文的文本相似度排序，加入自己的类比表后导出。生成时可用 `scripts/find_related.py` 取候选。写法见[写作拆解与相似工作](skills/nature-browser-reader/references/writing-analysis.md)。

## 用在自己的论文上

把 [`skills/nature-browser-reader/`](skills/nature-browser-reader/) 复制到 Codex 项目的 `.agents/skills/`。如果装有 `nature-reader`，可以附上论文并请 `$nature-browser-reader` 生成网页版阅读器。也可以直接用已有的 `source_map.json` 和按[数据格式](skills/nature-browser-reader/references/guide-format.md)写好的 `guide.json`。

示例和生成脚本只需 Python 标准库，已用 Python 3.12 验证。在仓库根目录运行下面两条命令即可重新生成示例和书架。

```sh
python skills/nature-browser-reader/scripts/render_reader.py --source-map demo/source_map.json --guide demo/guide.json --output demo/reader.html --shelf-url index.html
python skills/nature-browser-reader/scripts/render_shelf.py --folder demo
python -m unittest discover -s tests
```

网页可离线打开。含公式的页面联网时会从 cdnjs 加载 KaTeX，离线时显示 LaTeX 源码。

## 划线提问

登录 Codex CLI 后，从仓库根目录运行下面的命令，再打开终端显示的本地地址。

```sh
python skills/nature-browser-reader/scripts/serve_reader.py --reader demo/reader.html
```

选中正文中的文字并点「问 Agent」。右栏会带上引文和出处，回复边生成边显示。也可直接在「问 Agent」面板输入问题。更多用法见[启动 Agent 问答](skills/nature-browser-reader/references/agent-chat.md)。

## 许可证

[MIT](LICENSE)
