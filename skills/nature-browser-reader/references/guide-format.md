# 导览和审稿的数据格式

新增解读用 `{ "zh": "中文", "en": "English" }`，写法见[通俗讲解写法](plain-language.md)。原文、译文、页码和段落顺序来自 `source_map.json`。`sources` 填 `blocks[].id`，所选段落需要有原文。下面的 ID 和数据仅用于说明字段。

```json
{
  "metadata": [
    {"label":{"zh":"观察范围","en":"Study scope"},"value":{"zh":"三个场景","en":"Three scenarios"},"sources":["S002"]}
  ],
  "cards": [
    {"title":{"zh":"核心故事","en":"The story in one sentence"},"body":{"zh":"正文中的主线。","en":"The main finding."},"analogy":{"zh":"生活情境里对应的过程。","en":"The corresponding everyday process."},"sources":["S002"]}
  ],
  "close_read": {
    "S002": {"body":{"zh":"讲清这一段的作用和理由。","en":"Explain their role and reasoning."},"analogy":{"zh":"生活中常见的对应情境。","en":"A comparable everyday situation."}}
  },
  "visuals": [
    {"title":{"zh":"恢复用时","en":"Time to recovery"},"body":{"zh":"写清数据来自哪张原表和比较口径。","en":"Identify the source table and basis for comparison."},"sources":["T001"],"chart":{"unit":{"zh":"秒","en":"s"},"categories":[{"zh":"场景一","en":"Scenario 1"}],"series":[{"label":{"zh":"用时","en":"Duration"},"values":[3]}]}}
  ],
  "reviews": [
    {"title":{"zh":"需要核对的判断","en":"Claim to verify"},"body":{"zh":"写清证据、影响和可执行的核查方式。","en":"Provide the evidence, its implications, and a concrete check."},"sources":["S002"],"severity":"check"}
  ]
}
```

- **论文信息**　从原文或已核实的记录填写 `source_map.paper` 的 `title`、`authors`、`venue`、`year`、`volume`、`issue`、`pages`、`publication_date`、`doi`。`title_zh` 使用已有中文标题或根据原题翻译。引用量同时记录 `citation_count`、`citation_source` 和查询日期 `citation_as_of`；已核实的分区使用 `journal_rank`，字段为 `value`、`scheme`、`year`。样本量、观察地点、研究时间等正文数据填入 `metadata` 并引用段落。找不到可靠依据时保留为空。
- **全篇导览**　依次写核心故事、研究问题、解决方法和结果。用一句话交代故事，讲清做了什么比较、结果有多大、在哪些条件下成立。如果材料只含方法或是节选，点明可见材料中的结果范围。每张卡附 `analogy` 和 `sources`。
- **逐段精读**　逐个覆盖有原文的阅读块。先解释这一段的主张、在全文中的作用和需要理解的术语，再换一个具体生活情境说明同一种机制。类比保留原文的关系、方向或因果强度；假设情境标为类比，论文结果写在解释里。
- **图表与可视化**　保留 `source_map.figures` 中的原图和原图注。可用 `asset` 指定其中的图 ID。原表中可核查的非负数值可以放进 `chart`；每组数值与类别一一对应，缺失填 `null`，零填 `0`。在图卡注明单位、分母或统计口径。原图或源数据不完整时，显示来源及缺口。合计与正文口径有差别时分别标明，比例或合计从同一组数据计算。
- **笔记与审稿**　可预填基于原文的审稿检查点，给齐可追溯的出处。`severity` 可填 `major`、`minor` 或 `check`。个人笔记和审稿记录由用户在网页内填写，和生成时提供的检查点并排显示。

## 渲染器额外读取的字段

- **图表类型**　`chart.type` 可填 `column`（默认，竖向分组柱状图，适合多组对比）、`bar`（横向条形，类别名较长时用）、`stacked`（每个系列一条百分比堆叠条，适合构成/占比，类别多时自动配色）。数值规则不变：非负、缺失填 `null`。
- **术语表**　`source_map.glossary[]` 的 `term`（原文）、`translation`（译名）、`note`（可为 `{zh,en}`）。正文每段首次出现的术语加虚下划线，悬停显示释义；导览页末尾列出全表。
- **公式**　`source_map.equations[]` 若写了 `placed_after`（某个块 ID）且该公式没有对应的 `equation` 块，渲染器会把它插到该块后。`type: "equation"` 的块用同 ID 的 `latex`、`equation_number`。联网时用 KaTeX 渲染，离线显示 LaTeX 源码；`confidence: "low"` 会标"低置信转写"。
- **论文信息**　`paper.affiliations`、`paper.funding` 可填字符串、字符串数组或 `{zh,en}`，显示在作者行下方。`authors` 用于生成 GB/T 7714、APA、BibTeX 引用，姓名按"名 姓"或"姓, 名"书写。
- **精读**　`close_read` 的键也可以是公式 ID（如 `E001`）。
