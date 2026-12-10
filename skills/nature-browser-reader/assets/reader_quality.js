(() => {
  'use strict';

  // Manuscript self-check panel. Data: data.quality (written by the reviewer, validated by
  // manuscript_check.validate) and data.qualityMetrics (counted by manuscript_check.metrics).
  const R = window.NatureReader;
  const root = document.getElementById('quality-root');
  if (!R || !root) return;
  const { data, blocks, store, paperKey, node, uiSpan, L } = R;
  const quality = data.quality || null;
  const metrics = data.qualityMetrics || null;
  const doneKey = paperKey('quality-done');

  const RULES = [
    {
      id: 'story', zh: '先讲为什么，再讲怎么做', en: 'Why before how',
      asks: [
        ['现有研究到底卡在哪里？', 'What exactly is wrong with existing work?'],
        ['这个问题为什么值得解决？', 'Why is the problem worth solving?'],
        ['你的方法为什么能解决它？', 'Why does your method solve it?'],
      ],
      tip: ['科研可以试错着做，论文要按逻辑写。别按「用了什么模型、加了什么模块、提升了多少」的流水账顺序。',
        'Research can be trial and error; the paper should follow the logic, not the order you built things in.'],
    },
    {
      id: 'thread', zh: '一条主线贯穿全文', en: 'One storyline throughout',
      asks: [
        ['引言提出的每个问题，方法里有没有对应的解决办法？', 'Does every problem in the introduction get a solution in the method?'],
        ['每个办法在实验里有没有对应的证据？', 'Does every solution get evidence in the experiments?'],
        ['结论有没有回到这些问题上作答？', 'Does the conclusion answer those problems?'],
      ],
      tip: ['引言说三个挑战、方法给四个模块、实验验另几件事，单看都对，连起来就读不懂。',
        'Three challenges, four modules and experiments on something else read fine alone and make no sense together.'],
    },
    {
      id: 'simplicity', zh: '不为显得创新而堆复杂度', en: 'No complexity for show',
      asks: [
        ['每个模块、每条公式是为解决哪个问题加的？', 'Which problem does each module or equation address?'],
        ['去掉它，结论会不会变？有没有证据说明它必要？', 'Would removing it change the result? Is there evidence it is needed?'],
        ['有没有更简单的做法也能解决？', 'Would something simpler work as well?'],
      ],
      tip: ['方法复杂不等于创新强。简单方法有效解决有价值的问题，本身就是好工作。',
        'Complexity is not novelty. A simple method that solves a worthwhile problem is good work.'],
    },
    {
      id: 'evidence', zh: '实验是证据，不是堆结果', en: 'Experiments as evidence',
      asks: [
        ['这组实验想回答什么问题？', 'What question does this experiment answer?'],
        ['这张图、这张表支撑文中哪个观点？', 'Which claim does this figure or table support?'],
        ['有没有图表跟核心论点无关？', 'Is any figure unrelated to the main claim?'],
      ],
      tip: ['画每张图之前先问它要证明什么。审稿人没有义务从十几张图里自己找贡献。',
        'Ask what each figure proves before you draw it. Reviewers should not have to dig for the contribution.'],
    },
    {
      id: 'readability', zh: '降低读者理解成本', en: 'Easy to follow',
      asks: [
        ['不做这个细分方向的人，能看懂你在研究什么吗？', 'Can someone outside the subfield tell what you study?'],
        ['能看懂它为什么值得研究吗？', 'Can they tell why it is worth studying?'],
        ['术语、缩写第一次出现时解释了吗？句子是不是太长？', 'Are terms defined at first use? Are sentences too long?'],
      ],
      tip: ['专业和好读不矛盾：把复杂的问题用清楚、准确的话讲明白。',
        'Being expert and readable do not conflict: say complex things clearly and precisely.'],
    },
  ];
  const STATUS = {
    pass: ['达到', 'Met'], partial: ['部分达到', 'Partly met'], fail: ['未达到', 'Not met'], na: ['无法判断', 'Can’t tell'],
  };
  const EXP = { serves: ['支撑论点', 'Supports a claim'], weak: ['证据偏弱', 'Weak evidence'], orphan: ['没有对应论点', 'Supports no claim'] };
  const ROLE = {
    abstract: ['开头', 'Opening'], intro: ['引言', 'Introduction'], related: ['相关工作', 'Related work'], method: ['方法', 'Method'],
    experiment: ['实验', 'Experiments'], results: ['结果', 'Results'], discussion: ['讨论', 'Discussion'], conclusion: ['结论', 'Conclusion'],
    appendix: ['附录', 'Appendix'], other: ['其他', 'Other'],
  };

  const lang = () => R.language();
  const pick = t => (!t ? '' : lang() === 'en' ? t.en || t.zh || '' : t.zh || t.en || '');
  const has = t => Boolean(t && (t.zh || t.en));
  const tr = pair => L(pair[0], pair[1]);
  const button = (cls, zh, en, props = {}) => node('button', { type: 'button', className: cls, ...props }, uiSpan(zh, en));

  function bi(texts, tag = 'span') {
    const fragment = document.createDocumentFragment();
    if (!texts) return fragment;
    if (!(texts.zh && texts.en && texts.zh !== texts.en)) {
      fragment.append(node(tag, { textContent: texts.zh || texts.en || '' }));
      return fragment;
    }
    fragment.append(node(tag, { 'data-content-lang': 'zh', lang: 'zh-Hans', textContent: texts.zh }),
      node(tag, { 'data-content-lang': 'en', lang: 'en', textContent: texts.en }));
    return fragment;
  }
  function chips(ids, empty) {
    const list = node('ul', { className: 'source-links' });
    for (const id of ids || []) {
      if (blocks.has(id)) list.append(node('li', {}, node('a', { href: `#source-${id}`, textContent: R.sourceLabel(id) })));
    }
    if (list.children.length) return list;
    return empty ? node('span', { className: 'qc-gap' }, uiSpan(...empty)) : null;
  }
  function badge(status) {
    return node('span', { className: 'qc-badge', 'data-status': status }, uiSpan(...STATUS[status]));
  }

  let done = store.get(doneKey, {});
  if (!done || typeof done !== 'object' || Array.isArray(done)) done = {};
  const saveDone = () => store.set(doneKey, done);

  /* ------------------------------------------------------------ asking the agent */
  function ruleQuestion(rule) {
    const asks = rule.asks.map((a, i) => `${i + 1}) ${tr(a)}`).join(' ');
    return L(
      `请按「${rule.zh}」这条标准审阅这篇稿子，用大白话回答：${asks} 先给结论（达到 / 部分达到 / 未达到），再列出原文依据并带段落编号，最后给可以直接照着改的建议。原文没有的内容直接说没有，不要替作者补。`,
      `Review this manuscript against “${rule.en}”: ${asks} Give a verdict first (met / partly met / not met), then the evidence with paragraph IDs, then concrete fixes. Say plainly when something is missing; do not fill gaps for the author.`);
  }
  function askRule(rule, anchor) {
    const id = anchor && blocks.has(anchor) ? anchor : R.currentBlock();
    const el = document.getElementById(`source-${id}`);
    const text = el ? R.plainText(el).trim().slice(0, 2400) : '';
    if (text) R.askAbout({ blockId: id, text }); else R.askAbout();
    document.dispatchEvent(new CustomEvent('reader:prefill-question', { detail: { question: ruleQuestion(rule) } }));
  }
  function askAll() {
    const list = RULES.map((r, i) => `${i + 1}. ${L(r.zh, r.en)}`).join('\n');
    R.askAbout();
    document.dispatchEvent(new CustomEvent('reader:prefill-question', { detail: { question: L(
      `请按下面五条标准逐条审阅这篇稿子，每条先给结论（达到 / 部分达到 / 未达到），再给段落编号依据和改法：\n${list}\n最后画一张表：引言提出的每个问题，在方法、实验、结论里分别对应哪一段，缺的标「缺」。`,
      `Review this manuscript against the five rules below. For each, give a verdict, the evidence with paragraph IDs, and fixes:\n${list}\nThen make a table: for each problem raised in the introduction, which passage answers it in the method, the experiments and the conclusion; mark gaps.`) } }));
  }

  /* ------------------------------------------------------------ pieces */
  function scoreboard() {
    const row = node('div', { className: 'qc-score', role: 'list' });
    for (const rule of RULES) {
      const found = quality?.rules.find(r => r.rule === rule.id);
      const status = found?.status || 'na';
      const open = node('button', { type: 'button', className: 'qc-score-item', 'data-status': quality ? status : 'none', role: 'listitem' },
        node('span', { className: 'qc-dot' }), node('span', { className: 'qc-score-name' }, uiSpan(rule.zh, rule.en)),
        quality ? node('span', { className: 'qc-score-status' }, uiSpan(...STATUS[status])) : null);
      open.addEventListener('click', () => {
        const card = document.getElementById(`qc-rule-${rule.id}`);
        if (!card) return;
        card.open = true;
        card.scrollIntoView({ block: 'start', behavior: 'smooth' });
      });
      row.append(open);
    }
    return row;
  }

  function issueList(rule, found) {
    if (!found.issues.length) return null;
    const list = node('ol', { className: 'qc-issues' });
    found.issues.forEach((issue, i) => {
      const key = `${rule.id}:${i}`;
      const box = node('input', { type: 'checkbox', checked: Boolean(done[key]) });
      const item = node('li', { className: 'qc-issue', 'data-severity': issue.severity },
        node('div', { className: 'qc-issue-head' },
          node('span', { className: 'qc-sev' }, uiSpan(...(issue.severity === 'major' ? ['要紧', 'Major'] : ['小问题', 'Minor']))),
          node('label', { className: 'qc-done' }, box, uiSpan('改好了', 'Fixed'))),
        node('div', { className: 'step-body' }, bi(issue.text)),
        node('div', { className: 'qc-fix' }, node('b', {}, uiSpan('怎么改', 'How to fix')), bi(issue.fix)),
        chips(issue.sources));
      item.classList.toggle('is-done', box.checked);
      box.addEventListener('change', () => {
        if (box.checked) done[key] = true; else delete done[key];
        saveDone();
        item.classList.toggle('is-done', box.checked);
        refreshProgress();
      });
      list.append(item);
    });
    return list;
  }

  function chainTable() {
    if (!quality?.chain?.length) return null;
    const cols = [['intro', '引言提出', 'Raised in intro'], ['method', '方法回应', 'Method'], ['evidence', '实验证据', 'Evidence'], ['conclusion', '结论回应', 'Conclusion']];
    const head = node('tr', {}, node('th', {}, uiSpan('问题', 'Problem')), ...cols.map(([, zh, en]) => node('th', {}, uiSpan(zh, en))));
    const body = node('tbody');
    for (const row of quality.chain) {
      const broken = !(row.method.length && row.evidence.length && row.conclusion.length);
      body.append(node('tr', { className: broken ? 'is-broken' : '' },
        node('th', { scope: 'row' }, bi(row.question), has(row.note) ? node('small', {}, bi(row.note)) : null),
        ...cols.map(([key]) => node('td', { className: row[key].length ? '' : 'is-gap' }, chips(row[key], ['缺', 'Missing'])))));
    }
    const gaps = quality.chain.filter(r => !(r.method.length && r.evidence.length && r.conclusion.length)).length;
    return node('div', { className: 'qc-block' },
      node('h4', {}, uiSpan('证据链：每个问题有没有走完一圈', 'Evidence chain: does each problem go full circle?')),
      node('p', { className: 'study-lead' }, gaps
        ? uiSpan(`${quality.chain.length} 个问题里有 ${gaps} 个没走完，红色格子就是断的地方。`, `${gaps} of ${quality.chain.length} problems break off; red cells show where.`)
        : uiSpan('每个问题都在方法、实验和结论里有对应的段落。', 'Every problem is answered in the method, the experiments and the conclusion.')),
      node('div', { className: 'table-wrap' }, node('table', { className: 'qc-matrix' }, node('thead', {}, head), body)));
  }

  function experimentTable() {
    if (!quality?.experiments?.length) return null;
    const body = node('tbody');
    for (const e of quality.experiments) {
      body.append(node('tr', { 'data-status': e.status },
        node('th', { scope: 'row' }, bi(e.item), chips(e.sources)),
        node('td', {}, bi(e.asks)),
        node('td', {}, has(e.supports) ? bi(e.supports) : node('span', { className: 'qc-gap' }, uiSpan('没有', 'None'))),
        node('td', {}, node('span', { className: 'qc-exp', 'data-status': e.status }, uiSpan(...EXP[e.status])))));
    }
    return node('div', { className: 'qc-block' },
      node('h4', {}, uiSpan('每张图表在回答什么', 'What each figure and table answers')),
      node('div', { className: 'table-wrap' }, node('table', { className: 'qc-matrix qc-exp-table' },
        node('thead', {}, node('tr', {}, node('th', {}, uiSpan('图表', 'Item')), node('th', {}, uiSpan('想回答的问题', 'Question it asks')),
          node('th', {}, uiSpan('支撑哪个观点', 'Claim it supports')), node('th', {}, uiSpan('判断', 'Verdict')))), body)));
  }

  function metricLines(ruleId) {
    if (!metrics) return null;
    const lines = [];
    const fig = f => `${f.kind === 'table' ? L('表', 'Table ') : L('图', 'Fig. ')}${f.number}`;
    if (ruleId === 'story' && metrics.intro_order) {
      const h = metrics.intro_order;
      lines.push([h.problem ? L(`引言里第一次点出问题：${R.sourceLabel(h.problem)}`, `Problem first named at ${R.sourceLabel(h.problem)}`)
        : L('引言里没找到「然而 / 但 / 难以 / 不足」这类点出问题的句子。', 'No sentence in the introduction names a problem.'), h.problem]);
      if (h.method) lines.push([L(`第一次说「本文提出」：${R.sourceLabel(h.method)}`, `Method first announced at ${R.sourceLabel(h.method)}`), h.method]);
      if (!h.problem_first) lines.push([L('方法比问题先出现，读者还不知道为什么要这么做。', 'The method comes before the problem.'), null]);
    }
    if (ruleId === 'thread' && metrics.missing_roles.length) {
      lines.push([L(`按小标题没找到：${metrics.missing_roles.map(r => L(...ROLE[r])).join('、')}。标题不规范时请人工核对。`,
        `No heading found for: ${metrics.missing_roles.map(r => ROLE[r][1]).join(', ')}. Check by hand if headings are unusual.`), null]);
    }
    if (ruleId === 'simplicity') {
      const rows = metrics.sections.filter(s => s.formulas);
      if (rows.length) lines.push([L('各节公式数：', 'Formulas per section: ') + rows.map(s => `${s.title.slice(0, 18)} ${s.formulas}`).join('；'), null]);
    }
    if (ruleId === 'evidence' && metrics.unmentioned_figures.length) {
      for (const f of metrics.unmentioned_figures) lines.push([L(`正文从没提到${fig(f)}，读者不知道它要证明什么。`, `${fig(f)} is never mentioned in the text.`), f.id]);
    }
    if (ruleId === 'readability') {
      for (const a of metrics.abbreviations.slice(0, 8)) lines.push([L(`缩写 ${a.term} 第一次出现时没有展开`, `${a.term} is not spelled out at first use`), a.first]);
      lines.push([L(`过长的句子（中文超过 80 字、英文超过 35 词）：${metrics.long_count} 句`, `Long sentences (over 80 Chinese characters or 35 words): ${metrics.long_count}`), metrics.long_sentences[0]?.id || null]);
    }
    if (!lines.length) return null;
    return node('div', { className: 'qc-metrics' }, node('b', {}, uiSpan('脚本数出来的', 'Counted automatically')),
      node('ul', {}, ...lines.map(([text, id]) => node('li', {}, text, id ? chips([id]) : null))));
  }

  function ruleCard(rule, index) {
    const found = quality?.rules.find(r => r.rule === rule.id) || null;
    const status = found?.status || 'na';
    const summary = node('summary', {},
      node('h3', {}, node('span', { className: 'qc-no', textContent: String(index + 1) }), uiSpan(rule.zh, rule.en)),
      found ? badge(status) : null);
    const box = node('details', { className: 'study-card qc-rule', id: `qc-rule-${rule.id}`, 'data-status': status, open: !found || status !== 'pass' });
    const asks = node('ul', { className: 'qc-asks' }, ...rule.asks.map(a => node('li', {}, uiSpan(...a))));
    box.append(summary,
      found ? node('p', { className: 'pattern-line' }, bi(found.finding)) : null,
      node('div', { className: 'qc-asked' }, node('b', {}, uiSpan('审稿人会问', 'A reviewer asks')), asks, node('p', {}, uiSpan(...rule.tip))));
    if (found?.strengths.length) {
      box.append(node('div', { className: 'qc-block' }, node('h4', {}, uiSpan('做得好的', 'What works')),
        node('ul', { className: 'qc-good' }, ...found.strengths.map(s => node('li', {}, node('div', { className: 'step-body' }, bi(s.text)), chips(s.sources))))));
    }
    if (found?.issues.length) {
      box.append(node('div', { className: 'qc-block' }, node('h4', {}, uiSpan('要改的', 'What to fix')), issueList(rule, found)));
    }
    if (rule.id === 'thread') box.append(chainTable() || '');
    if (rule.id === 'evidence') box.append(experimentTable() || '');
    box.append(metricLines(rule.id) || '');
    const ask = button('subtle-button agent-only', '让 Agent 按这条再查一遍', 'Ask Agent to check this rule');
    ask.addEventListener('click', () => askRule(rule, found?.issues[0]?.sources[0] || found?.strengths[0]?.sources[0]));
    box.append(node('div', { className: 'rel-actions' }, ask));
    for (const control of box.querySelectorAll('summary button, summary a')) control.addEventListener('click', e => e.stopPropagation());
    return box;
  }

  /* ------------------------------------------------------------ report */
  function markdown() {
    const lines = [`## ${L('稿件质检', 'Manuscript check')}`, ''];
    if (!quality) {
      lines.push(L('（这份阅读器还没有质检结果。）', '(No manuscript check for this reader yet.)'), '');
      return lines;
    }
    lines.push(pick(quality.verdict), '');
    if (has(quality.scope)) lines.push(`${L('审阅范围', 'Scope')}: ${pick(quality.scope)}`, '');
    RULES.forEach((rule, n) => {
      const found = quality.rules.find(r => r.rule === rule.id);
      lines.push(`### ${n + 1}. ${L(rule.zh, rule.en)}：${tr(STATUS[found.status])}`, '', pick(found.finding), '');
      found.issues.forEach((issue, i) => {
        const mark = done[`${rule.id}:${i}`] ? 'x' : ' ';
        lines.push(`- [${mark}] ${pick(issue.text)}（${issue.sources.join(', ')}）`, `  ${L('改法', 'Fix')}: ${pick(issue.fix)}`);
      });
      if (found.issues.length) lines.push('');
    });
    if (quality.chain.length) {
      lines.push(`### ${L('证据链', 'Evidence chain')}`, '', `| ${L('问题', 'Problem')} | ${L('引言', 'Intro')} | ${L('方法', 'Method')} | ${L('实验', 'Evidence')} | ${L('结论', 'Conclusion')} |`, '|---|---|---|---|---|');
      for (const row of quality.chain) {
        const cell = ids => (ids.length ? ids.join(', ') : L('**缺**', '**missing**'));
        lines.push(`| ${pick(row.question)} | ${cell(row.intro)} | ${cell(row.method)} | ${cell(row.evidence)} | ${cell(row.conclusion)} |`);
      }
      lines.push('');
    }
    return lines;
  }
  function download() {
    const title = (lang() === 'en' ? data.paper.title || data.paper.title_zh : data.paper.title_zh || data.paper.title) || 'paper';
    R.download('manuscript-check.md', [`# ${title}`, '', ...markdown()].join('\n'), 'text/markdown');
  }
  document.addEventListener('reader:export-markdown', event => event.detail.lines.push(...markdown()));

  /* ------------------------------------------------------------ panel */
  let progress = null;
  function refreshProgress() {
    if (!progress || !quality) return;
    const all = quality.rules.flatMap(r => r.issues.map((_, i) => `${r.rule}:${i}`));
    const fixed = all.filter(k => done[k]).length;
    progress.textContent = all.length ? L(`要改的 ${all.length} 处，已改 ${fixed} 处`, `${fixed} of ${all.length} issues fixed`) : '';
    const count = document.getElementById('quality-count');
    if (count) count.textContent = all.length - fixed > 0 ? String(all.length - fixed) : '';
  }

  function render() {
    const parts = [];
    if (quality) {
      const met = quality.rules.filter(r => r.status === 'pass').length;
      parts.push(node('div', { className: 'qc-summary' },
        node('p', { className: 'qc-verdict' }, bi(quality.verdict)),
        node('p', { className: 'study-lead' }, uiSpan(`五条里达到 ${met} 条。`, `${met} of 5 rules met.`), ' ', progress = node('span', { className: 'qc-progress' })),
        has(quality.scope) ? node('p', { className: 'qc-scope' }, uiSpan('审阅范围：', 'Scope: '), bi(quality.scope)) : null));
    } else {
      progress = null;
      parts.push(node('p', { className: 'reader-empty' }, uiSpan(
        '这篇还没有做质检。下面列出五条标准和脚本能数出来的指标；想要逐条结论，可以让生成阅读器的人补上，或在本地 Agent 版点「让 Agent 按五条审一遍」。',
        'No check has been written for this paper yet. The five rules and the automatic counts are below; ask whoever made the reader to add the review, or use the local Agent.')));
    }
    parts.push(scoreboard());
    const tools = node('div', { className: 'fav-toolbar' });
    const all = button('subtle-button agent-only', '让 Agent 按五条审一遍', 'Ask Agent to review all five');
    all.addEventListener('click', askAll);
    const save = button('subtle-button', '导出质检报告（Markdown）', 'Export report');
    save.addEventListener('click', download);
    tools.append(all, save);
    parts.push(tools, ...RULES.map(ruleCard));
    root.replaceChildren(...parts);
    refreshProgress();
  }

  document.addEventListener('reader:language', render);
  render();
})();
