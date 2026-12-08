# Nature Browser Reader

把论文做成可在浏览器里打开的双语阅读器。左侧是原文与译文，右侧的导览、精读、图表和审稿要点都能跳到对应的原文。

An interactive Chinese–English paper reader with a source-linked guide, close reading, charts, and browser-local notes.

## 试用

下载或克隆此仓库，用浏览器直接打开 `demo/index.html`。书架里有一篇虚构的水下机器人案例。示例包含双语导览、现实情境类比、图表、公式和审稿要点。

导览和逐段精读默认面向第一次接触这个领域的读者。先用常用词讲清动机和做法，再给专业词，并用一个能对回原文的生活场景解释机制。

顶部可切换双语、中文和英文，以及象牙、羊皮和暗夜主题。支持全文搜索、划线、按段落记笔记和记录审稿意见。阅读进度和笔记保存在当前浏览器，笔记可导出为 Markdown 或备份为 JSON。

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

收藏和图像保存在浏览器的 IndexedDB 中。同一浏览器、同一存储范围内的论文共享收藏。部分浏览器会隔离本地文件，离线文件和本地问答地址也可能分开存储。换设备、换端口或清理浏览器前，点「备份收藏」保存 JSON，再在新页面「导入收藏」。导入会保留已有的同一条收藏。备份包含图像和心得，分享前请检查内容和图片授权。重新打开相应阅读器或书架可恢复本地出处链接。

已有旧版网页时，用原来的输入重新生成阅读器和书架。图型与双语绘图讲解的写法见[导览数据格式](skills/nature-browser-reader/references/guide-format.md)。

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
node --test tests/citation_formats.test.cjs
```

可选的引文和图表交互测试使用 Node.js 22.4+ 和本机 Chrome 或 Chromium。在仓库根目录运行 `node tests/figure_library_browser.mjs "<浏览器可执行文件路径>"`，测试会使用独立的临时浏览器配置。

网页可离线打开。含公式的页面联网时会从 cdnjs 加载 KaTeX，离线时显示 LaTeX 源码。

## 划线提问

登录 Codex CLI 后，从仓库根目录运行下面的命令，再打开终端显示的本地地址。

```sh
python skills/nature-browser-reader/scripts/serve_reader.py --reader demo/reader.html
```

选中正文中的文字并点「问 Agent」。右栏会带上引文和出处，回复边生成边显示。也可直接在「问 Agent」面板输入问题。更多用法见[启动 Agent 问答](skills/nature-browser-reader/references/agent-chat.md)。

## 许可证

[MIT](LICENSE)
