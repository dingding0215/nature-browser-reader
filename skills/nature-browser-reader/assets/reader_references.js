/* Bibliography stays available offline. External links and Agent handoff require a click. */
(() => {
  'use strict';
  const R = window.NatureReader;
  const {node, L, data, sections} = R;
  const refs = data.references || {};
  const panel = document.getElementById('panel-refs');
  const markers = [...document.querySelectorAll('.ref-marker')];
  const inPaper = markers.filter(m => m.closest('[data-source-block]'));
  const blockOf = m => m?.closest('[data-source-block]')?.dataset.sourceBlock || m?.closest('[data-close-block]')?.dataset.closeBlock || '';
  const numbers = Object.keys(refs);
  let current = '', group = [], source = '', origin = null, search = '';
  let previous = 'overview', scroll = 0, restoreFocus = false;
  const scroller = () => document.querySelector(R.isSplit() ? '#guide' : '.guide-inner');
  const local = value => value ? L(value.zh || value.en, value.en || value.zh) || '' : '';
  const content = value => R.language() === 'bi' && value
    ? [...new Set([value.zh,value.en].filter(Boolean))].join('\n') : local(value);
  const title = ref => local(ref.title) || ref.raw || ref.doi || L('题名待核对','Title unavailable');
  const meta = ref => [ref.venue,(ref.volume || '')+(ref.issue ? '('+ref.issue+')' : ''),ref.pages || ref.article_number,ref.year].filter(Boolean).join(' · ');
  const people = ref => ref.authors.map(a => a.name).join(', ');
  const link = (url,text) => node('a',{href:url,target:'_blank',rel:'noopener noreferrer'},text,' ↗');
  const sourceLink = (id,text) => node('a',{href:'#source-' + id},text || R.sourceLabel(id));
  function button(text, action, cls = 'subtle-button') {
    const b = node('button',{type:'button',className:cls},text);
    b.addEventListener('click',action);
    return b;
  }
  function resetScroll() {
    scroller().scrollTop = 0;
    panel.focus({preventScroll:true});
  }
  function close() {
    R.selectTab(previous);
    scroller().scrollTop = scroll;
    if (!origin?.closest('[data-close-block]')) R.closeSheet();
    if (restoreFocus) R.setFocus(true);
    restoreFocus = false;
    const target = origin?.getClientRects().length ? origin : document.getElementById('tab-' + previous);
    target?.focus({preventScroll:true});
  }
  function open(marker, key) {
    origin = marker;
    group = marker ? marker.dataset.cites.split(' ') : [key];
    current = key || group[0];
    source = blockOf(marker);
    if (document.documentElement.classList.contains('focus-mode')) {
      restoreFocus = true;
      R.setFocus(false);
    }
    R.selectTab('refs');
    resetScroll();
  }
  function select(key) {
    current = key;
    render();
    resetScroll();
  }
  function contextId(ref) {
    return ref.citedBy.includes(source) ? source : ref.citedBy[0];
  }
  function contextText(id) {
    const block = sections.get(id);
    const part = block?.querySelector(R.language() === 'en' ? '.original' : '.translation');
    const source = part || block?.querySelector('.original');
    return source ? R.plainText(source).trim() : '';
  }
  function ask(ref,id) {
    const input = document.getElementById('agent-question');
    if (input.value.trim() && !confirm(L('用这篇文献的问题替换提问框里的草稿？','Replace the question draft with this reference?'))) return;
    const question = [
      L('这篇文献怎样支持引用处的说法？请用通俗的话解释，区分文献概述和本文的推断。资料不足时指出还要核对什么。',
        'How does this reference support the citing passage? Explain plainly, distinguish the summary from the citing paper’s inference, and flag what still needs checking.'),
      '[' + current + '] ' + title(ref),people(ref),meta(ref),ref.doi,local(ref.summary),local(ref.uses[id]),
    ].filter(Boolean).join('\n');
    if (!id) document.getElementById('agent-detach').click();
    R.askAbout(id ? {blockId:id,text:contextText(id)} : null);
    document.dispatchEvent(new CustomEvent('reader:prefill-question',{detail:{question}}));
  }
  function index() {
    const input = node('input',{type:'search',value:search,placeholder:L('搜编号、题名、作者或 DOI','Number, title, author or DOI')});
    input.setAttribute('aria-label',input.placeholder);
    const list = node('div',{className:'ref-index'});
    function filter() {
      search = input.value;
      const q = search.trim().toLowerCase().replace(/^\[(\d+)\]$/,'$1');
      list.replaceChildren();
      for (const k of numbers) {
        const ref = refs[k];
        if (q && (/^\d{1,3}$/.test(q) ? !k.startsWith(q) : !JSON.stringify(ref).toLowerCase().includes(q))) continue;
        const b = button('',() => {
          const marker = inPaper.find(m => m.dataset.cites.split(' ').includes(k) && blockOf(m) === ref.citedBy[0]);
          open(marker || null,k);
        },'ref-index-item');
        b.append(node('strong',{},'[' + k + '] ' + title(ref)),node('small',{},[people(ref),meta(ref)].filter(Boolean).join(' · ')));
        list.append(b);
      }
      if (!list.childElementCount) list.append(node('p',{},L('没有匹配的文献。','No matching references.')));
    }
    input.oninput = filter;
    filter();
    panel.append(node('h2',{},L('参考文献','References') + ' · ' + numbers.length));
    if (numbers.length) panel.append(window.CitationExport.controls('all'),input,list);
    else panel.append(node('p',{},L('这份阅读器没有附上编号书目。生成时加入论文的参考文献表，就能从正文编号查看出处。',
      'No numbered bibliography is available. Include the reference list when building this reader.')));
  }
  function resources(ref) {
    const box = node('div',{className:'ref-links'});
    const urls = new Set();
    function add(url,label) {
      if (!/^https?:\/\//i.test(url) || urls.has(url)) return;
      urls.add(url);
      const a = link(url,label);
      a.title = url;
      box.append(a);
    }
    if (ref.doi) add('https://doi.org/' + encodeURI(ref.doi).replace(/#/g,'%23').replace(/\?/g,'%3F'),L('论文原文 · DOI','Article · DOI'));
    for (const item of ref.links) add(item.url,local(item.label) || new URL(item.url).hostname);
    const query = ref.doi || ref.title.en || ref.title.zh || ref.raw;
    if (query) add('https://scholar.google.com/scholar?q=' + encodeURIComponent(query),L('学术搜索','Google Scholar'));
    if (ref.source) box.append(sourceLink(ref.source,L('文末书目','Bibliography entry')));
    return box;
  }
  function detail(ref) {
    if (group.length > 1) {
      const row = node('div',{className:'ref-group'},node('small',{},L('此处引用','Cited together')));
      for (const k of group) {
        const b = button('[' + k + ']',() => select(k));
        b.setAttribute('aria-pressed',String(current === k));
        row.append(b);
      }
      panel.append(row);
    }
    if (!ref) {
      panel.append(node('p',{},L('缺少对应的书目记录 ','Missing bibliography entry ') + '[' + current + ']'));
      return;
    }
    const id = contextId(ref);
    const why = content(ref.uses[id]);
    const number = '[' + current + ']';
    const question = why ? L('这里为什么引用 ' + number + '？','Why cite ' + number + ' here?')
      : L('文献 ' + number + ' 讲了什么？','What does ' + number + ' cover?');
    panel.append(node('div',{className:'ref-question'},question));
    const card = node('article',{className:'ref-answer'});
    const heading = node('h2',{},title(ref));
    if (R.language() === 'bi' && ref.title.en && ref.title.zh && ref.title.en !== ref.title.zh) {
      heading.append(node('span',{lang:'en'},ref.title.en));
    }
    card.append(node('div',{className:'ref-kicker'},'[' + current + ']  ' + meta(ref)),heading);
    if (ref.authors.length) {
      const names = ref.authors.slice(0,4).map(a => a.name).join(' · ');
      const more = ref.authors.length > 4 ? L(' 等 ' + ref.authors.length + ' 位作者',' and others (' + ref.authors.length + ')') : '';
      const byline = button(names + more + ' ↓',() => card.querySelector('.ref-authors').scrollIntoView({block:'center'}),'ref-byline');
      byline.title = L('查看作者与单位','Show authors and affiliations');
      card.append(byline);
    }
    if (why) card.append(node('p',{className:'ref-why'},why));
    const links = resources(ref);
    if (R.agentHosted) links.append(button(L('继续提问 →','Ask about this →'),() => ask(ref,contextId(ref)),'subtle-button ref-ask'));
    if (links.childElementCount) card.append(links);
    if (refs[current]) card.append(window.CitationExport.controls(current));
    card.append(node('h3',{},L('内容概述','Overview')),
      node('p',{},content(ref.summary) || L('暂缺可核实的摘要。可从下方书目信息或上方链接查阅原文。','No verified summary is available. Check the original publication for details.')));
    if (local(ref.basis)) card.append(node('small',{className:'ref-basis'},local(ref.basis)));
    card.append(node('h3',{},L('作者与单位','Authors and affiliations')));
    if (!ref.authors.length) card.append(node('p',{},L('尚未核实作者信息。','Author details are unavailable.')));
    const authors = node('ul',{className:'ref-authors'});
    for (const a of ref.authors) {
      const person = node('li',{},a.url ? link(a.url,a.name) : node('strong',{},a.name));
      if (local(a.affiliation)) person.append(node('small',{},local(a.affiliation)));
      authors.append(person);
    }
    card.append(authors);
    if (ref.doi) card.append(node('small',{className:'ref-doi'},'DOI  ' + ref.doi));
    if (ref.raw && local(ref.title)) card.append(node('details',{},node('summary',{},L('原始书目','Original citation')),node('p',{},ref.raw)));
    if (ref.citedBy.length) {
      const row = node('div',{className:'ref-back'});
      for (const block of ref.citedBy) {
        const a = sourceLink(block);
        a.addEventListener('click',() => { source = block; requestAnimationFrame(render); });
        row.append(a);
      }
      card.append(node('h3',{},L('本文引用位置','Cited in this paper')),row);
    }
    panel.append(card);
  }
  function render() {
    const back = current ? button(L('‹ 全部文献','‹ All references'),() => select('')) : node('span');
    const head = node('div',{className:'ref-head'},back,button(L('关闭','Close'),close,'subtle-button ref-close'));
    panel.replaceChildren(head);
    if (!current) index();
    else detail(refs[current]);
    for (const m of markers) {
      const active = !panel.hidden && !!current && m === origin;
      m.classList.toggle('ref-active',active);
      m.setAttribute('aria-expanded',String(active));
      m.title = L('查看参考文献 ','View reference ') + m.textContent;
    }
  }
  document.addEventListener('click',event => {
    const marker = event.target.closest('.ref-marker');
    if (marker && (event.detail === 0 || getSelection()?.isCollapsed !== false)) open(marker);
  });
  document.addEventListener('reader:panel',({detail:d}) => {
    if (d.target === 'refs') {
      if (d.previous !== 'refs') { previous = d.previous; scroll = d.scrolled; }
      render();
      scroller().scrollTop = 0;
    } else if (d.previous === 'refs') {
      if (d.target !== previous) restoreFocus = false;
      for (const m of markers) { m.classList.remove('ref-active'); m.setAttribute('aria-expanded','false'); }
    }
  });
  document.addEventListener('reader:language',render);
  matchMedia('(min-width: 900px)').addEventListener('change',event => {
    if (!event.matches && !panel.hidden) document.documentElement.classList.add('sheet-open');
  });
  document.getElementById('tab-refs').addEventListener('click',() => select(''));
  document.addEventListener('keydown',event => {
    if (event.key === 'Escape' && !panel.hidden && !document.querySelector('dialog[open]') &&
        !document.querySelector('#toc-drawer.open, #more-menu:not([hidden]), #searchbar:not([hidden])')) {
      event.preventDefault();
      event.stopPropagation();
      close();
    }
  },true);
  function fromHash() {
    const k = /^#ref-(\d+)$/.exec(location.hash)?.[1];
    if (!k || !refs[k]) return;
    const m = inPaper.find(el => el.dataset.cites.split(' ').includes(k) && el.getClientRects().length);
    if (m) R.goTo(blockOf(m),{updateAddress:false});
    open(m || null,k);
  }
  render();
  window.addEventListener('hashchange',fromHash);
  if (location.hash.startsWith('#ref-')) requestAnimationFrame(fromHash);
})();
