# Nature Browser Reader

把论文做成可在浏览器里打开的阅读器。左侧保留原文，可选全文翻译、指定章节翻译或随读随译。右侧导览、精读、图表和审稿要点都能跳回原文。顶部文献库可以跨论文查找收藏和笔记。

A browser-based paper reader with optional Chinese–English translation, source-linked explanations, and a shared local library for papers, figures, and notes.

## 下载与安装

**v5.3.0 新增稿件质检。** 在侧栏选择「质检」，或在阅读页地址末尾加上 `#quality`。可以逐项查看原文依据、证据链、图表对应的论点和修改建议，勾选进度并导出 Markdown 报告。新版也能识别括号内用逗号分隔的英文全称和缩写。

升级旧论文时，请让 Agent 按[质检指南](skills/nature-browser-reader/references/manuscript-check.md)补写导读中的 `quality`，再重新生成阅读页。缺少这部分数据时，页面只展示检查标准和自动统计。在线提问需要已配置的本机模型服务。

v5.2.1 在「同类」中新增「创新点凝练」。从本文贡献出发，对照相关研究，逐项查看研究缺口、可迁移的方法、所需数据、验证实验和可能失败的条件。点击讨论按钮可将材料带入提问框，编辑后自行发送。离线可复制讨论材料。候选方向仍需查新和验证。

写法分析默认检查各正文章节的覆盖情况。本机翻译和问答支持断线重连，Windows 可按[服务配置](skills/nature-browser-reader/references/agent-chat.md)设置登录自启动。更新旧阅读器时，请让 Agent 补齐逐节写法与创新分析，重新生成页面并重启服务。

| 想做什么 | 下载已发布版本 | 打开方式 |
| --- | --- | --- |
| 直接安装 Skill | [安装包 · Skill ZIP](https://github.com/dingding0215/nature-browser-reader/releases/latest/download/nature-browser-reader.zip) | Claude / Cowork 可直接上传 ZIP。Codex 等本地 Agent 解压后，将整个 `nature-browser-reader` 文件夹放入对应的技能目录。 |
| 先看示例，或一次下载全部文件 | [完整版 · Skill + Demo](https://github.com/dingding0215/nature-browser-reader/releases/latest/download/nature-browser-reader-with-demo.zip) | 解压后双击 `demo/index.html`。完整版也包含可单独上传的 Skill ZIP。 |

[查看版本说明和文件校验值](https://github.com/dingding0215/nature-browser-reader/releases/latest) · [各 Agent 安装位置](#用在自己的论文上)

离线试读只需要浏览器。生成新论文阅读器需要能读写文件、运行 Python 的 Agent。边读边问需要已配置模型的本机服务。

## 试用

用浏览器打开完整版或仓库中的 `demo/index.html`。书架里有一篇虚构的水下机器人案例。示例包含双语导览、现实情境类比、图表、公式和审稿要点。

导览和逐段精读默认面向第一次接触这个领域的读者。先用常用词讲清动机和做法，再给专业词，并用一个能对回原文的生活场景解释机制。

## 开始前先选怎么读

生成前可选泛读、通读、精读、复现、审稿或学习写法，也可以指定章节。想让每个正文段落都有解释和类比，请选逐段精读。详见[按需讲解](skills/nature-browser-reader/references/depth-plan.md)。

## 稿件质检

侧栏「质检」按审稿人最在意的五条标准逐条查稿子：先讲为什么再讲怎么做，一条主线贯穿全文，不为显得创新而堆复杂度，实验是证据而不是堆结果，降低读者理解成本。每条给出达到、部分达到或未达到，列出做得好的和要改的地方、照着就能改的做法和段落出处。证据链表把引言提出的每个问题和方法、实验、结论里的回应对齐，断了的地方标红；图表表说明每张图在回答什么、支撑哪个论点。改完可以逐项勾掉，也能导出 Markdown 报告。生成时用 `scripts/manuscript_check.py` 数出未引用的图表、未展开的缩写和过长的句子。示例里的虚构稿件按投稿标准审过一遍。见[稿件质检](skills/nature-browser-reader/references/manuscript-check.md)。

## Word 公式与表格

新版从受支持的 MathType 矢量预览中恢复字形位置，将 Word 原生公式转为 LaTeX，并保留表格的合并单元格。宽表可以横向滚动或点「放大表格」。不同文档的公式格式有差异，请对照原稿核对复杂符号。已有阅读器的更新步骤见[导入说明](skills/nature-browser-reader/references/import.md)。

## 先选模型和翻译范围

说明阅读用途，例如「我要复现这篇论文，优先看方法和图表」。Skill 会先列出各环节的推荐模型、推理强度、备选档位和翻译范围，等你决定。可选推荐分工、单模型或自定义组合。若已明确授权自动选择，可直接执行。

- Codex 可按任务考虑 Luna、Sol、Terra、Astra。Claude 可考虑 Haiku、Sonnet、Opus、Fable。实际分派取决于当前账号、宿主和权限。无法切换时会说明可行选项。
- 正文可以不预翻、只翻重点或全文翻译。普通段落可交给轻量模型低强度分批完成，已有译文会保留。详见[模型选择和批量翻译](skills/nature-browser-reader/references/reading-plan.md)。
- 选中文字或点已有高亮，在浮动工具栏点「翻译」。首次确认模型后，本页可以直接翻译下一处。支持中英互译和复制，独立于聊天。即时翻译需要本机服务，离线可查看已存整段对照。

## 本机文献库

点顶部「文献库」，可按论文或类型浏览，按题名、作者、DOI、标签、笔记和摘录搜索。收藏的图表可以展开查看，笔记、审稿意见、划线和写法收藏可以定位到来源。给论文添加「待复现」「组会」等标签，便于组合筛选。

新版服务把指定阅读器和阅读记录存入 `~/.nature-browser-reader/library/`。同一台电脑上的多个端口可以共用。仅使用本机文献库时运行下列命令，无需模型。需要翻译或问答时去掉 `--library-only`。

```sh
python skills/nature-browser-reader/scripts/serve_reader.py --reader demo/reader.html --library-only
```

旧网页先重新生成。其他浏览器或端口里的旧笔记、图表和写法收藏，可以分别导出 JSON 后在文献库导入。详见[归档与备份](skills/nature-browser-reader/references/library.md)。

## 边读边问，可以带图片和文件

选中原文点「提问」，粘贴截图、拖入文件或点「添加附件」。例如，选中论文里讨论误差的段落，附上自己的实验图和一份 CSV，问「我的数据在哪个区间和文中的趋势不一致？请分别标出原文段落和数据行。」

PDF 可以选页，读图表和扫描件时勾选「按图片读」。也支持 PNG、JPG、WebP、DOCX 正文、Markdown、TXT、CSV、TeX 等。附件先在本机预览，文字可以删改。每次发送都会带上还在列表里的附件，换模型前请核对。移除后不再随下一条问题发送。

问答可使用 Codex CLI、Claude Code、Claude API、Gemini、DeepSeek、OpenAI 或本地兼容接口。下拉框只显示本机服务已发现或已配置的选项。看图需要视觉模型。配置、附件限制和数据去向见[边读边问](skills/nature-browser-reader/references/agent-chat.md)。

顶部可切换双语、中文和英文，以及象牙、羊皮和暗夜主题。支持全文搜索、划线、按段落记笔记和记录审稿意见。阅读进度保存在当前浏览器。通过本机服务阅读时，笔记也会写入文献库。直接双击 HTML 时，笔记保存在当前浏览器。笔记支持导出 Markdown 或备份为 JSON。

## 一键复制和导出引用

论文首页导出本文。点正文编号可导出对应文献。打开右侧「引文」可导出整份书目。默认一键复制新版国标或下载 RIS。「更多格式」可以勾选多篇、预览、换样式和调整编号。浏览器分别记住最近使用的期刊样式和文献管理格式。

| 用途 | 格式 |
| --- | --- |
| 中文期刊 | GB/T 7714—2025 和 2015，各有顺序编码制、著者-出版年制 |
| 英文期刊 | APA 7、IEEE、Nature、Vancouver、Harvard、MLA 9、Chicago 18 著者年份制 |
| Word 等文字处理软件 | 复制富文本、下载 RTF 或纯文本 TXT |
| 文献管理和排版 | RIS、BibTeX、EndNote Tagged、CSL-JSON |

试用时点示例中的 `[3]`，在「更多格式」切换原刊中文、期刊提供的英文著录、同一编号下的中英对照。缺少完整英文信息时保留原刊信息并提示。管理软件文件每篇只导出一条。浏览器限制富文本复制时可直接下载 RTF。导出可离线使用，投稿前仍需核对目标期刊的具体要求。

## 点击编号查看参考文献

在中英文正文或逐段摘录里点 `[1]`，右侧会显示这篇文献的内容概述、本文引用它的原因、作者及发表时单位。可以打开 DOI、已核实的全文链接或学术搜索，也能回到文末书目和其他引用位置。合并引用如 `[1–2]` 可在侧窗内切换。按 Esc 或点「关闭」返回原来的面板。手机上从底部展开。

右侧「引文」可按编号、题名、作者或 DOI 检索。通过本地问答服务打开时，可把文献信息和当前段落带到「提问」，编辑后点发送。打开侧窗本身无需联网。示例的巡检情境是虚构的，引用的三篇综述可通过 DOI 查阅。

旧页面需重新生成。脚本会识别常见的编号书目，内容概述、单位和引用原因在生成时核对并写入，缺项会留空或标明。见[引文侧窗格式](skills/nature-browser-reader/references/citations.md)。

## 收藏论文里的好图

打开「图表 → 本文图集」可以一起看论文原图、数据重绘图和原表文字。点图卡放大，查看图注、出处和绘图讲解。示例里有一张时间线，演示如何用圆点标出事件、用浅色带表示持续区间。

在正文、大图或图集点「收藏图表」，选图型或新建分类，勾选配色、多图排版、标注等亮点，也可以写自己的标签和绘图心得。在书架或阅读器打开「图表收藏」，按分类、亮点和来源筛选，或直接搜论文、图注和心得。点「回到原文」可定位到对应段落。

通过本机服务收藏的图表和心得也会进入本机文献库，同一库里的不同论文和端口都能查到。直接双击 HTML 时，图表保存在浏览器的 IndexedDB 中，部分浏览器会隔离不同文件的收藏。离线使用时，换设备或清理浏览器前，点「备份收藏」保存 JSON，可在新版文献库中导入。备份包含图像和心得，分享前请检查内容和图片授权。

已有旧版网页时，用原来的输入重新生成阅读器和书架。图型与双语绘图讲解的写法见[导览数据格式](skills/nature-browser-reader/references/guide-format.md)。

## 写作拆解、收藏与相似工作

「写作拆解」面板把论文的写法拆成可以照着写的步骤：全文思路链、引言怎样从大背景收窄到问题（漏斗）、每条贡献对应哪个缺口和证据，以及每一节的写作动作和可套用句式。句式下可以直接写仿写草稿。

全文、整节、单段或划选的句子都能收藏，选“漏斗式引言”“问题引出”“贡献陈述”等标签并记下好在哪里。收藏跨论文保存在同一浏览器，书架页汇总，可导出成按标签分组的写作素材库 Markdown。

「相关文献」面板列出生成时核对过的类比表（相同点、不同点、可借鉴），也能联网到 OpenAlex 检索相似工作（DOI 关联、引用本文、本文参考文献和关键词），按与本文的文本相似度排序，加入自己的类比表后导出。生成时可用 `scripts/find_related.py` 取候选。写法见[写作拆解与相似工作](skills/nature-browser-reader/references/writing-analysis.md)。

## 用在自己的论文上

将完整的 [`nature-browser-reader` 文件夹](skills/nature-browser-reader/) 放进 Agent 的技能目录，保留 `SKILL.md`、脚本、模板和参考说明。Claude 桌面端上传 ZIP 时，只打包这个文件夹。仓库中的 demo 和 tests 无需安装。

| 环境 | 安装位置或入口 |
| --- | --- |
| Codex、Gemini CLI | 项目的 `.agents/skills/` |
| Claude Code | 项目的 `.claude/skills/` |
| Claude / Cowork | Customize → Skills → 上传 Skill ZIP |
| Cursor | 项目的 `.cursor/skills/` |
| VS Code Copilot | 项目的 `.github/skills/` |

生成网页需要 Agent 能读写文件并运行 Python。附上论文，请它「用 nature-browser-reader 把这篇论文做成双语阅读器，保留原图、参考文献和逐段讲解」。Skill 已包含[独立导入脚本](skills/nature-browser-reader/references/import.md)，无需另装 nature-reader。PDF 提取需要 PyMuPDF。导入后按已确认的分工核对版面、整理图表、翻译所选范围并撰写导览。也可复用已有的 `source_map.json` 和按[数据格式](skills/nature-browser-reader/references/guide-format.md)写好的 `guide.json`。

```sh
python -m pip install "pymupdf>=1.24"
python skills/nature-browser-reader/scripts/import_paper.py paper.pdf --out work
```

渲染已有数据只需 Python 标准库，已用 Python 3.12 验证。在仓库根目录运行前两条命令可重新生成示例和书架，后两条运行测试。

```sh
python skills/nature-browser-reader/scripts/render_reader.py --source-map demo/source_map.json --guide demo/guide.json --output demo/reader.html --shelf-url index.html
python skills/nature-browser-reader/scripts/render_shelf.py --folder demo
python -m unittest discover -s tests
node --test tests/citation_formats.test.cjs
```

可选的引文和图表交互测试使用 Node.js 22.4+ 和本机 Chrome 或 Chromium。在仓库根目录运行 `node tests/figure_library_browser.mjs "<浏览器可执行文件路径>"`，测试会使用独立的临时浏览器配置。

网页内置 [KaTeX](https://katex.org/) 0.19.1 和字体，离线打开和本机问答都能显示公式。正文、导览、逐段精读和问答回复支持行内与独立公式。复制段落或带公式提问时保留 LaTeX，无法解析的表达式也会保留原文。旧网页需重新生成。

## 启动问答示例

在读者电脑上登录 Codex CLI 或 Claude Code，或按[问答配置](skills/nature-browser-reader/references/agent-chat.md)设置模型。然后从仓库根目录运行下面的命令，打开终端显示的本地地址。

```sh
python skills/nature-browser-reader/scripts/serve_reader.py --reader demo/reader.html
```

直接打开 HTML 可以离线阅读。要使用附件和模型选择，请用新版模板重新生成旧页面，并重启本地问答服务。换端口前建议备份笔记和图表收藏。

## 许可证

[MIT](LICENSE)
