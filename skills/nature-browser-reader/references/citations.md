# 引文侧窗

先保留原论文的编号。正文里的 `[12]` 对应文末第 12 条，不能按检索返回顺序重排。不要从推荐论文列表 `related` 推断引文编号。

## 生成时准备

1. 从来源映射和原论文核对文末书目。遇到扫描件、断行、跨页或上标丢失，回看页面。把文献编号、引用段落和书目块 ID 分开保存。
2. 优先用 DOI 对照出版页、论文首页或可信的开放存档。没有 DOI 时交叉核对题名、作者、年份和期刊。作者按原顺序列出，单位用发表时署名。仅在身份核实后链接作者主页或 ORCID。只添加核实过的全文地址。查不到的信息留空。
3. 阅读摘要或全文后写 `summary`，用两三句话交代研究问题、做法和主要发现或范围。用 `basis` 写明看到了全文、摘要还是出版页。只有书目时不推断结论。用 `uses` 按引用段落解释这条文献在此处支持哪句话，区分本文作者的用法和被引论文自己的结论。
4. 将结果写入 `guide.json`。侧窗内直接展示这些内容，离线也能读。点击站外链接时浏览器才访问对应站点。带到问答的内容在用户点击发送后交给 Agent。

## 数据示例

```json
{
  "references": [
    {
      "number": 2,
      "source": "R002",
      "title": {"zh":"水下自主航行器的被动与主动定位技术综述","en":"AUV localisation: a review of passive and active techniques"},
      "authors": [
        {"name":"Francesco Maurelli","affiliation":"Jacobs University Bremen"},
        {"name":"Szymon Krupiński","affiliation":"Jacobs University Bremen"},
        {"name":"Xianbo Xiang","affiliation":"Huazhong University of Science and Technology"},
        {"name":"Yvan Petillot","affiliation":"Heriot-Watt University"}
      ],
      "year": 2022,
      "venue": "International Journal of Intelligent Robotics and Applications",
      "doi": "10.1007/s41315-021-00215-x",
      "summary": {"zh":"综述比较了利用已有观测估计位置和主动规划路线获取新观测两种思路。","en":"The review compares localisation from available observations with planning motion to obtain more informative observations."},
      "basis": {"zh":"依据开放全文。","en":"Based on the open article."},
      "uses": {"S002":{"zh":"这里引用综述，帮助读者比较不同的水下定位策略。","en":"The review gives context for comparing underwater localisation strategies."}},
      "links": [{"label":{"zh":"开放全文","en":"Open article"},"url":"https://link.springer.com/article/10.1007/s41315-021-00215-x"}]
    }
  ]
}
```

仅 `number` 必填。没有对应的书目块时省略 `source`，可用 `raw` 保存书目原文。`authors` 也可用姓名字符串数组，作者对象可加 `url`。题名、概述、依据、机构、链接标签和引用说明支持字符串或中英对象。外链只接受 HTTP(S)。有 DOI 时自动显示 DOI 入口，有书目信息时提供 Google Scholar 检索。

脚本识别文末 References、Bibliography、参考文献等标题后的编号条目，也识别标为 `reference` 的块，支持行首 `[2]`、`2.`、`2)` 等。它会提取原始书目和可识别的 DOI、网址。可以在 `source_map.references` 中提供同格式的编号记录，`guide.references` 按编号补充或覆盖字段。对照原文检查自动提取的 DOI 尾部标点和跨页断行。

## 导出所需的书目字段

当前论文用 `source_map.paper`，被引论文用各自的 `references` 记录。两处都按原刊信息填写。

- `language` 用 `zh` 或 `en` 等原刊语种。题名有多个版本时用 `original_title` 指定正式原题。可另填 `sentence_title`，按句首大写规则核对专名和缩写。切换阅读语言不改变导出题名。
- `venue` 只写刊名。`year`、`volume`、`issue`、`pages` 分开填写。用文章号的论文填 `article_number`。已核对的期刊缩写放在 `journal_abbrev`，缺少时使用全称。`doi` 和 `url` 分别填标识符与公开链接。
- `authors` 按署名顺序逐人填写。中文姓名可以直接写字符串。西文姓名可写 `{"name":"Yu-long Huang","family":"Huang","given":"Yu-long"}`。复姓和连字符姓名优先分字段。机构署名写 `{"literal":"机构全名"}`，避免误拆。
- 中文论文有期刊正式英文著录时，增加 `english` 对象，内含 `title`、`venue`、`authors`，也可填 `sentence_title` 和 `journal_abbrev`。三项基本信息齐全才启用英文输出。不要用机翻题名或自行拼写的姓名代替。示例的第 3 篇可在[期刊中英文引用页](https://sxwrxtxb.xml-journal.net/cn/article/doi/10.11993/j.issn.2096-3920.2019.03.002?viewType=HTML)核对。
- 期刊论文可填 `publication_type: "article-journal"`。非期刊条目明确填写其他类型并保留 `raw`。未指定类型时，有刊名的条目按期刊处理。其他类型按已有书目输出，文献管理文件使用通用类型，需要在管理器里复核。

国标样式参考 [GB/T 7714—2025](https://yjs.sbs.edu.cn/docs/2026-03/02e54eca1c234744accb1fd2e3864542.pdf)。英文格式可对照 [APA 示例](https://apastyle.apa.org/style-grammar-guidelines/references/examples)、[IEEE 指南](https://journals.ieeeauthorcenter.ieee.org/wp-content/uploads/sites/7/IEEE_Reference_Guide.pdf)、[Nature 投稿指南](https://www.nature.com/nature/for-authors/formatting-guide)、[Chicago 著者年份示例](https://www.chicagomanualofstyle.org/tools_citationguide/citation-guide-2.html)和 [MLA 期刊页码与 DOI 说明](https://style.mla.org/page-range-and-doi/)。这些模板面向常见期刊论文。网络首发、补刊、特殊作者署名和各刊自定义标点需按投稿指南核对。

## 容易混淆的标记

正文和逐段摘录支持方括号、全角括号中的编号组、范围和常见 Unicode 数字上标，如 `[1, 3–5]`、`［2，4］`、`¹,³`。只在能对应书目时生成入口。侧窗为同组编号提供切换按钮。数学环境和普通圆括号内的数字默认保留原样。

有歧义时在 `guide.json` 用 `citation_marks` 指定段落、准确的文字和对应编号。例如 `{"citation_marks":{"S002":{"(2)":[2],"[1, 2]":[]}}}` 让该段的 `(2)` 打开文献 2，同时把表示区间的 `[1, 2]` 保留为普通文本。规则作用于该段中英两版所有相同片段。若同段中同形标记含义不同，选包含相邻文字的唯一片段。核对后再交付。
