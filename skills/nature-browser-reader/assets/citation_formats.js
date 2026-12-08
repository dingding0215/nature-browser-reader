/* Offline journal reference templates and interchange formats. All markup is generated here. */
(() => {
  'use strict';
  const styles = {
    gb:'GB/T 7714—2025', gbyear:'GB/T 7714—2025 · 著者-出版年',
    gb15:'GB/T 7714—2015', gb15year:'GB/T 7714—2015 · 著者-出版年',
    apa:'APA 7', ieee:'IEEE', nature:'Nature', vancouver:'Vancouver', harvard:'Harvard',
    mla:'MLA 9', chicago:'Chicago 18 · Author–date',
  };
  const files = {
    ris:['RIS · Zotero / EndNote / Mendeley','ris','application/x-research-info-systems'],
    bibtex:['BibTeX · LaTeX / Overleaf','bib','application/x-bibtex'],
    endnote:['EndNote Tagged','enw','text/plain'], csl:['CSL-JSON','json','application/json'],
  };
  const byYear = s => ['gbyear','gb15year','apa','harvard','chicago'].includes(s);
  const alphabetical = s => byYear(s) || s === 'mla';
  const clean = v => String(v ?? '').replace(/[\u0000-\u001f\u007f\s]+/g,' ').trim();
  const esc = v => clean(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
  const decode = s => s.replaceAll('&lt;','<').replaceAll('&gt;','>').replaceAll('&amp;','&');
  const plain = s => decode(s.replace(/<\/?[ib]>/g,''));
  const join = (values,sep=' ') => values.filter(Boolean).join(sep);
  const period = s => s && !/[.?!。？！]$/.test(plain(s)) ? s+'.' : s;
  const italic = s => s ? '<i>'+s+'</i>' : '';
  const han = s => /\p{Script=Han}/u.test(s);
  const particles = /^(?:de|da|del|della|der|di|do|dos|du|la|le|van|von|den|ter|bin|al)$/i;

  function person(input) {
    if (input.literal) return {literal:clean(input.literal)};
    if (input.family) return {family:clean(input.family),given:clean(input.given)};
    const name = clean(input.name || input);
    if (han(name) || !/[ ,]/.test(name)) return {literal:name};
    if (name.includes(',')) {
      const [family,...rest] = name.split(',');
      return {family:clean(family),given:clean(rest.join(' '))};
    }
    const words = name.split(' ');
    let cut = words.length - 1;
    while (cut > 1 && particles.test(words[cut-1])) cut--;
    return {family:words.slice(cut).join(' '),given:words.slice(0,cut).join(' ')};
  }
  const family = p => p.literal || p.family;
  const full = p => p.literal || join([p.family,p.given],', ');
  function initials(given,mode) {
    const dotted = mode === 'dots';
    const sep = mode === 'compact' ? '' : ' ';
    return given.split(/\s+/).map(word => word.split('-').map(part => {
      const letters = (part.match(/\p{L}+/gu) || []).map(w => w[0].toUpperCase());
      return letters.map(x => x + (dotted ? '.' : '')).join(sep);
    }).join(dotted ? '-' : sep)).join(sep);
  }
  function authorLine(r,style) {
    const names = r.authors.map((p,i) => {
      if (p.literal) return esc(p.literal);
      if (han(p.family + p.given)) return esc(p.family + p.given);
      const last = esc(p.family);
      if (style === 'mla' || style === 'chicago') return esc(i ? join([p.given,p.family]) : full(p));
      if (style.startsWith('gb')) return join([style.startsWith('gb15') ? last.toUpperCase() : last,initials(p.given,'space')]);
      if (style === 'vancouver') return join([last,initials(p.given,'compact')]);
      const first = initials(p.given,'dots');
      return style === 'ieee' ? join([first,last]) : join([last,first],', ');
    });
    const n = names.length;
    if (style === 'mla' && n > 2) return names[0]+', et al.';
    if (style === 'chicago' && n > 6) return names.slice(0,3).join(', ')+', et al.';
    if (style.startsWith('gb')) return n > 3 ? names.slice(0,3).join(', ') + (r.chinese ? ', 等' : ', et al.') : names.join(', ');
    if (style === 'vancouver') return n > 6 ? names.slice(0,6).join(', ')+', et al.' : names.join(', ');
    if ((style === 'ieee' && n > 6) || (style === 'nature' && n > 5)) return names[0]+' <i>et al.</i>';
    if (style === 'apa' && n > 20) return names.slice(0,19).join(', ')+', . . . '+names.at(-1);
    if (n < 2) return names.join('');
    const comma = ['apa','mla','chicago'].includes(style) || (style === 'ieee' && n > 2) ? ',' : '';
    return names.slice(0,-1).join(', ')+comma+(['apa','nature'].includes(style) ? ' &amp; ' : ' and ')+names.at(-1);
  }

  function record(input,index,options,warnings) {
    const id = clean(input.id || index+1);
    const warn = (zh,en) => warnings.push('['+id+'] '+(options.en ? en : zh));
    const lang = clean(input.language).toLowerCase();
    const pair = typeof input.title === 'object' && input.title || {};
    const main = typeof input.title === 'string' ? input.title : '';
    const chinese = /^zh|^chi$|^zho$/.test(lang) || (!lang && han(input.original_title || main || pair.en || pair.zh));
    const original = input.original_title || (chinese ? pair.zh || (han(main) && main) || input.title_zh || main || pair.en : main || pair.en || pair.zh || input.title_zh);
    const alt = input.english || {};
    const translated = options.english && chinese && alt.title && alt.venue && alt.authors?.length;
    if (options.english && chinese && !translated) warn('英文题名、作者或刊名不全，保留原刊著录。','English metadata incomplete. Original details retained.');
    if (!lang && !input.original_title && pair.zh && pair.en && pair.zh !== pair.en)
      warn('原刊语种未标明，请核对题名。','Original language unspecified. Check the title.');
    const details = translated ? alt : input;
    const authors = translated ? alt.authors : input.authorDetails || input.authors || [];
    const r = {
      id, title:clean(translated ? alt.title : original), sentence:clean(details.sentence_title),
      authors:authors.map(person).filter(p => family(p)), journal:clean(details.venue), short:clean(details.journal_abbrev),
      year:clean(input.year), volume:clean(input.volume), issue:clean(input.issue),
      pages:clean(input.pages).replace(/(\d)\s*[-–—]+\s*(?=\d)/g,'$1–'), article:clean(input.article_number),
      doi:clean(input.doi), url:clean(input.url || input.links?.[0]?.url), raw:clean(input.raw),
      language:lang, chinese:chinese && !translated, type:clean(input.publication_type),
    };
    if (!/^https?:\/\/\S+$/i.test(r.url)) r.url = '';
    r.doiUrl = r.doi ? 'https://doi.org/'+encodeURI(r.doi).replaceAll('#','%23').replaceAll('?','%3F') : '';
    r.journalArticle = r.type ? ['article','article-journal','journal'].includes(r.type) : !!r.journal;
    const missing = [[r.title,'题名','title'],[r.authors.length,'作者','authors'],[r.journal,'刊名','journal'],
      [r.year,'年份','year'],[r.pages || r.article,'页码或文章号','pages or article number']].filter(x=>!x[0]);
    if (missing.length) warn('缺少'+missing.map(x=>x[1]).join('、')+'，请核对。','Check missing '+missing.map(x=>x[2]).join(', ')+'.');
    if (!r.journalArticle || !r.title) warn('资料不足或属于其他文献类型，按现有书目导出。','Incomplete or non-journal entry. Available bibliographic details retained.');
    r.note = (!r.journalArticle || missing.length) ? r.raw : '';
    return r;
  }

  function journal(r,s) {
    const authors = authorLine(r,s);
    const title = esc(['apa','nature','ieee','vancouver','harvard'].includes(s) && r.sentence || r.title);
    const year = esc(r.year)+(r.suffix || '');
    const venue = esc((['nature','ieee','vancouver'].includes(s) && r.short) || r.journal);
    const vol = esc(r.volume), issue = esc(r.issue), pages = esc(r.pages), article = esc(r.article);
    const vi = vol+(issue ? '('+issue+')' : '');
    const pp = pages || article, ascii = pp.replaceAll('–','-');
    const doi = esc(r.doi), address = esc(r.doiUrl || r.url);
    if (!r.journalArticle || !title || (r.raw && (!authors || !year))) return esc(r.raw) || join([period(authors),period(title),period(join([venue,year,vi,pp],', ')),address]) || '—';
    if (s.startsWith('gb')) {
      const start = byYear(s) ? join([authors.replace(/et al\.$/,'et al'),year],', ') : authors;
      const details = join([venue,byYear(s) ? '' : year,vi],', ');
      return join([period(start),title+'[J].',period(join([details,ascii],': ')),doi ? 'DOI:'+doi+'.' : '']);
    }
    if (s === 'apa') {
      const date = '('+(year || 'n.d.')+').';
      const publication = italic(join([venue,vol],', '))+(issue ? '('+issue+')' : '');
      return join([authors || period(title),date,authors ? period(title) : '',
        period(join([publication,article ? 'Article '+article : pages],', ')),address]);
    }
    if (s === 'ieee') {
      const details = [italic(venue),vol && 'vol. '+vol,issue && 'no. '+issue,
        pages && (pages.includes('–') ? 'pp. ' : 'p. ')+pages,year,article && 'Art. no. '+article,doi && 'doi: '+doi];
      return join([authors && authors+',','“'+title+',”',period(join(details,', '))]);
    }
    if (s === 'nature') {
      const info = join([vol && '<b>'+vol+'</b>',pp],', ');
      return join([period(authors),period(title),italic(venue),info,year ? '('+year+').' : '',
        !pp && address ? address : '']);
    }
    if (s === 'vancouver') {
      return join([period(authors),period(title),period(venue.replaceAll('.','')),
        period(join([join([year,vi],';'),ascii],':')),doi && 'doi: '+doi+'.']);
    }
    if (s === 'mla') {
      const details = [italic(venue),vol && 'vol. '+vol,issue && 'no. '+issue,year,
        pages && (pages.includes('–') ? 'pp. ' : 'p. ')+pages,article && 'article '+article,address];
      return join([period(authors),'“'+period(title)+'”',period(join(details,', '))]);
    }
    if (s === 'chicago') {
      const details = join([join([italic(venue),vol,issue && '('+issue+')']),pp],': ');
      return join([period(authors),period(year || 'n.d.'),'“'+period(title)+'”',period(details),period(address)]);
    }
    return join([authors,'('+(year || 'n.d.')+')','‘'+title+'’,',
      period(join([italic(venue),vi,pages && (pages.includes('–') ? 'pp. ' : 'p. ')+pages,article],', ')),address]);
  }

  const tex = s => s.replace(/[\\{}#$%&_~^]/g,c => ({
    '\\':'\\textbackslash{}','~':'\\textasciitilde{}','^':'\\textasciicircum{}',
  }[c] || '\\'+c));
  function bib(r,key) {
    const authors = r.authors.map(p => p.literal ? '{'+tex(p.literal)+'}' : tex(full(p))).join(' and ');
    const fields = [
      ['author',authors],['title',r.title && '{'+tex(r.title)+'}'],['journal',tex(r.journal)],['year',tex(r.year)],
      ['volume',tex(r.volume)],['number',tex(r.issue)],['pages',tex((r.pages || r.article).replaceAll('–','--'))],
      ['doi',r.doi.replace(/[{}\\]/g,c=>'\\'+c)],['url',(r.url || r.doiUrl).replace(/[{}\\]/g,c=>'\\'+c)],
      ['language',tex(r.language)],['note',tex(r.note)],
    ];
    return '@'+(r.journalArticle && r.title ? 'article' : 'misc')+'{'+key+',\n'+
      fields.filter(x=>x[1]).map(([k,v])=>'  '+k+' = {'+v+'}').join(',\n')+'\n}';
  }
  function tagged(r,ris) {
    const pages = r.pages.match(/^([^,–]+)–([^,–]+)$/);
    const journal = r.journalArticle && r.title;
    const fields = [
      ['TY','%0',journal ? (ris ? 'JOUR' : 'Journal Article') : (ris ? 'GEN' : 'Generic')],
      ...r.authors.map(a=>['AU','%A',full(a)]),['TI','%T',r.title],['JO','%J',r.journal],['JA','%j',r.short],
      ['PY','%D',r.year],['VL','%V',r.volume],['IS','%N',r.issue],
      ['SP','%P',ris && pages ? pages[1] : (r.pages || r.article).replaceAll('–','-')],
      ['EP','',ris && pages && pages[2]],['DO','%R',r.doi],['UR','%U',r.url || r.doiUrl],
      ['LA','%G',r.language],['N1','%Z',r.note],
    ];
    const lines = fields.filter(x=>x[2]).map(([a,b,v])=>(ris ? a+'  - ' : b+' ')+v);
    if (ris) lines.push('ER  - ');
    return lines.join('\r\n');
  }
  function csl(r,key) {
    const fields = {id:key,type:r.journalArticle && r.title ? 'article-journal' : 'document',
      title:r.title,author:r.authors.length ? r.authors : null,'container-title':r.journal,
      'container-title-short':r.short,volume:r.volume,issue:r.issue,page:r.pages,'article-number':r.article,
      DOI:r.doi,URL:r.url || r.doiUrl,language:r.language,note:r.note};
    if (r.year) fields.issued = /^\d{4}$/.test(r.year) ? {'date-parts':[[Number(r.year)]]} : {literal:r.year};
    return Object.fromEntries(Object.entries(fields).filter(([,v])=>v));
  }
  function suffix(i) {
    return (i >= 26 ? suffix(Math.floor(i/26)-1) : '')+String.fromCharCode(97+i%26);
  }
  // Keep a work's key stable across separate exports, including all-Chinese titles.
  function discriminator(r) {
    const identity = (r.doi || join([r.title,r.journal,r.year,r.raw])).toLowerCase();
    let hash = 2166136261;
    for (const ch of identity) hash = Math.imul(hash ^ ch.codePointAt(0),16777619);
    return (hash >>> 0).toString(36);
  }
  function format(items,style,options={}) {
    const warnings = [];
    const records = items.map((x,i)=>record(x,i,options,warnings));
    if (options.parallel && !Object.hasOwn(files,style)) {
      records.forEach((r,i)=>{
        if (!r.chinese) return;
        const alt = items[i].english;
        if (alt?.title && alt.venue && alt.authors?.length) {
          r.parallel = record(items[i],i,{...options,english:true},[]);
        } else warnings.push('['+r.id+'] '+(options.en ? 'No verified English entry. Kept original only.' : '缺少完整英文著录，仅列原刊信息。'));
      });
    }
    const used = new Set();
    for (const r of records) {
      const base = [r.authors.length && family(r.authors[0]),r.year,r.title.match(/[A-Za-z]{4,}/)?.[0]]
        .filter(Boolean).join('').normalize('NFKD').replace(/[^A-Za-z0-9]/g,'').toLowerCase();
      const stem = (/^[a-z]/.test(base) ? base : 'ref'+base)+'-'+discriminator(r);
      let key = stem;
      for (let n=2; used.has(key); n++) key = stem+n;
      used.add(key); r.key=key;
    }
    if (Object.hasOwn(files,style)) {
      let text;
      if (style === 'csl') text = JSON.stringify(records.map(r=>csl(r,r.key)),null,2);
      else if (style === 'bibtex') text = records.map(r=>bib(r,r.key)).join('\n\n')+'\n';
      else text = records.map(r=>tagged(r,style==='ris')).join('\r\n\r\n')+'\r\n';
      return {text,html:'',warnings,ext:files[style][1],mime:files[style][2]};
    }
    if (!Object.hasOwn(styles,style)) throw Error('Unknown citation style');
    if (alphabetical(style)) {
      const group = r => (r.authors.map(full).join(' ') || r.title)+' '+r.year;
      records.sort((a,b)=>(group(a)+' '+a.title).localeCompare(group(b)+' '+b.title,'zh-Hans'));
      const groups = new Map();
      for (const r of records) {
        if (!groups.has(group(r))) groups.set(group(r),[]);
        groups.get(group(r)).push(r);
      }
      if (byYear(style)) for (const list of groups.values()) if (list.length>1) list.forEach((r,i)=>{r.suffix=suffix(i);});
    }
    const lines = records.map((r,i)=>{
      const numbering = options.numbering || (records.length>1 ? 'ordered' : 'none');
      const n = numbering === 'source' ? esc(r.id) : String(i+1);
      const prefix = alphabetical(style) || numbering === 'none' ? '' : ['nature','vancouver'].includes(style) ? n+'. ' : '['+n+'] ';
      const second = r.parallel ? '<br>'+journal({...r.parallel,suffix:r.suffix},style) : '';
      return prefix+journal(r,style)+second;
    });
    return {text:lines.map(s=>plain(s.replaceAll('<br>','\n'))).join('\n'),html:lines.map(s=>'<p>'+s+'</p>').join(''),warnings,ext:'txt',mime:'text/plain'};
  }
  function rtf(html) {
    const tags = {'<p>':'','</p>':'\\par\n','<br>':'\\line ','<i>':'\\i ','</i>':'\\i0 ','<b>':'\\b ','</b>':'\\b0 '};
    const body = html.split(/(<\/?[pib]>|<br>)/g).map(part => Object.hasOwn(tags,part) ? tags[part] :
      decode(part).replace(/[\\{}]|[^\x20-\x7e]/g,c=>{
        const n = c.charCodeAt(0);
        return n<128 ? '\\'+c : '\\u'+(n>32767 ? n-65536 : n)+'?';
      })).join('');
    return '{\\rtf1\\ansi\\uc1\\deff0{\\fonttbl{\\f0 Times New Roman;}}\\f0\\fs24\\sa120 '+body+'}';
  }
  globalThis.CitationFormats = Object.freeze({styles,files,byYear,alphabetical,format,rtf});
})();
