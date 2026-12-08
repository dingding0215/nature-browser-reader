const test = require('node:test');
const assert = require('node:assert/strict');
require('../skills/nature-browser-reader/assets/citation_formats.js');
const C = globalThis.CitationFormats;
const en = {id:'7',title:{en:'Measuring AUVs & drift',zh:'阅读译名'},language:'en',
  authors:['Liam Paull','Sajad Saeedi','Mae Seto','Howard Li'],venue:'Example Journal',
  journal_abbrev:'Ex. J.',year:'2014',volume:'39',issue:'1',pages:'131–149',doi:'10.1234/test_1'};
const zh = {id:'9',title:{zh:'中文原题',en:'Reader translation'},language:'zh',
  authors:['李明','张三','王四','赵五'],venue:'示例学报',year:2024,volume:'12',issue:'2',article_number:'e110'};
const out = (style,items=[en],opts={}) => C.format(items,style,opts);
test('GB versions preserve original publication language and case conventions',()=>{
  assert.match(out('gb').text,/Paull L, Saeedi S, Seto M, et al\. Measuring AUVs & drift\[J\]\. Example Journal, 2014, 39\(1\): 131-149/);
  assert.match(out('gb15').text,/PAULL L/);
  assert.match(out('gb',[zh]).text,/李明, 张三, 王四, 等\. 中文原题\[J\]/);
  assert.match(out('gb',[en,zh],{numbering:'source'}).text,/\[9\] 李明/);
  assert.match(out('gbyear',[zh]).text,/等, 2024\. 中文原题/);
});
test('English templates preserve typography, names, page ranges and article numbers',()=>{
  assert.match(out('apa').html,/<i>Example Journal, 39<\/i>\(1\)/);
  assert.match(out('apa').text,/Paull, L\., Saeedi, S\., Seto, M\., & Li, H\. \(2014\)/);
  assert.match(out('ieee').text,/L\. Paull.*vol\. 39, no\. 1, pp\. 131–149/);
  assert.match(out('nature').html,/<b>39<\/b>/);
  assert.match(out('vancouver').text,/2014;39\(1\):131-149/);
  assert.match(out('harvard').text,/Paull, L\./);
  assert.match(out('mla').text,/Paull, Liam, et al\. “Measuring AUVs & drift\.” Example Journal, vol\. 39, no\. 1/);
  assert.match(out('chicago').text,/Paull, Liam, Sajad Saeedi, Mae Seto, and Howard Li\. 2014\./);
  assert.match(out('apa',[zh]).text,/Article e110/);
});
test('machine exports round trip names, Unicode and complete metadata',()=>{
  const data=JSON.parse(out('csl',[en,zh]).text);
  assert.deepEqual(data[0].author[0],{family:'Paull',given:'Liam'});
  assert.deepEqual(data[1].author[0],{literal:'李明'});
  assert.deepEqual(data[1].issued,{'date-parts':[[2024]]});
  assert.equal(data[1]['article-number'],'e110');
  const ris=out('ris',[en,zh]).text;
  assert.equal(ris.match(/^ER  -/gm).length,2);
  assert.match(ris,/SP  - 131\r\nEP  - 149/);
  assert.match(ris,/AU  - 李明/);
  assert.match(out('endnote').text,/%A Paull, Liam/);
  const bib=out('bibtex',[en,{...en,id:'8'}]).text;
  assert.match(bib,/AUVs \\& drift/);
  assert.match(bib,/131--149/);
  assert.equal(new Set(bib.match(/@article\{[^,]+/g)).size,2);
});
test('verified English metadata is opt-in and missing translations are flagged',()=>{
  const item={...zh,english:{title:'Official title',venue:'Official journal',authors:[{family:'Li',given:'Ming'}]}};
  assert.match(out('apa',[item],{english:true}).text,/Li, M\. .*Official title/);
  assert.doesNotMatch(out('apa',[item]).text,/Official title/);
  const both=out('gb',[item],{parallel:true,numbering:'source'});
  assert.match(both.text,/^\[9\] 李明.*\nLi M\. Official title/);
  assert.match(C.rtf(both.html),/\\line Li M/);
  const fallback=out('apa',[zh],{english:true});
  assert.doesNotMatch(fallback.text,/Reader translation/);
  assert.ok(fallback.warnings.length);
});
test('author-year disambiguation and deterministic import keys',()=>{
  const second={...en,id:'10',title:'Another result',doi:'10.1234/another'};
  const together=out('apa',[en,second]).text;
  assert.match(together,/2014a.*Another result.*\n.*2014b.*Measuring/);
  assert.equal(JSON.parse(out('csl',[second]).text)[0].id,JSON.parse(out('csl',[en,second]).text)[1].id);
});
test('incomplete entries retain raw evidence, and untrusted content stays inert',()=>{
  const raw={id:'2',raw:'An incomplete book entry.'};
  assert.match(out('gb',[raw]).text,/incomplete book/);
  assert.match(out('ris',[raw]).text,/N1  - An incomplete book entry/);
  assert.doesNotMatch(out('bibtex',[raw]).text,/@article/);
  assert.ok(out('gb',[raw]).warnings.length);
  const unsafe={...en,title:'<img onerror=x>\nER  - fake',authors:[{literal:'Study & Research Group'}]};
  assert.doesNotMatch(out('apa',[unsafe]).html,/<img/);
  assert.equal(out('ris',[unsafe]).text.match(/^ER  -/gm).length,1);
  assert.match(out('bibtex',[unsafe]).text,/\{Study \\& Research Group\}/);
});
