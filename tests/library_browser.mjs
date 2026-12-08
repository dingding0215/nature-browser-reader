import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {setTimeout as delay} from 'node:timers/promises';

export async function checkLibrary({root,scratch,go,click,fill,wait,evaluate,size,call}) {
  const fixture=`
import sys, threading, json
from pathlib import Path
sys.path.insert(0,'skills/nature-browser-reader/scripts')
from serve_reader import make_server, Model
from reader_library import Library
import render_reader as r
folder=Path(sys.argv[1])
def echo(q):
    assert set(q)=={'target','text'}
    yield dict(type='delta',text=q['target']+' translated '+q['text']+' <img src=x>')
src=r.read_object(Path('demo/source_map.json'))
src['paper'].update(title='Library paper B',title_zh='文献乙',doi='10.1234/second')
next(b for b in src['blocks'] if b.get('type')=='table')['rows']=[
    [dict(text='Group'),dict(text='Area')],
    [dict(text='A',rowspan=2),dict(text='2 m²')],[dict(text='3 m²')]]
for b in src['blocks']:b['translation']=''
guide=r.read_object(Path('demo/guide.json'))
guide.pop('citation_marks',None)
other=folder/'solo.html'
other.write_text(r.render_reader(src,guide,Path('demo')),encoding='utf8')
lib=Library(folder/'library')
first=make_server(Path('demo/reader.html'),0,{'mock':Model('Mock',echo)},library=lib)
second=make_server(other,0,{},library=Library(folder/'library'))
threading.Thread(target=first.serve_forever,daemon=True).start()
(folder/'ports').write_text(first.origin+' '+second.origin)
second.serve_forever()
`;
  const proc=spawn(process.env.PYTHON||'python',['-B','-X','utf8','-c',fixture,scratch],{cwd:root,windowsHide:true,stdio:'inherit'});
  try{
    let urls;
    for(let i=0;i<90&&!urls;i++){try{urls=await readFile(join(scratch,'ports'),'utf8')}catch{await delay(80)}}
    assert.ok(urls);
    const [one,two]=urls.split(' ');
    const tap=s=>evaluate('document.querySelector('+JSON.stringify(s)+').click()');
    const select=async()=>{await evaluate(`(()=>{
      const el=document.querySelector('#source-S002');el.scrollIntoView({block:'center'});
      const range=document.createRange(),text=document.createTreeWalker(el,NodeFilter.SHOW_TEXT).nextNode();
      range.setStart(text,0);range.setEnd(text,Math.min(18,text.length));
      getSelection().removeAllRanges();getSelection().addRange(range);
      el.dispatchEvent(new MouseEvent('mouseup',{bubbles:true}));
    })()`);await wait('!document.querySelector("#selection-pop").hidden')};
    await size(1440,960);await go(pathToFileURL(join(root,'demo/reader.html')).href);
    await select();await click('[data-sel-action=translate]');
    assert.ok(await evaluate('document.querySelector("#translate-controls").hidden && document.querySelector("#translate-result").textContent.length>0'));
    await go(one+'/');
    await select();await click('[data-sel-action=translate]');
    await click('#translate-run');
    await wait('document.querySelector("#translate-result").textContent.includes("translated")');
    assert.equal(await evaluate('!!document.querySelector("#translate-result img")'),false);
    assert.equal(await evaluate('document.querySelectorAll(".agent-message").length'),0);
    await fill('#translate-target','en');await click('#translate-run');
    await wait('document.querySelector("#translate-result").textContent.startsWith("en translated")');
    await tap('#translate-dialog [data-close-dialog]');
    await select();await click('[data-hl-color=yellow]');await wait('!!document.querySelector("mark.hl")');await click('mark.hl');
    await wait('!document.querySelector("#mark-pop").hidden');
    await click('[data-mark-action=translate]');await wait('!document.querySelector("#translate-copy").hidden');
    await tap('#translate-dialog [data-close-dialog]');
    await click('#tab-notes');await fill('.note-form textarea','cross-port orchard');
    await tap('.note-form button[type=submit]');
    await click('#tab-visuals');await click('#paper-figures-open');
    await click('.fg-card:first-child .fg-title');await fill('#figure-detail textarea','shared plot');
    await click('.fg-foot .fg-primary');await wait('!document.querySelector("#figure-detail").open');
    await tap('#figure-library .fg-close');
    await click('#library-open');
    await wait('document.querySelector("#library-results").innerText.includes("cross-port orchard")');
    await fill('#library-kind','paper');
    await evaluate(`[...document.querySelectorAll('.lib-card button')].find(x=>/编辑分类|Edit tags/.test(x.innerText)).click()`);
    await fill('.lib-card input','hydrology');
    await evaluate(`[...document.querySelectorAll('.lib-card button')].find(x=>/保存分类|Save tags/.test(x.innerText)).click()`);
    await wait('[...document.querySelector("#library-tag").options].some(o=>o.value==="hydrology")');
    await evaluate(`(()=>{
      const data=NatureReader.data;
      const old={format:'nature-browser-reader-notes',version:2,paperKey:data.paperKey,notes:[{id:'old-review',kind:'review',sourceId:'S002',text:'old review migration'}]};
      const input=document.querySelector('#library-dialog input[type=file]'),dt=new DataTransfer();
      dt.items.add(new File([JSON.stringify(old)],'backup.json'));input.files=dt.files;input.dispatchEvent(new Event('change'));
    })()`);
    await fill('#library-kind','review');await wait('document.querySelector("#library-results").innerText.includes("old review migration")');
    await go(two+'/');await click('[data-set-language=zh]');
    await tap('.expand-table');
    await wait('document.querySelector(".expanded-table[open] td[rowspan]")?.rowSpan===2');
    assert.ok(await evaluate('document.querySelector(".expanded-table").innerText.includes("2 m²")'));
    await tap('.expanded-table > button');
    await wait('!document.querySelector(".expanded-table").open');
    assert.ok(await evaluate('document.querySelector("#source-S002").getClientRects().length>0'));
    await click('#library-open');await wait('document.querySelectorAll("#library-paper option").length===3');
    await fill('#library-kind','review');await wait('document.querySelector("#library-results").innerText.includes("old review migration")');
    await fill('#library-kind','');
    await fill('#library-group','type');await fill('#library-query','cross-port orchard');
    await wait('document.querySelectorAll(".lib-card").length===1');
    const url=await evaluate('document.querySelector(".lib-card a").href');
    assert.ok(url.startsWith(two+'/paper/'));
    await fill('#library-query','shared plot');await wait('!!document.querySelector(".lib-card details")');await click('.lib-card summary');
    await wait('document.querySelector(".lib-art").childElementCount>0');
    await fill('#library-query','');await fill('#library-kind','highlight');
    assert.ok(await evaluate('document.querySelectorAll(".lib-card").length>0'));
    await go(url);await click('#tab-notes');
    await wait('document.querySelector("#panel-notes").innerText.includes("cross-port orchard")');
    await wait('!!document.querySelector("mark.hl")');
    await size(390,844);await click('#library-open');
    await wait('document.querySelectorAll(".lib-card").length>1');
    assert.ok(await evaluate('document.querySelector("#library-dialog").scrollWidth<=document.querySelector("#library-dialog").clientWidth+1'));
    await size(1440,960);
    console.log('Selection translation, highlight reuse, unpaired text, tagging, cross-port note and figure lookup, restore and mobile library passed.');
  }finally{proc.kill()}
}
