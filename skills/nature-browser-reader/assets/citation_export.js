/* A shared export surface for the paper, a cited work, or a selection of references. */
(() => {
  'use strict';
  const R = window.NatureReader, C = window.CitationFormats;
  const {node,L} = R;
  const paper = {...R.data.paper,id:'paper'};
  const refs = Object.entries(R.data.references || {}).map(([id,r])=>({...r,id}));
  const key = 'nature-browser-reader:citation-export';
  const saved = R.store.get(key,{}) || {};
  const prefs = {
    style:Object.hasOwn(C.styles,saved.style) ? saved.style : 'gb',
    file:Object.hasOwn(C.files,saved.file) ? saved.file : 'ris',
    last:Object.hasOwn(C.styles,saved.last) || Object.hasOwn(C.files,saved.last) ? saved.last : 'gb',
    textLanguage:['english','parallel'].includes(saved.textLanguage) ? saved.textLanguage : 'original',
    fileLanguage:saved.fileLanguage==='english' ? 'english' : 'original',
  };
  const dialog = node('dialog',{id:'citation-export','aria-labelledby':'ce-heading'});
  document.body.append(dialog);
  const groupTitle = r => typeof r.title === 'string' ? r.title :
    L(r.title?.zh || r.title?.en,r.title?.en || r.title?.zh) || r.raw || r.doi || '['+r.id+']';
  const group = id => id === 'paper' ? [paper] : id === 'all' ? refs : refs.filter(r=>r.id===id);
  const label = s => {
    if (C.files[s]) return C.files[s][0];
    if (!s.startsWith('gb')) return C.styles[s];
    const year = s.startsWith('gb15') ? '2015' : '2025';
    return 'GB/T 7714—'+year+' · '+(C.byYear(s) ? L('著者-出版年','Author–year') : L('顺序编码','Numeric'));
  };
  const short = s => s.startsWith('gb') ? 'GB/T '+(s.startsWith('gb15')?'2015':'2025')+
    (C.byYear(s)?L(' 著年',' A–Y'):'') : C.styles[s] || {ris:'RIS',bibtex:'BibTeX',endnote:'EndNote',csl:'CSL-JSON'}[s];
  function button(text,action,cls='subtle-button') {
    const b = node('button',{type:'button',className:cls},text);
    b.addEventListener('click',action);
    return b;
  }
  function status(message) {
    if (dialog.open) dialog.querySelector('.ce-status').textContent = message;
    else R.showToast(message);
  }
  function remember(style,result) {
    prefs[C.files[style] ? 'file' : 'style'] = style;
    prefs[C.files[style] ? 'fileLanguage' : 'textLanguage'] = result.language;
    prefs.last = style;
    R.store.set(key,prefs);
    document.querySelectorAll('.ce-controls').forEach(refresh);
  }
  function format(records,style,opts={}) {
    const language = opts.language || (C.files[style] ? prefs.fileLanguage : prefs.textLanguage);
    return {...C.format(records,style,{en:R.language()==='en',...opts,english:language==='english',parallel:language==='parallel'}),language};
  }
  function notice(result,message) {
    status(message + (result.warnings.length ? L('。有待核对字段，点「更多格式」查看。','. Check incomplete fields under More formats.') : ''));
  }
  async function copy(result,style) {
    try {
      if (result.html && navigator.clipboard?.write && window.ClipboardItem) {
        await navigator.clipboard.write([new ClipboardItem({
          'text/plain':new Blob([result.text],{type:'text/plain'}),
          'text/html':new Blob([result.html],{type:'text/html'}),
        })]);
      } else await navigator.clipboard.writeText(result.text);
    } catch {
      // Keep the fallback inside the active dialog, where the browser allows focus.
      const area = node('textarea',{value:result.text,className:'ce-fallback'});
      (dialog.open ? dialog : document.body).append(area);
      area.select();
      let copied = false;
      try { copied = document.execCommand('copy'); } catch { /* let the reader select the preview */ }
      area.remove();
      if (!copied) {
        status(L('浏览器未允许复制。请打开「更多格式」，选中预览文字复制，或下载文件。','Clipboard unavailable. Select the preview under More formats or download a file.'));
        return;
      }
    }
    remember(style,result);
    notice(result,L('已复制 ','Copied ')+short(style));
  }
  function download(result,style,records,rich=false) {
    const ext = rich ? 'rtf' : result.ext;
    const name = records.length===1 ? (records[0].id==='paper' ? 'paper' : 'reference-'+records[0].id) : 'references-'+records.length;
    R.download(name+'-'+style+'.'+ext,rich ? C.rtf(result.html) : result.text,
      rich ? 'application/rtf' : result.mime+';charset=utf-8');
    remember(style,result);
    notice(result,L('已生成 ','Prepared ')+ext.toUpperCase()+L(' 文件',' file'));
  }
  function refresh(row) {
    const id = row.dataset.scope;
    const records = group(id);
    const options = {numbering:id==='all'?'source':'none'};
    const lang = v => v==='english' ? L(' · 英文优先',' · EN preferred') : v==='parallel' ? L(' · 中英',' · Both') : '';
    const prefix = id==='all' ? L('全部 '+records.length+' 篇','All '+records.length) : id==='paper' ? L('本文引用','Cite paper') : L('导出引文','Cite');
    row.replaceChildren(node('strong',{},prefix),
      button(L('复制 ','Copy ')+short(prefs.style)+lang(prefs.textLanguage),()=>copy(format(records,prefs.style,options),prefs.style)),
      button('↓ '+short(prefs.file)+lang(prefs.fileLanguage),()=>download(format(records,prefs.file),prefs.file,records),'subtle-button ce-quick'),
      button(L('更多格式','More formats'),()=>open(id),'subtle-button ce-more'));
    row.querySelector('.ce-quick').title = L('下载 ','Download ')+label(prefs.file);
  }
  function controls(id) {
    const row = node('div',{className:'ce-controls',dataset:{scope:id}});
    refresh(row);
    return row;
  }

  function open(id) {
    const style = node('select',{id:'ce-format'});
    for (const [heading,choices] of [[L('期刊引用样式','Journal styles'),C.styles],[L('文献管理文件','Reference files'),C.files]]) {
      const opt = node('optgroup',{label:heading});
      for (const s of Object.keys(choices)) opt.append(new Option(label(s),s));
      style.append(opt);
    }
    style.value = prefs.last;
    const scope = node('select',{id:'ce-scope'});
    if (id!=='all') scope.append(new Option(id==='paper'?L('正在读的论文','Current paper'):L('当前引文 ','This reference ')+'['+id+']','one'));
    if (refs.length) scope.append(new Option(L('全部参考文献','All references')+' · '+refs.length,'all'),new Option(L('勾选参考文献','Select references'),'some'));
    const language = node('select',{id:'ce-language'});
    language.append(new Option(L('原刊题名和署名','As published'),'original'),new Option(L('中文文献优先用已核实的英文著录','Prefer verified English details for Chinese articles'),'english'),
      new Option(L('中文文献中英对照 · 共用编号','Chinese and English under one number'),'parallel'));
    language.value = C.files[style.value] ? prefs.fileLanguage : prefs.textLanguage;
    const numbering = node('select',{id:'ce-numbering'});
    numbering.append(new Option(L('不加编号','No numbering'),'none'),new Option(L('从 1 开始','Start at 1'),'ordered'),new Option(L('保留本文引用编号','Keep source numbers'),'source'));
    const numberingLabel = node('label',{},L('编号','Numbering'),numbering);
    const checklist = node('div',{className:'ce-list'});
    const checks = refs.map(r=>{
      const box = node('input',{type:'checkbox',checked:r.id===id || id==='all'});
      checklist.append(node('label',{},box,node('span',{},'['+r.id+'] '+groupTitle(r))));
      return box;
    });
    const pick = value => { checks.forEach(b=>{b.checked=value;}); update(); };
    const chooser = node('div',{className:'ce-chooser'},node('div',{className:'ce-row'},
      button(L('全选','Select all'),()=>pick(true)),button(L('清空','Clear'),()=>pick(false))),checklist);
    const preview = node('div',{className:'ce-preview',tabindex:0});
    const count = node('strong',{});
    const warning = node('details',{className:'ce-warning'});
    const feedback = node('div',{className:'ce-status',role:'status'});
    const hint = node('small',{className:'ce-hint'});
    let records=[],result;
    const copyButton = button(L('复制','Copy'),()=>copy(result,style.value));
    const fileButton = button('',()=>download(result,style.value,records),'primary-button');
    const word = button(L('下载 RTF（Word）','Download RTF for Word'),()=>download(result,style.value,records,true));
    function update() {
      records = scope.value==='one' ? group(id) : scope.value==='all' ? refs : refs.filter((r,i)=>checks[i].checked);
      const machine = !!C.files[style.value];
      language.querySelector('[value=parallel]').disabled = machine;
      if (machine && language.value==='parallel') language.value = 'original';
      chooser.hidden = scope.value!=='some';
      numberingLabel.hidden = machine || C.alphabetical(style.value);
      numbering.querySelector('[value=source]').disabled = scope.value==='one' && id==='paper';
      result = format(records,style.value,{language:language.value,numbering:numbering.value});
      count.textContent = L('预览 · '+records.length+' 篇','Preview · '+records.length);
      feedback.textContent = '';
      // Only the formatter's escaped text and fixed p/i/b/br tags enter the rich preview.
      if (!records.length) preview.textContent = L('请勾选至少一篇文献。','Select at least one reference.');
      else if (machine) preview.replaceChildren(node('pre',{},result.text));
      else preview.innerHTML = result.html;
      warning.hidden = !result.warnings.length;
      warning.replaceChildren(node('summary',{},L('请核对 ','Check ')+result.warnings.length+L(' 项',' items')),
        ...result.warnings.map(w=>node('p',{},w)));
      word.hidden = machine;
      fileButton.textContent = L('下载 ','Download ')+result.ext.toUpperCase();
      for (const b of [copyButton,word,fileButton]) b.disabled = !records.length;
      hint.textContent = machine ? L('可导入文献管理软件。快捷下载会记住文件格式。','Import into a reference manager. Quick download remembers the file type.') :
        L('按常见期刊论文样式排版。复制或下载 RTF 可保留斜体和粗体。投稿前核对目标期刊的刊名缩写、大小写和编号要求。',
          'Journal article templates. Copy or use RTF for italics and bold. Check journal abbreviations, capitalization and numbering before submission.');
    }
    function changeScope() {
      numbering.value = scope.value==='one' ? 'none' : 'source';
      update();
    }
    scope.onchange = changeScope;
    style.onchange = language.onchange = numbering.onchange = checklist.onchange = update;
    const head = node('div',{className:'ce-head'},node('h2',{id:'ce-heading'},L('导出引用','Export citations')),button(L('关闭','Close'),()=>dialog.close()));
    const settings = node('div',{className:'ce-settings'},node('label',{},L('导出范围','Scope'),scope),
      node('label',{},L('引用格式','Format'),style),node('label',{},L('著录语言','Publication details'),language),numberingLabel);
    dialog.replaceChildren(head,settings,chooser,count,preview,warning,hint,feedback,
      node('div',{className:'ce-row ce-actions'},copyButton,word,fileButton));
    changeScope();
    dialog.showModal();
    dialog.scrollTop=0;
  }
  window.CitationExport = Object.freeze({controls});
  document.getElementById('paper-export').append(controls('paper'));
  document.addEventListener('reader:language',()=>document.querySelectorAll('.ce-controls').forEach(refresh));
})();
