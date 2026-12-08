/* Shared by the standalone reader and shelf. No requests are made to build the gallery. */
(() => {
  'use strict';
  const reader = window.NatureReader;
  const L = reader?.L || (zh => zh);
  const $ = (s, p = document) => p.querySelector(s);
  const all = (s, p = document) => [...p.querySelectorAll(s)];
  const launch = $('#figure-library-open');
  const browse = $('#paper-figures-open');
  const kinds = {figure:['论文原图','Original figure'], chart:['数据重绘','Redrawn chart'], table:['原表文字','Table text']};
  const types = {
    column:['柱状图','Column chart'], bar:['条形图','Bar chart'], stacked:['堆叠图','Stacked chart'],
    line:['折线图','Line chart'], scatter:['散点图','Scatter plot'], heat:['热图','Heatmap'],
    distribution:['分布图','Distribution'], diagram:['机制示意图','Schematic'], flow:['流程图','Flowchart'],
    timeline:['时间线','Timeline'], map:['地图','Map'], multi:['多面板图','Multi-panel'], table:['表格','Table'],
  };
  const strengths = {
    color:['配色','Color'], layout:['多图排版','Panel layout'], annotation:['标注','Annotations'],
    contrast:['对比方式','Comparison'], encoding:['数据表达','Encoding'], narrative:['叙事顺序','Sequence'],
    detail:['局部放大','Insets'], uncertainty:['不确定性','Uncertainty'], legend:['图例','Legend'],
  };
  const name = (dict, key) => Object.hasOwn(dict, key) ? L(...dict[key]) : key;
  const category = k => k ? name(types, k) : L('未分类','Unfiled');
  const tag = k => name(strengths, k);
  const lang = pair => L(pair.zh || pair.en, pair.en || pair.zh) || '';
  const both = pair => reader?.language() === 'bi' ? [...new Set([pair.zh,pair.en].filter(Boolean))].join('\n') : lang(pair);
  const paperName = f => lang({zh:f.paper.title_zh, en:f.paper.title});
  const keyFor = f => f.paperKey + ':' + f.id;
  const uniq = values => [...new Set(values.filter(Boolean))];
  const split = value => uniq(value.split(/[,，、;；\n]/).map(x => x.trim()));
  const node = (type, cls, ...children) => {
    const el = document.createElement(type);
    if (cls) el.className = cls;
    el.append(...children);
    return el;
  };
  function button(label, fn, cls = '') {
    const b = node('button', cls, label);
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  }
  function icon(type) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 24 24');
    svg.setAttribute('aria-hidden','true');
    const path = document.createElementNS(svg.namespaceURI,'path');
    path.setAttribute('d',type === 'grid' ? 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z' : 'M5 21V4a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v17l-7-5z');
    svg.append(path);
    svg.classList.add('fg-icon');
    return svg;
  }
  function dialog(id) {
    const d = node('dialog','fg-dialog');
    d.id = id;
    document.body.append(d);
    return d;
  }
  const gallery = dialog('figure-library'), editor = dialog('figure-detail');
  const local = new Map((reader?.data.gallery || []).map(f => {
    const entry = {...f, paperKey:reader.data.paperKey, paper:reader.data.paper, tags:[], note:''};
    return [keyFor(entry), entry];
  }));
  let saved = new Map(), paths = new Map(), mode = 'saved', storageError = '';
  const sourceBooks = new Map(all('.book[data-key]').map(b => [b.dataset.key,b.href]));
  if (reader) sourceBooks.set(reader.data.paperKey, location.href.split('#')[0]);

  // Read only metadata to filter the grid. Fetch full pictures as cards scroll into view.
  let opening;
  function db() {
    if (!opening) opening = new Promise((resolve,reject) => {
      const req = indexedDB.open('nature-browser-reader-figures',1);
      req.onupgradeneeded = () => {
        for (const n of ['items','pictures','paths']) req.result.createObjectStore(n);
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    return opening;
  }
  async function transaction(names,write,work) {
    const conn = await db();
    return new Promise((resolve,reject) => {
      const tx = conn.transaction(names,write ? 'readwrite' : 'readonly');
      tx.onabort = () => reject(tx.error);
      const result = work(n => tx.objectStore(n));
      tx.oncomplete = () => resolve(result);
    });
  }
  async function load() {
    try {
      const requests = await transaction(['items','paths'],false,s => [s('items').getAll(),s('paths').getAll()]);
      saved = new Map(requests[0].result.sort((a,b) => b.time-a.time).map(f => [keyFor(f),f]));
      paths = new Map(requests[1].result);
      storageError = '';
    } catch {
      storageError = L('浏览器无法读取图表收藏。请允许此页面保存本地数据。','Allow this page to store local data to use the collection.');
    }
    labels();
    if (gallery.open) refresh();
  }
  const changes = typeof BroadcastChannel === 'function' ? new BroadcastChannel('nature-reader-figures') : null;
  if (changes) changes.onmessage = load;
  window.addEventListener('pageshow',e => { if (e.persisted) load(); });

  // A backup is untrusted. Rebuild only the small vocabulary used by render_chart.
  // Never insert imported HTML, CSS, links, scripts or external image URLs.
  const elements = new Set('div span ul li p details summary table caption thead tbody tr th td svg line rect text title'.split(' '));
  const classes = new Set('chart chart-column chart-bar chart-stacked grid axis missing bar chart-legend swatch chart-unit plot-track plot-bar plot-value plot-row plot-label stack-row stack-head stack-n stack-bar seg stack-legend pct chart-data table-wrap'.split(' '));
  function pack(el) {
    if (el.nodeType === 3) return el.data;
    return [el.localName,Object.fromEntries([...el.attributes].map(a => [a.name,a.value])),[...el.childNodes].map(pack)];
  }
  function unpack(tree,svg=false,depth=0) {
    if (typeof tree === 'string') return document.createTextNode(tree);
    if (!Array.isArray(tree) || !elements.has(tree[0]) || depth > 20 || !Array.isArray(tree[2])) throw Error('chart');
    const [type,attrs,children] = tree;
    svg = svg || type === 'svg';
    const el = svg ? document.createElementNS('http://www.w3.org/2000/svg',type) : document.createElement(type);
    for (const [a,v] of Object.entries(attrs)) {
      if (typeof v !== 'string') throw Error('attribute');
      if (a === 'class') el.setAttribute(a,v.split(' ').filter(c => classes.has(c)).join(' '));
      else if (a === 'style') {
        for (const part of v.split(';')) {
          if (/^(?:(?:fill|background):var\(--s\d{1,2}\)|width:\d+(?:\.\d+)?%)$/.test(part)) {
            const [k,val] = part.split(':');
            el.style.setProperty(k,val);
          }
        }
      } else if (/^(?:data-ui|title|aria-label|scope|text-anchor)$/.test(a) ||
        (/^(?:x|y|x1|x2|y1|y2|width|height|rx|viewBox)$/.test(a) && /^[\d. e+\-]+$/.test(v)) ||
        (a === 'transform' && /^rotate\([\d. \-]+\)$/.test(v))) el.setAttribute(a,v);
    }
    for (const child of children) el.append(unpack(child,svg,depth+1));
    return el;
  }
  async function picture(f) {
    if (local.has(keyFor(f))) {
      if (f.kind === 'figure') return document.getElementById('figimg-' + f.id.slice(7)).src;
      if (f.kind === 'chart') return pack($('[data-plot="' + f.id + '"]'));
      return null;
    }
    return (await transaction(['pictures'],false,s => s('pictures').get(keyFor(f)))).result;
  }
  function visual(f,media) {
    if (f.kind === 'table') return node('div','fg-table',both(f.caption));
    if (f.kind === 'chart') return unpack(media);
    if (typeof media !== 'string' || !/^data:image\/(?:png|jpeg|webp|gif|svg\+xml);base64,[a-zA-Z0-9+/]+=*$/.test(media)) throw Error('image');
    const img = node('img');
    img.alt = lang(f.title);
    img.src = media;
    return img;
  }
  function current(f) {
    const old = saved.get(keyFor(f)), fresh = local.get(keyFor(f));
    return old && fresh ? {...fresh,category:old.category,tags:old.tags,note:old.note,time:old.time} : fresh || old || f;
  }
  const actions = [];
  function attach(host,f) {
    const b = button('',() => edit(current(f)),'fg-save');
    const row = node('div','fg-row',node('small','fg-origin',name(kinds,f.kind)),b);
    host.append(row);
    actions.push({row,b,f});
  }
  if (reader) {
    for (const f of local.values()) {
      for (const host of all('[data-collect="' + f.id + '"]')) attach(host,f);
      const source = f.kind === 'figure' ? document.getElementById(f.id) :
        f.kind === 'table' ? reader.sections.get(f.refs[0]) : null;
      if (source) attach(source,f);
    }
    const light = $('#lightbox');
    const holder = node('div','fg-light');
    $('.dialog-head',light).insertBefore(holder,$('[data-close-dialog]',light));
    new MutationObserver(() => {
      if (!light.open) return;
      const f = local.get(reader.data.paperKey + ':figure-' + $('#lightbox-title').textContent);
      holder.replaceChildren();
      if (f) holder.append(button(saved.has(keyFor(f)) ? L('编辑收藏','Edit saved') : L('收藏图表','Save figure'),() => edit(current(f))));
    }).observe(light,{attributes:true,attributeFilter:['open']});
  }
  function labels() {
    launch.replaceChildren(icon('save'),L('图表收藏','Saved figures') + ' · ' + saved.size);
    if (browse) browse.replaceChildren(icon('grid'),L('本文图集','Browse figures') + ' · ' + local.size);
    for (const {row,b,f} of actions) {
      const has = saved.has(keyFor(f));
      row.firstChild.textContent = name(kinds,f.kind);
      b.classList.toggle('fg-saved',has);
      b.replaceChildren(icon('save'),has ? L('已收藏 · 编辑','Saved · Edit') : L('收藏图表','Save figure'));
    }
  }
  document.addEventListener('reader:language',labels);
  function heading(d,title) {
    d.setAttribute('aria-label',title);
    return node('div','fg-head',node('h2','',title),button(L('关闭','Close'),() => d.close(),'fg-close'));
  }
  const query = node('input'), filter = node('select'), byTag = node('select'), byKind = node('select');
  const grid = node('div','fg-grid'), status = node('div','fg-status'), summary = node('div','fg-summary');
  const switches = node('div','fg-switch');
  status.setAttribute('role','status');
  query.type = 'search';
  function selectOptions(el,title,values,display) {
    const previous = el.value;
    el.setAttribute('aria-label',title);
    el.replaceChildren(new Option(title,''),...values.map(v => new Option(display(v),v)));
    el.value = values.includes(previous) ? previous : '';
  }
  function items() { return [...(mode === 'paper' ? local : saved).values()].map(current); }
  function refresh() {
    const list = items();
    switches.replaceChildren();
    for (const [id,title] of [['paper',L('本文图集','This paper')],['saved',L('我的收藏','My collection')]]) {
      if (!reader && id === 'paper') continue;
      const b = button(title + ' · ' + (id === 'paper' ? local.size : saved.size),() => {
        mode = id;
        query.value = filter.value = byTag.value = byKind.value = '';
        refresh();
      });
      b.setAttribute('aria-pressed',String(mode === id));
      switches.append(b);
    }
    selectOptions(filter,L('全部分类','All categories'),uniq(list.map(f => f.category || '*')),k => category(k === '*' ? '' : k));
    selectOptions(byTag,L('全部亮点','All tags'),uniq(list.flatMap(f => f.tags)),tag);
    selectOptions(byKind,L('全部来源','All origins'),uniq(list.map(f => f.kind)),k => name(kinds,k));
    paint();
  }
  const lazy = new IntersectionObserver(entries => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      const el = e.target;
      lazy.unobserve(el);
      const f = el.item;
      picture(f).then(m => el.replaceChildren(visual(f,m))).catch(() => { el.textContent = L('预览不可用','Preview unavailable'); });
    }
  },{rootMargin:'300px'});
  function paint() {
    lazy.disconnect();
    grid.replaceChildren();
    const q = query.value.trim().toLowerCase();
    const list = items().filter(f => (!filter.value || (f.category || '*') === filter.value) &&
      (!byTag.value || f.tags.includes(byTag.value)) && (!byKind.value || f.kind === byKind.value) &&
      JSON.stringify([f.title,f.paper,f.id,f.refs,f.caption,f.design,category(f.category),f.tags.map(tag),f.note]).toLowerCase().includes(q));
    const n = new Set(list.map(f => f.paperKey)).size;
    summary.textContent = L(n + ' 篇论文 · ' + list.length + ' 项',list.length + ' items · ' + n + ' papers');
    if (!list.length) {
      const hint = items().length ? L('没有匹配的图表，换个关键词或筛选条件试试。','Try another search or filter.') :
        mode === 'paper' ? L('这篇论文还没有可浏览的图表。','No figures in this paper.') :
          L('还没有收藏。读论文时点图下方的「收藏图表」，就能在这里看到它。','Choose Save figure under a figure in a paper to add it here.');
      grid.append(node('p','fg-empty',hint));
    }
    for (const f of list) {
      const preview = node('div','fg-thumb');
      preview.item = f;
      preview.setAttribute('aria-hidden','true');
      preview.inert = true;
      const open = button(lang(f.title),() => edit(f),'fg-title');
      const badges = node('div','fg-badges',node('span','fg-kind',name(kinds,f.kind)),node('span','',category(f.category)));
      const has = saved.has(keyFor(f));
      badges.append(node('span',has ? 'fg-mark' : 'fg-invite',icon('save'),has ? L('已收藏','Saved') : L('收藏','Save')));
      const meta = node('div','fg-meta',paperName(f) + (f.page ? ' · p. ' + f.page : ''));
      const card = node('article','fg-card',preview,node('div','fg-info',badges,open,meta));
      const text = f.note || lang(f.design);
      if (text) $('.fg-info',card).append(node('p','fg-blurb',text));
      if (f.tags.length) $('.fg-info',card).append(node('div','fg-tags',...f.tags.map(t => node('span','',tag(t)))));
      grid.append(card);
      lazy.observe(preview);
    }
  }
  query.oninput = filter.onchange = byTag.onchange = byKind.onchange = paint;
  function show(which) {
    mode = which;
    query.value = filter.value = byTag.value = byKind.value = '';
    query.placeholder = L('搜论文、图注、标签或心得','Search papers, captions, tags or notes');
    query.setAttribute('aria-label',query.placeholder);
    const input = node('input');
    input.type = 'file'; input.accept = '.json,application/json'; input.hidden = true;
    input.onchange = () => { if (input.files[0]) restore(input.files[0]); input.value = ''; };
    const tools = node('div','fg-transfer',button(L('备份收藏','Export collection'),backup),button(L('导入收藏','Import collection'),() => input.click()),input);
    const hint = L('收藏保存在当前浏览器。换设备、换端口或清理浏览器前，请备份。','Saved in this browser. Export before switching devices, changing ports or clearing site data.');
    status.textContent = storageError;
    gallery.replaceChildren(heading(gallery,L('图表收藏库','Figure library')),
      node('div','fg-line',switches,tools),node('div','fg-filters',query,filter,byTag,byKind),
      node('div','fg-line',summary,node('small','',hint)),status,grid);
    refresh();
    gallery.showModal();
    gallery.scrollTop = 0;
    load().then(() => { if (storageError) status.textContent = storageError; });
  }
  launch.onclick = () => show('saved');
  if (browse) browse.onclick = () => show('paper');

  function sourceLinks(f) {
    const row = node('div','fg-links');
    const here = reader?.data.paperKey === f.paperKey;
    // A single-paper Agent server can host a different paper at the same URL later.
    const url = sourceBooks.get(f.paperKey) || (!reader?.agentHosted && paths.get(f.paperKey));
    if (url) {
      for (const ref of f.refs.length ? f.refs : ['']) {
        const a = node('a','',L('回到原文','Source') + ' ' + ref);
        const hash = ref ? '#source-' + ref : '';
        a.href = here && ref ? hash : url + hash;
        a.onclick = () => { editor.close(); gallery.close(); $('#lightbox')?.close(); };
        row.append(a);
      }
    } else row.append(node('small','',L('用书架打开对应论文后即可定位原文。','Open this paper from your shelf to reconnect the source.')));
    if (/^10\.\d{4,9}\/\S+$/.test(f.paper.doi)) {
      const link = node('a','','DOI ↗');
      link.href = 'https://doi.org/' + encodeURI(f.paper.doi).replace(/#/g,'%23');
      link.target = '_blank'; link.rel = 'noopener noreferrer';
      row.append(link);
    }
    return row;
  }
  const normalize = (dict,value) => Object.keys(dict).find(k => k === value || dict[k].includes(value)) || value;
  function edit(f) {
    const key = keyFor(f), exists = saved.has(key);
    const message = node('div','fg-status',storageError);
    message.setAttribute('role','status');
    const frame = node('div','fg-art');
    const media = picture(f);
    media.then(m => frame.append(visual(f,m))).catch(() => { message.textContent = L('这张图暂时无法显示。','Cannot display this figure.'); });
    const zoom = button(L('放大查看','Enlarge'),() => {
      const big = frame.classList.toggle('fg-zoom');
      zoom.textContent = big ? L('适应宽度','Fit width') : L('放大查看','Enlarge');
    });
    const refs = [f.paper.venue,f.paper.year,f.page && 'p. ' + f.page,f.kind === 'figure' && f.id.slice(7)].filter(Boolean).join(' · ');
    const left = node('div','fg-view',node('div','fg-line',node('strong','fg-origin',name(kinds,f.kind)),zoom),
      frame,node('h3','',both(f.title)),node('div','fg-meta',paperName(f)),node('div','fg-meta',refs),sourceLinks(f));
    if (f.kind !== 'table' && both(f.caption)) left.append(node('p','fg-caption',both(f.caption)));
    if (both(f.design)) left.append(node('div','fg-design',node('strong','',L('这张图怎么画','Design notes')),node('p','',both(f.design))));
    const type = node('select'), custom = node('input'), extra = node('input'), note = node('textarea');
    type.id = 'fg-type';
    const known = uniq([f.category,...Object.keys(types),...[...saved.values()].map(x => x.category)]);
    type.append(new Option(category(''),''),...known.map(k => new Option(category(k),k)),new Option(L('＋ 新建分类','+ New category'),''));
    type.value = f.category;
    custom.id = 'fg-custom'; custom.hidden = true;
    custom.placeholder = L('输入分类名称，如森林图','Category name, e.g. Forest plot');
    custom.setAttribute('aria-label',custom.placeholder);
    type.onchange = () => {
      custom.hidden = type.selectedIndex !== type.options.length - 1;
      custom.required = !custom.hidden;
      if (!custom.hidden) custom.focus();
    };
    const chips = node('div','fg-chips');
    const selected = new Set(f.tags.filter(k => Object.hasOwn(strengths,k)));
    for (const k of Object.keys(strengths)) {
      const b = button(tag(k),() => {
        if (selected.has(k)) selected.delete(k); else selected.add(k);
        b.setAttribute('aria-pressed',String(selected.has(k)));
      });
      b.setAttribute('aria-pressed',String(selected.has(k)));
      chips.append(b);
    }
    extra.id = 'fg-extra';
    extra.placeholder = L('如 色盲友好，双栏通图','e.g. colorblind-friendly, two-column');
    extra.value = f.tags.filter(k => !selected.has(k)).join('，');
    note.id = 'fg-note'; note.rows = 4; note.value = f.note;
    note.placeholder = L('哪一处值得学？下次画什么图时可以用？','What works here? Where could you use it?');
    const submit = node('button','fg-primary',exists ? L('保存修改','Save changes') : L('加入收藏','Save figure'));
    submit.type = 'submit';
    const foot = node('div','fg-foot');
    const fail = () => { message.textContent = L('保存失败。请检查浏览器的存储权限和剩余空间。','Could not save. Check site permissions and free space.'); };
    if (exists) foot.append(button(L('移出收藏','Remove'),async () => {
      if (!confirm(L('移出这张图并删除它的收藏心得？论文原文会保留。','Remove this saved figure and its note? The paper will be kept.'))) return;
      try {
        await transaction(['items','pictures'],true,s => { s('items').delete(key); s('pictures').delete(key); });
        libraryChange(f);
        await changed(L('已移出收藏','Removed'));
      } catch { fail(); }
    },'fg-remove'));
    foot.append(submit);
    const form = node('form','fg-form',node('label','',L('图表分类','Category'),type),custom,
      node('div','',node('strong','',L('值得借鉴的地方 · 可多选','What works · select any')),chips),
      node('label','',L('自定义标签 · 用逗号分隔','Custom tags · comma separated'),extra),
      node('label','',L('我的绘图心得','My design notes'),note),message,foot);
    form.onsubmit = async event => {
      event.preventDefault();
      submit.disabled = true;
      try {
        const chosen = custom.hidden ? type.value : normalize(types,custom.value.trim());
        const entry = {...f,category:chosen,tags:uniq([...selected,...split(extra.value).map(t => normalize(strengths,t))]),note:note.value.trim(),time:Date.now()};
        const image = await media;
        await transaction(['items','pictures'],true,s => { s('items').put(entry,key); s('pictures').put(image,key); });
        libraryChange(entry);
        await changed(L('已保存到图表收藏库','Saved to the figure library'));
      } catch { fail(); submit.disabled = false; }
    };
    editor.replaceChildren(heading(editor,exists ? L('编辑图表收藏','Edit saved figure') : L('收藏图表','Save figure')),node('div','fg-split',left,form));
    editor.showModal();
    editor.scrollTop = 0;
  }
  async function changed(text) {
    editor.close();
    if ($('#lightbox')?.open) $('#lightbox').close();
    await load();
    changes?.postMessage('changed');
    if (gallery.open) status.textContent = text;
    else reader?.showToast(text);
  }

  // Export portable content only. File locations stay on the current device.
  async function backup() {
    try {
      const [a,b] = await transaction(['items','pictures'],false,s => [s('items').getAll(),s('pictures').getAll()]);
      if (!a.result.length) { status.textContent = L('还没有可以备份的收藏。','No saved figures to export.'); return; }
      const items = a.result.map((entry,i) => ({entry,media:b.result[i]}));
      const blob = new Blob([JSON.stringify({format:'nature-figure-library',version:1,items})],{type:'application/json'});
      const aTag = node('a');
      aTag.download = 'nature-figures-' + new Date().toISOString().slice(0,10) + '.json';
      aTag.href = URL.createObjectURL(blob);
      aTag.click();
      setTimeout(() => URL.revokeObjectURL(aTag.href),30000);
      status.textContent = L('已生成备份，包含图表和个人心得。','Backup includes figures and your notes.');
    } catch { status.textContent = L('备份失败，请检查浏览器存储。','Export failed. Check browser storage.'); }
  }
  function validate({entry:f,media}) {
    const text = v => typeof v === 'string';
    const pair = v => v && ['zh','en'].every(k => v[k] === undefined || text(v[k]));
    if (!f || !/^[a-f0-9]{64}$/.test(f.paperKey) || !Object.hasOwn(kinds,f.kind) ||
        !text(f.id) || !f.id.startsWith(f.kind + '-') || !/^[\w-]+$/.test(f.id) ||
        ![f.title,f.caption,f.design].every(pair) || ![f.category,f.note,f.page].every(text) ||
        !Array.isArray(f.tags) || !f.tags.every(text) || !Array.isArray(f.refs) ||
        !f.refs.every(x => text(x) && /^[A-Za-z][\w-]*$/.test(x)) || !Number.isFinite(f.time) ||
        !f.paper || !['title','title_zh','venue','year','doi'].every(k => text(f.paper[k]) || (k === 'year' && Number.isFinite(f.paper[k])))) throw Error('record');
    visual(f,media);
    return {entry:f,media};
  }
  async function restore(file) {
    try {
      const data = JSON.parse(await file.text());
      if (data.format !== 'nature-figure-library' || data.version !== 1 || !Array.isArray(data.items)) throw Error('format');
      const items = data.items.map(validate);
      let added = 0;
      await transaction(['items','pictures'],true,s => {
        const known = new Set();
        for (const {entry,media} of items) {
          const key = keyFor(entry);
          if (known.has(key)) continue;
          known.add(key);
          const req = s('items').getKey(key);
          req.onsuccess = () => {
            if (req.result !== undefined) return;
            s('items').add(entry,key);
            s('pictures').add(media,key);
            added++;
          };
        }
      });
      mode = 'saved';
      query.value = filter.value = byTag.value = byKind.value = '';
      await load();
      changes?.postMessage('changed');
      const skipped = items.length - added;
      document.dispatchEvent(new CustomEvent('reader:figures-imported'));
      status.textContent = L('导入 ' + added + ' 项，保留已有收藏，跳过重复 ' + skipped + ' 项。','Imported ' + added + '. Kept existing entries and skipped ' + skipped + ' duplicates.');
    } catch { status.textContent = L('导入失败。请检查图表备份文件和浏览器剩余空间。','Import failed. Check the backup and remaining storage.'); }
  }
  function openFromLink() {
    if (gallery.open || editor.open) return;
    if (location.hash === '#figure-library') show('saved');
    if (reader && location.hash === '#paper-figures') { reader.selectTab('visuals'); show('paper'); }
  }
  window.addEventListener('hashchange',openFromLink);
  gallery.addEventListener('close',() => {
    lazy.disconnect();
    grid.replaceChildren();
    if (['#paper-figures','#figure-library'].includes(location.hash)) {
      try { history.replaceState(null,'',location.href.split('#')[0]); } catch { /* local file */ }
    }
  });
  editor.addEventListener('close',() => { if (!editor.open) editor.replaceChildren(); });
  async function start() {
    labels();
    try {
      await transaction(['paths'],true,s => { for (const [key,url] of sourceBooks) s('paths').put([key,url],key); });
    } catch { /* load reports unavailable storage */ }
    await load();
    openFromLink();
  }
  function libraryChange(entry) {
    document.dispatchEvent(new CustomEvent('reader:figure-saved',{detail:{entry}}));
  }
  if (reader) window.ReaderFigures = {
    category, tag, validate, visual,
    async list() { return (await transaction(['items'],false,s=>s('items').getAll())).result; },
    async media(f) { return (await transaction(['pictures'],false,s=>s('pictures').get(keyFor(f)))).result; },
    async merge(items) {
      if (!items.length) return;
      items.forEach(validate);
      await transaction(['items','pictures'],true,s=>{
        for (const {entry,media} of items) {
          const key=keyFor(entry), req=s('items').getKey(key);
          req.onsuccess=()=>{ if(req.result===undefined) { s('items').put(entry,key); s('pictures').put(media,key); } };
        }
      });
      await load();
      changes?.postMessage('changed');
    }
  };
  start();
})();
