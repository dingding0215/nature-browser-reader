# 开始前的选项与按需讲解

一篇论文做成阅读器，最费 token 的是两件事：把整份材料反复读进上下文，和给每一段都写中英两份讲解加比方。这里的做法是先问清读者要什么，再只给需要的段落写讲解，其余段落留到阅读时选中再问。

## 1. 先弹出选项

导入论文之后、写任何讲解之前，运行：

```sh
python scripts/depth_plan.py --intake
```

它输出三个问题（阅读方式、用量、翻译）和一句自定义提示。宿主有提问工具时直接用它弹窗：Claude / Cowork 用 AskUserQuestion，每题一张卡片，选项原样照搬，工具会自动附带「其他」输入框，用户可在那里写自己的需求。Codex 等没有弹窗的宿主，把三个问题写成带编号的短菜单，末尾附上自定义提示，等用户回复。

- 用户选「复现 / 审稿 / 学写法」时，在同一轮里追问是哪一种，不另起一轮。
- 用户在「其他」里写的需求优先于选项。常见写法如「只精读第 3 节」，对应 `--focus 3`；「讲解只要中文」对应 `--languages zh`；「不要写作拆解」对应 `--no-writing`。
- 用户已经在请求里说清楚了（如「帮我泛读这篇」），就不再弹窗，直接按所说的生成方案并简报一句。
- 模型分工（[reading-plan.md](reading-plan.md)）只在宿主确实能分派多个模型时，作为方案简报里的一行附上，不再单独问一轮。

## 2. 生成方案并给用户看一眼

```sh
python scripts/depth_plan.py --source-map work/source_map.json --mode study --budget balanced --output work/plan.json --packs work/packs
```

| 选项 | 取值 |
|---|---|
| `--mode` | `skim` 泛读、`study` 通读（默认）、`deep` 精读、`reproduce` 复现、`review` 审稿、`write` 学写法 |
| `--budget` | `lean` 省、`balanced` 均衡、`deep` 讲透。省档默认只写中文 |
| `--languages` | `zh`、`en` 或 `zh,en` |
| `--focus` | 标题里含这个词的节一律细讲，可重复 |
| `--guide` | 已有的 guide.json；写过的段落沿用，不重写 |

脚本按标题认出每一节是引言、方法、实验、结果还是结论，再按阅读方式给每段定一个深度。

| 深度 | 预先写什么 |
|---|---|
| full | body 讲解（3–5 句）加 analogy 生活比方 |
| brief | 一两句 body，没有比方 |
| ask | 不预写；读者选中原文点「提问」时现问 |

在泛读或省档下，各节首尾段、公式密集段和方法、结果节的开头段仍会预写一两句，读者不至于整节摸黑。打印出的表格和用量估算原样给用户看，用户可以再改（「第 4 节也要细讲」），改后重跑这一条命令。

## 3. 按节写，别读整份映射

`--packs` 为每一节写一份很小的 Markdown，里面只有这一节要讲的段落，公式换成一行文字（如 `[公式 M0012: a^{2} + b^{2} = c^{2}]`）。从 Word 导入的 `source_map.json` 带着公式图形数据，一篇 270 个公式的论文约 15 万 token，**不要整份读进上下文**，写讲解只读这些分节材料。公式文字是从版面还原的，分式和求和号可能错位，拿不准时去看原文。

逐份处理：读一份，按里面的说明写同名 `.json`，再读下一份。宿主支持派给子任务或轻量模型时，每份材料自成一体，可以分出去并行写，只需附上 [plain-language.md](plain-language.md)。全部写完后合并：

```sh
python scripts/depth_plan.py --merge work/packs --guide work/guide.json --output work/plan.json
```

导读卡、写作拆解和同类论文按方案里的开关写。写导读只需摘要、引言末段、结论和各节标题，不必重读全文。

## 4. 按方案生成并核对

```sh
python scripts/render_reader.py --source-map work/source_map.json --guide work/guide.json --plan work/plan.json --output work/reader.html
```

加了 `--plan` 后，渲染器只检查方案里 full 和 brief 的段落有没有写齐；ask 的段落在「逐段」面板里显示「按某方案没有预先写讲解，选中原文点『提问』就能现问」。交付时告诉用户用的是什么方案、预写了多少段、哪些留给阅读时提问。之后想加深，用新的 `--mode` 加 `--guide` 重跑，已写的段落不会重写。

## 省 token 的几条规矩

- 每段原文只读一次。翻译、讲解、写作拆解各自只取需要的段落。
- 讲解默认写两种语言时，输出约多八成。用户只看中文时只写中文。
- 正文翻译和 brief 段适合交给轻量模型。full 段和推导复核留给强模型，只在用户已同意的分工下这样派。
- 不确定的数字、阈值或结论写进讲解里，标成待核对，别为它们回头重读全文。
