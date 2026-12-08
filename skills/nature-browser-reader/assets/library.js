(() => {
  'use strict';
  const R=window.NatureReader, F=window.ReaderFigures, W=window.ReaderWriting;
  const {data,store,L}=R, current=data.paperKey, prefix='nature-browser-reader:';
  const session=document.querySelector('meta[name="reader-agent-session"]').content;
  const hosted=!!session && !!document.querySelector('meta[name="reader-library"]');
  const launch=document.getElementById('library-open');
  const el=(tag,cls='',text='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=text;return e};
  const button=(name,fn)=>{const b=el('button','subtle-button',name);b.type='button';b.onclick=fn;return b};
  const keyOk=k=>typeof k==='string' && /^[a-f0-9]{64}$/.test(k);
  const idOf=o=>[o.paperKey,o.kind,o.id].join(':');
  const record=(paperKey,kind,value)=>({paperKey,kind,id:value.id,value});
  const pick=x=>x && (L(x.zh,x.en)||x.zh||x.en)||'';
  const compact=values=>[...new Set(values.filter(v=>typeof v==='string' && v.trim()))];
  const info=p=>[p.title_zh,p.title,p.venue,String(p.year||''),p.doi,...(Array.isArray(p.authors)?p.authors:[])];
  const paperTitle=(p,k)=>pick({zh:p.title_zh,en:p.title})||k.slice(0,12);
  const catalogKey=prefix+'library-papers';
  const localInfo=()=>store.get(catalogKey,{});
  const metadata={};
  for(const k of ['title','title_zh','authors','venue','year','doi'])metadata[k]=data.paper[k];
  store.set(catalogKey,{...localInfo(),[current]:metadata});
  const dialog=el('dialog');dialog.id='library-dialog';dialog.setAttribute('aria-labelledby','library-title');
  const head=el('div','dialog-head'),title=el('strong');title.id='library-title';
  const close=button('✕',()=>dialog.close());close.setAttribute('aria-label','关闭 / Close');head.append(title,close);
  const body=el('div','lib-body'), filters=el('div','lib-filters'), q=el('input'), paper=el('select'), kind=el('select'), tag=el('select'), group=el('select');
  q.type='search';q.id='library-query';paper.id='library-paper';kind.id='library-kind';tag.id='library-tag';group.id='library-group';
  filters.append(q,paper,kind,tag,group);
  const hint=el('p','lib-meta'),status=el('p','lib-meta'),total=el('p','lib-count'),grid=el('div'),tools=el('div','lib-actions');
  status.setAttribute('role','status');grid.id='library-results';
  body.append(filters,hint,tools,status,total,grid);dialog.append(head,body);document.body.append(dialog);
  const file=el('input');file.type='file';file.accept='.json';file.hidden=true;
  const labels=()=>({paper:L('文献','Papers'),savedPaper:L('收藏全文','Saved papers'),figure:L('收藏图表','Figures'),writing:L('收藏写法','Writing'),note:L('笔记','Notes'),review:L('审稿意见','Reviews'),highlight:L('划线','Highlights')});
  let state={papers:[],items:[]}, queue=Promise.resolve(), failed=false;
  async function api(data){
    const body=JSON.stringify(data);
    const response=await fetch('/api/library',{method:'POST',headers:{'Content-Type':'application/json','X-Reader-Session':session},body,keepalive:data.action==='edit' && body.length<12000});
    if(!response.ok)throw Error('library');
    return response.json();
  }
  function error(message){
    failed=true;launch.dataset.error='1';status.className='lib-meta lib-error';
    status.textContent=message||L('文献库同步失败。请检查本机服务或存储权限，保留浏览器备份后重试。','Library sync failed. Check local service and storage. Keep a browser backup and retry.');
    launch.title=status.textContent;
    if(!dialog.open)R.showToast(status.textContent);
  }
  function enqueue(job){
    queue=queue.then(job).catch(()=>error());
    return queue;
  }
  // Persist identities only. A later visit can finish a write interrupted by closing the tab.
  const pendingKey=o=>prefix+'pending:'+idOf(o);
  let restoring=false;
  function track(changes){
    for(const o of changes)store.set(pendingKey(o),{paperKey:o.paperKey,kind:o.kind,id:o.id,stamp:crypto.randomUUID()});
    enqueue(flush);
  }
  async function flush(){
    const pending=Object.keys(localStorage).filter(k=>k.startsWith(prefix+'pending:')).map(k=>store.get(k,null)).filter(Boolean);
    if(!pending.length)return;
    const local=await browserItems(), index=new Map(local.items.map(o=>[idOf(o),o]));
    for(const p of pending){
      const o=index.get(idOf(p))||{paperKey:p.paperKey,kind:p.kind,id:p.id,value:null};
      if(o.kind==='figure' && o.value)o.media=await F.media(o.value);
      if(store.get(pendingKey(p),null)?.stamp!==p.stamp)continue;
      await api({action:'edit',items:[o]});
      if(store.get(pendingKey(p),null)?.stamp===p.stamp)localStorage.removeItem(pendingKey(p));
    }
  }
  async function browserItems(){
    const items=[],papers=localInfo();
    for(let i=0;i<localStorage.length;i++){
      const key=localStorage.key(i),m=/^nature-browser-reader:([a-f0-9]{64}):(notes|highlights|library-tags)$/.exec(key);
      if(!m)continue;
      const [,k,name]=m;
      if(name==='library-tags')items.push(record(k,'tags',{id:'tags',tags:store.get(key,[])}));
      else for(const v of store.get(key,[]))items.push(record(k,name==='notes'?'note':'highlight',v));
    }
    for(const v of store.get(prefix+'favorites',[]).filter(W.validFav))items.push(record(v.paperKey,'writing',v));
    for(const v of await F.list()){
      papers[v.paperKey] ||= v.paper;
      items.push(record(v.paperKey,'figure',v));
    }
    for(const o of items)papers[o.paperKey] ||= {title:o.value.paperTitle||''};
    return {papers:Object.entries(papers).filter(([k])=>keyOk(k)).map(([paperKey,paper])=>({paperKey,paper})),items};
  }
  const getMedia=async o=>hosted?(await api({action:'media',paperKey:o.paperKey,id:o.id,kind:o.kind})).media:await F.media(o.value);
  function valid(o){
    if(!o || !keyOk(o.paperKey) || !o.value || o.id!==o.value.id)return false;
    const v=o.value;
    if(o.kind==='note')return !!R.libraryNotes.validate([v]).length;
    if(o.kind==='highlight')return R.libraryNotes.validHighlight(v);
    if(o.kind==='writing')return W.validFav(v)&&v.paperKey===o.paperKey;
    if(o.kind==='figure')return v.paperKey===o.paperKey && Array.isArray(v.tags) && Array.isArray(v.refs);
    return o.kind==='tags' && o.id==='tags' && Array.isArray(v.tags) && v.tags.every(x=>typeof x==='string');
  }
  async function pushNew(local,known){
    const fresh=local.items.filter(o=>!known.has(idOf(o))&&valid(o));
    const plain=fresh.filter(o=>o.kind!=='figure');
    await api({action:'merge',papers:local.papers,items:[]});
    for(let i=0;i<plain.length;i+=50)await api({action:'merge',items:plain.slice(i,i+50)});
    for(const o of fresh.filter(o=>o.kind==='figure')){
      const media=Object.hasOwn(o,'media')?o.media:await F.media(o.value);
      F.validate({entry:o.value,media});
      await api({action:'merge',items:[{...o,media}]});
    }
  }
  // Hydrate missing records for this paper only. Never clear local drafts or
  // replace an existing note during startup or import.
  async function restoreHere(local,remote){
    const known=new Set(local.items.map(idOf));
    const added=remote.items.filter(o=>o.paperKey===current && o.value && !known.has(idOf(o)) && valid(o));
    const values=k=>added.filter(o=>o.kind===k).map(o=>o.value);
    restoring=true;
    try{R.libraryNotes.merge(values('note'),values('highlight'));
      W.merge(values('writing'));
    }finally{restoring=false}
    for(const o of added.filter(o=>o.kind==='figure'))await F.merge([{entry:o.value,media:await getMedia(o)}]);
  }
  async function sync(){
    if(hosted)await flush();
    const local=await browserItems();
    if(hosted){
      let remote=await api({action:'list'});
      await pushNew(local,new Set(remote.items.map(idOf)));
      remote=await api({action:'list'});
      await restoreHere(local,remote);
      state=remote;
    }else state=local;
    if(failed){failed=false;delete launch.dataset.error;launch.title='';status.className='lib-meta';status.textContent=L('已刷新文献库。','Library refreshed.')}
    if(dialog.open)refresh();
  }
  document.addEventListener('reader:saved',({detail:{key,previous,value}})=>{
    if(!hosted || restoring || !Array.isArray(previous) || !Array.isArray(value))return;
    const type=key===prefix+'favorites'?'writing':key.endsWith(':notes')?'note':'highlight';
    const index=list=>new Map(list.map(v=>record(type==='writing'?v.paperKey:current,type,v)).map(o=>[idOf(o),o]));
    const before=index(previous),after=index(value),changes=[];
    for(const [id,o] of after)if(JSON.stringify(o)!==JSON.stringify(before.get(id)) && valid(o))changes.push(o);
    for(const [id,o] of before)if(!after.has(id))changes.push({...o,value:null});
    if(changes.length)track(changes);
  });
  document.addEventListener('reader:figure-saved',({detail:{entry}})=>{
    const o=record(entry.paperKey,'figure',entry);
    if(hosted)track([o]);
  });
  document.addEventListener('reader:figures-imported',()=>enqueue(sync));

  function options(select,items,aria){
    const old=select.value;
    select.replaceChildren(...items.map(([value,name])=>new Option(name,value)));
    if(items.some(([v])=>v===old))select.value=old;
    select.setAttribute('aria-label',aria);
  }
  let rows=[],papers=new Map();
  function refresh(){
    papers=new Map(state.papers.map(p=>[p.paperKey,{...p,tags:[]}]));
    for(const o of state.items)if(o.value && o.kind==='tags' && papers.has(o.paperKey))papers.get(o.paperKey).tags=o.value.tags;
    rows=[...papers.values()].map(p=>({paperKey:p.paperKey,kind:'paper',value:p.paper}));
    rows.push(...state.items.filter(o=>o.value && o.kind!=='tags' && papers.has(o.paperKey)));
    for(const o of rows){
      const p=papers.get(o.paperKey), v=o.value;
      o.type=o.kind==='note' && v.kind==='review'?'review':o.kind==='writing' && v.kind==='paper'?'savedPaper':o.kind;
      o.name=paperTitle(p.paper,o.paperKey);
      o.anchor=v.sourceId||v.blockId||v.refs?.[0]||'';
      o.tags=compact([...p.tags,...(v.tags||[]).map(t=>o.kind==='figure'?F.tag(t):W.tagName(t)),v.category&&F.category(v.category)]);
      o.title=o.kind==='paper'?o.name:o.kind==='figure'?pick(v.title):o.name;
      const byline=Array.isArray(p.paper.authors)?p.paper.authors.map(a=>typeof a==='string'?a:a?.name).filter(Boolean).join(', '):'';
      const citation=[p.paper.venue,p.paper.year,p.paper.doi].filter(Boolean).join(' · ');
      o.body=compact(o.kind==='paper'?[p.paper.title_zh,p.paper.title,byline,citation].filter(t=>t!==o.name):[v.note,v.text,v.textAlt,v.analysis,pick(v.caption),pick(v.design)]).join('\n');
      o.search=[...info(p.paper),o.title,o.body,o.anchor,v.quote,v.category,...(v.tags||[]),...o.tags,labels()[o.type]].join(' ').toLowerCase();
    }
    const names=labels();
    options(paper,[['',L('全部文献','All papers')],...[...papers.values()].map(p=>[p.paperKey,paperTitle(p.paper,p.paperKey)])],'文献 / Paper');
    options(kind,[['',L('全部类型','All types')],...Object.entries(names).map(([k,n])=>[k,n+' · '+rows.filter(o=>o.type===k).length])],'类型 / Type');
    options(tag,[['',L('全部标签与图型','Tags and chart types')],...compact(rows.flatMap(o=>o.tags)).sort().map(x=>[x,x])],'标签 / Tag');
    options(group,[['paper',L('按文献分组','Group by paper')],['type',L('按类型分组','Group by type')]],'分组 / Group');
    draw();
  }
  function card(o){
    const c=el('article','lib-card'),p=papers.get(o.paperKey),v=o.value;
    c.append(el('div','lib-kind',[labels()[o.type],...o.tags].join(' · ')));
    if(group.value==='type'||o.kind==='figure')c.append(el('strong','',o.title));
    if(o.kind==='figure'&&group.value==='type')c.append(el('p','lib-meta',o.name));
    if(o.kind==='paper'){
      const counts=new Map();
      for(const r of rows)if(r.paperKey===o.paperKey&&r.kind!=='paper')counts.set(r.type,(counts.get(r.type)||0)+1);
      if(counts.size)c.append(el('p','lib-meta',[...counts].map(([k,n])=>labels()[k]+' '+n).join(' · ')));
    }
    if(v.quote)c.append(el('p','lib-text lib-quote',v.quote));
    if(o.body)c.append(el('div','lib-text',o.body));
    if(o.kind==='figure'){
      const d=el('details'),preview=el('div','lib-art');
      d.append(el('summary','',L('查看收藏图表','View saved figure')),preview);
      d.ontoggle=async()=>{if(!d.open||preview.childNodes.length)return;
        try{preview.replaceChildren(F.visual(v,await getMedia(o)))}catch{preview.textContent=L('图像不可用，请导入图表备份。','Image unavailable. Import the figure backup.')}};
      c.append(d);
    }
    const actions=el('div','lib-actions');
    const anchor=typeof o.anchor==='string' && /^[A-Za-z][\w-]*$/.test(o.anchor)?o.anchor:'';
    if(o.paperKey===current){
      actions.append(button(anchor?L('回到原文 ','Go to ')+anchor:L('回到本文','Return'),()=>{dialog.close();if(anchor)R.goTo(anchor)}));
    }else if(hosted&&p.open){
      const link=el('a','chip-button',anchor?L('打开原文 ','Open at ')+anchor:L('打开阅读器','Open reader'));
      link.href='/paper/'+o.paperKey+(anchor?'#source-'+anchor:'');link.target='_blank';link.rel='noopener';actions.append(link);
    }else actions.append(el('small','lib-meta',L('用本机服务打开对应阅读器后可定位原文。','Register this reader locally to enable source links.')));
    if(o.kind==='paper'){
      actions.append(button(L('仅看这篇','Filter to paper'),()=>{paper.value=o.paperKey;kind.value=tag.value=q.value='';draw();body.scrollTop=0}));
      const edit=button(L('编辑分类','Edit tags'),()=>{
        const input=el('input');input.value=p.tags.join(', ');input.placeholder=L('如 导航，待复现','e.g. navigation, reproduce');input.maxLength=600;
        const save=button(L('保存分类','Save tags'),()=>enqueue(async()=>{
          const tags=compact(input.value.split(/[,，、;；]/).map(x=>x.trim()));
          const item=record(o.paperKey,'tags',{id:'tags',tags});
          if(hosted)await api({action:'edit',items:[item]});
          else store.set(prefix+o.paperKey+':library-tags',tags);
          await sync();
        }));
        edit.replaceWith(input,save);input.focus();
      });actions.append(edit);
      if(/^10\.\d{4,9}\/\S+$/i.test(p.paper.doi||'')){
        const doi=el('a','chip-button','DOI');doi.href='https://doi.org/'+encodeURI(p.paper.doi);doi.target='_blank';doi.rel='noopener noreferrer';actions.append(doi);
      }
    }
    c.append(actions);return c;
  }
  function draw(){
    const words=q.value.trim().toLowerCase().split(/\s+/);
    const hits=rows.filter(o=>(!paper.value||paper.value===o.paperKey)&&(!kind.value||kind.value===o.type)&&(!tag.value||o.tags.includes(tag.value))&&words.every(w=>o.search.includes(w)));
    total.textContent=L('共 '+papers.size+' 篇文献 · 当前显示 '+hits.length+' 项',papers.size+' papers · '+hits.length+' matches');
    grid.replaceChildren();const groups=new Map();
    for(const o of hits){
      const k=group.value==='type'?o.type:o.paperKey;
      if(!groups.has(k)){
        const section=el('div','lib-grid');groups.set(k,section);
        grid.append(el('h3','',group.value==='type'?labels()[o.type]:o.name),section);
      }
      groups.get(k).append(card(o));
    }
    if(!hits.length)grid.append(el('p','lib-meta',L('没有匹配项。换个关键词或清除筛选。','No matches. Try another term or clear filters.')));
  }

  async function backup(){
    await sync();
    const items=[];
    for(const o of state.items.filter(x=>x.value)){
      const entry=record(o.paperKey,o.kind,o.value);
      if(o.kind==='figure')entry.media=await getMedia(o);
      items.push(entry);
    }
    const papers=state.papers.map(({paperKey,paper})=>({paperKey,paper}));
    R.download('reader-library.json',JSON.stringify({format:'nature-reader-library',version:1,papers,items}),'application/json');
    status.textContent=L('已导出索引、收藏和笔记。阅读网页请另存。','Exported index, saved items and notes. Keep reader HTML files separately.');
  }
  function unpack(b){
    let items=[],papers=[];
    if(b.format==='nature-reader-library' && b.version===1){items=b.items;papers=b.papers}
    else if(b.format==='nature-browser-reader-notes' && [1,2].includes(b.version)){
      for(const n of b.notes||[])items.push(record(b.paperKey,'note',n));
      for(const h of b.highlights||[])items.push(record(b.paperKey,'highlight',h));
    }else if(b.format==='nature-browser-reader-favorites' && b.version===1){
      items=b.favorites.map(v=>record(v.paperKey,'writing',v));
    }else if(b.format==='nature-figure-library' && b.version===1){
      items=b.items.map(({entry,media})=>({...record(entry.paperKey,'figure',entry),media}));
      papers=b.items.map(({entry})=>({paperKey:entry.paperKey,paper:entry.paper}));
    }else throw Error('format');
    if(!Array.isArray(items)||!items.every(valid)||!Array.isArray(papers)||!papers.every(p=>keyOk(p.paperKey)&&p.paper&&typeof p.paper==='object'))throw Error('invalid');
    for(const o of items)if(o.kind==='figure')F.validate({entry:o.value,media:o.media});
    return {items,papers};
  }
  async function importFile(input){
    const incoming=unpack(JSON.parse(await input.text()));
    await sync();
    const known=new Set(state.items.map(idOf)), fresh=[];
    for(const o of incoming.items)if(!known.has(idOf(o))){fresh.push(o);known.add(idOf(o))}
    if(hosted){
      await pushNew({papers:incoming.papers,items:fresh},new Set());
    }else{
      store.set(catalogKey,{...Object.fromEntries(incoming.papers.map(p=>[p.paperKey,p.paper])),...localInfo()});
      W.merge(fresh.filter(o=>o.kind==='writing').map(o=>o.value));
      await F.merge(fresh.filter(o=>o.kind==='figure').map(o=>({entry:o.value,media:o.media})));
      await restoreHere(await browserItems(),{items:fresh.filter(o=>o.kind==='note'||o.kind==='highlight')});
      for(const o of fresh){
        const k=prefix+o.paperKey+':';
        if(o.kind==='tags')store.set(k+'library-tags',o.value.tags);
        else if(o.paperKey!==current && ['note','highlight'].includes(o.kind)){
          const field=k+o.kind+'s';store.set(field,[...store.get(field,[]),o.value]);
        }
      }
      if(!R.storageOk())throw Error('storage');
    }
    await sync();
    status.textContent=L('已合并 '+fresh.length+' 项。保留已有记录，已删除项不会自动恢复。','Merged '+fresh.length+' items. Existing and deleted records were preserved.');
  }
  file.onchange=()=>{const f=file.files[0];file.value='';if(f)enqueue(async()=>{
    try{await importFile(f)}catch{error(L('导入未完成。请检查备份格式、服务和存储空间。可重复导入，已有项会跳过。','Import incomplete. Check format, service and available storage. Existing items are skipped on retry.'))}
  })};
  for(const field of [q,paper,kind,tag,group])field.addEventListener('input',draw);
  function open(){
    title.textContent=L('文献库','Paper library');
    q.placeholder=L('搜题名、作者、DOI、笔记、引文或标签','Search titles, authors, DOI, notes, quotes or tags');
    q.setAttribute('aria-label',q.placeholder);
    hint.textContent=hosted?L('本机共享。用同一文献库启动的阅读器可跨端口检索。只归档论文和阅读记录，问答与附件不入库。','Shared locally across readers using the same archive. Chat and attachments are excluded.'):
      L('当前仅显示浏览器可读的记录。跨文件、端口或浏览器使用时，请用 serve_reader.py 启动本机文献库。','Browser records only. Start serve_reader.py to share an archive across files, ports or browsers.');
    tools.replaceChildren(button(L('清除筛选','Clear filters'),()=>{q.value=paper.value=kind.value=tag.value='';draw()}),
      button(L('刷新','Refresh'),()=>enqueue(sync)),button(L('导入备份','Import backup'),()=>file.click()),
      button(L('导出文献库','Export library'),()=>enqueue(backup)),file);
    if(!failed)status.textContent=L('可导入旧版笔记、图表、写法或整库 JSON。导入只补缺项。','Import notes, figures, writing or library JSON. Only missing items are added.');
    dialog.showModal();q.focus();enqueue(sync);
  }
  launch.onclick=open;
  window.addEventListener('hashchange',()=>{if(location.hash==='#library'&&!dialog.open)open()});
  dialog.addEventListener('close',()=>{if(location.hash==='#library')history.replaceState(null,'',location.pathname+location.search)});
  window.addEventListener('pageshow',e=>{if(hosted && e.persisted)enqueue(sync)});
  if(hosted)enqueue(sync);
  if(location.hash==='#library')open();
})();
