import assert from 'node:assert/strict';
import {checkChat} from './chat_browser.mjs';
import {checkLibrary} from './library_browser.mjs';
import {checkMath} from './math_browser.mjs';
import { tmpdir } from 'node:os';
import { once } from 'node:events';
import { spawn, execFileSync } from 'node:child_process';
import { mkdtemp, readFile, realpath, rm } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const chrome = process.argv[2];
assert.ok(chrome, 'Pass the Chrome or Chromium executable path.');
const temp = await realpath(tmpdir());
const scratch = await mkdtemp(join(temp, 'nature-figure-test-'));
// Use the same image ID in two papers, and exercise the horizontal bar renderer.
execFileSync(process.env.PYTHON || 'python', ['-B', '-X', 'utf8', '-c', `
import sys
from pathlib import Path
sys.path.insert(0, 'skills/nature-browser-reader/scripts')
import render_reader as r
p = Path('demo')
source = r.read_object(p / 'source_map.json')
source['paper'].update(title='Second sample', title_zh='第二篇示例')
guide = r.read_object(p / 'guide.json')
guide['visuals'][2]['chart']['type'] = 'bar'
Path(sys.argv[1]).write_text(r.render_reader(source, guide, p), encoding='utf8')
`, join(scratch, 'second.html')], {cwd:root, windowsHide:true});
const profile = await mkdtemp(join(scratch, 'chrome-profile-'));
const browser = spawn(chrome, [
  '--headless=new', '--disable-background-networking', '--no-first-run', '--remote-debugging-port=0',
  `--user-data-dir=${profile}`, 'about:blank',
], { stdio: 'ignore', windowsHide: true });

let socket;
try {
  let debugPort;
  for (let count = 0; count < 60 && !debugPort; count++) {
    try {
      debugPort = (await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n')[0];
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
      await delay(100);
    }
  }
  assert.ok(debugPort, 'Headless Chrome created a debugging endpoint');
  const tabs = await fetch(`http://127.0.0.1:${debugPort}/json/list`).then(response => response.json());
  socket = new WebSocket(tabs.find(tab => tab.type === 'page').webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    socket.addEventListener('open', resolve, { once: true });
    socket.addEventListener('error', reject, { once: true });
  });
  let nextId = 0;
  const pending = new Map();
  socket.addEventListener('message', event => {
    const message = JSON.parse(event.data);
    if (!pending.has(message.id)) return;
    const { resolve, reject } = pending.get(message.id);
    pending.delete(message.id);
    if (message.error) reject(new Error(message.error.message));
    else resolve(message.result);
  });
  const call = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++nextId;
    pending.set(id, { resolve, reject });
    socket.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async expression => {
    const result = await call('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
    return result.result.value;
  };
  const click = async selector => {
    const { x, y } = await evaluate(`(() => {
      const link = document.querySelector(${JSON.stringify(selector)});
      link.scrollIntoView({ block: 'nearest' });
      const rect = link.getBoundingClientRect();
      return { x: rect.x + rect.width / 2, y: rect.y + rect.height / 2 };
    })()`);
    await call('Input.dispatchMouseEvent', { type: 'mousePressed', button: 'left', x, y, clickCount: 1 });
    await call('Input.dispatchMouseEvent', { type: 'mouseReleased', button: 'left', x, y, clickCount: 1 });
    await evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))');
  };
  const demo=resolve(root,'demo');
  const errors=[];
  socket.addEventListener('message',e=>{const m=JSON.parse(e.data);if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.exception?.description)});
  await call('Runtime.enable');await call('Page.enable');await call('Network.enable');
  await call('Network.setBlockedURLs',{urls:['https://*']});
  const size=(width,height)=>call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
  await size(1450,970);
  const wait=async (expr)=>{for(let i=0;i<80;i++){try{if(await evaluate(expr))return}catch{}await delay(80)}throw Error(expr+' '+JSON.stringify(errors)+' '+await evaluate('document.body.innerText.slice(-700)'))};
  const go=async url=>{await call('Page.navigate',{url});await wait('location.href.startsWith('+JSON.stringify(url.split('#')[0])+') && !!document.querySelector("#figure-library")');await delay(350)};
  const url=n=>pathToFileURL(join(demo,n)).href;
  const fill=(s,v)=>evaluate('(()=>{let e=document.querySelector('+JSON.stringify(s)+');e.value='+JSON.stringify(v)+';e.dispatchEvent(new Event("input",{bubbles:true}));e.dispatchEvent(new Event("change",{bubbles:true}))})()');
  const count=async n=>wait('document.querySelectorAll(".fg-card").length==='+n);
  const saved=async n=>wait('!document.querySelector("#figure-detail").open && document.querySelector("#figure-library-open").innerText.endsWith("'+n+'")');
  await go(url('reader.html'));
  await checkMath({evaluate,call,size,wait},'offline');
  // Exercise real browser downloads in the disposable profile. Capture clipboard
  // payloads in the page so the test never replaces the user's clipboard.
  await call('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:scratch});
  async function downloaded(name) {
    for (let i=0;i<80;i++) {
      try { return await readFile(join(scratch,name),'utf8'); }
      catch (e) { if(e.code!=='ENOENT') throw e; await delay(75); }
    }
    throw Error('Download missing: '+name);
  }
  await click('#paper-export .ce-quick');
  assert.match(await downloaded('paper-ris.ris'),/Ada/);
  await click('#source-S002 [data-cites="3"]');
  await click('#panel-refs .ce-more');
  await fill('#ce-format','apa');
  assert.ok(await evaluate('document.querySelector(".ce-preview").textContent.includes("黄玉龙")'));
  await fill('#ce-language','english');
  assert.ok(await evaluate('document.querySelector(".ce-preview").textContent.includes("Huang, Y.-L.")'));
  await evaluate('Object.defineProperty(navigator,"clipboard",{value:{write:async items=>{window.clip=items[0]}}})');
  await click('.ce-actions button:first-child');
  assert.match(await evaluate('window.clip.getType("text/html").then(b=>b.text())'),/<i>Journal of Unmanned Undersea Systems, 27<\/i>/);
  await fill('#ce-scope','all');
  await fill('#ce-language','original');
  await click('.ce-actions button:nth-child(2)');
  assert.match(await downloaded('references-3-apa.rtf'),/\\u-?\d+\?/);
  await fill('#ce-format','gb');
  await fill('#ce-language','parallel');
  await click('.ce-actions .primary-button');
  assert.match(await downloaded('references-3-gb.txt'),/\[3\] 黄玉龙.*\nHuang Y L/);
  await fill('#ce-format','ris');
  await click('.ce-actions .primary-button');
  assert.equal((await downloaded('references-3-ris.ris')).match(/^TY  - JOUR/gm).length,3);
  await fill('#ce-format','bibtex');
  await click('.ce-actions .primary-button');
  assert.match(await downloaded('references-3-bibtex.bib'),/水下无人系统学报/);
  await fill('#ce-format','endnote');
  await click('.ce-actions .primary-button');
  assert.match(await downloaded('references-3-endnote.enw'),/%R 10.1109\/JOE.2013.2278891/);
  await fill('#ce-scope','some');
  await fill('#ce-format','csl');
  await click('.ce-actions .primary-button');
  const selected=JSON.parse(await downloaded('reference-3-csl.json'));
  assert.equal(selected.length,1);
  assert.equal(selected[0].page,'232–253');
  await click('.ce-head button');
  assert.ok(await evaluate('document.querySelector("#panel-refs .ce-quick").textContent.includes("CSL-JSON")'));
  await click('.ref-close');
  console.log('Paper, single, selected and batch downloads plus rich clipboard payload passed.');
  await click('#tab-visuals');
  await click('#source-S002 .ref-marker');
  await wait('!document.querySelector("#panel-refs").hidden && document.querySelector(".ref-authors").textContent.includes("Liam Paull")');
  assert.equal(await evaluate('document.querySelector(".ref-links a").href'),'https://doi.org/10.1109/JOE.2013.2278891');
  assert.ok(await evaluate('document.querySelector(".ref-why").textContent.includes("屏幕")'));
  await click('.ref-close');
  assert.ok(await evaluate('!document.querySelector("#panel-visuals").hidden'));
  await click('#translation-S002 [data-cites="1 2"]');
  await click('.ref-group button:last-child');
  assert.ok(await evaluate('document.querySelector(".ref-links a[href$=\'.pdf\']").rel.includes("noopener")'));
  await size(390,844);
  await wait('document.documentElement.classList.contains("sheet-open") && document.querySelector(".ref-why").textContent.includes("调整路线")');
  await size(1450,970);
  await click('[data-set-language="en"]');
  assert.ok(await evaluate('document.querySelector(".ref-question").textContent.includes("Why cite [2]")'));
  await click('.ref-links a[href="#source-R002"]');
  await wait('location.hash==="#source-R002"');
  await click('#tab-refs');
  await fill('#panel-refs input','Paull');
  assert.equal(await evaluate('document.querySelectorAll(".ref-index-item").length'),1);
  await click('[data-set-language="bi"]');
  await size(390,844);
  await go(url('reader.html')+'#ref-2');
  await wait('document.documentElement.classList.contains("sheet-open") && !!document.querySelector(".ref-answer")');
  await delay(350);
  await click('.ref-group button:first-of-type');
  assert.ok(await evaluate('document.querySelector(".ref-why").textContent.includes("屏幕")'));
  await click('.ref-group button:last-child');
  assert.ok(await evaluate('!document.querySelector("#panel-refs").hidden && document.querySelector(".ref-why").textContent.includes("调整路线")'));
  assert.ok(await evaluate('document.querySelector("#panel-refs").scrollWidth<=document.querySelector("#panel-refs").clientWidth+1'));
  await click('.ref-close');
  assert.ok(await evaluate('!document.documentElement.classList.contains("sheet-open")'));
  await size(1450,970);
  await call('Page.navigate',{url:'about:blank'});
  console.log('Bilingual references, grouped citations, links, search, panel restore and mobile passed.');
  await go(url('reader.html')+'#paper-figures');
  await count(6);
  await wait('document.querySelector(".fg-thumb img")?.naturalWidth>0 && document.querySelector(".fg-thumb svg rect")');

  await click('.fg-thumb');await wait('document.querySelector("#figure-detail").open');
  await click('.fg-chips button:first-child');await click('.fg-chips button:nth-child(3)');
  await fill('#fg-extra','低饱和，时间轴');await fill('#fg-note','用浅色底标出缺测时段');
  await click('.fg-view .fg-line button');assert.ok(await evaluate('document.querySelector(".fg-art").scrollWidth>document.querySelector(".fg-art").clientWidth'));await click('.fg-view .fg-line button');
  await click('.fg-foot .fg-primary');await saved(1);
  await click('.fg-card:nth-child(3) .fg-title');
  await click('.fg-chips button:nth-child(4)');await click('.fg-foot .fg-primary');await saved(2);
  await click('.fg-card:nth-child(4) .fg-title');await click('.fg-foot .fg-primary');await saved(3);
  await click('#figure-library .fg-close');
  await click('#block-S013 .fg-save');await click('.fg-foot .fg-primary');await saved(4);
  await click('#figure-F001 img');await click('.fg-light button');assert.equal(await evaluate('document.querySelector("#fg-note").value'),'用浅色底标出缺测时段');
  await evaluate('(()=>{let e=document.querySelector("#fg-type");e.selectedIndex=e.options.length-1;e.dispatchEvent(new Event("change"))})()');await fill('#fg-custom','中断示意');await click('.fg-foot .fg-primary');await saved(4);
  console.log('Saved original, table, column and stacked. Editing from lightbox works.');
  const second=pathToFileURL(join(scratch,'second.html')).href;
  await go(second);await click('#tab-visuals');await click('#paper-figures-open');
  await click('.fg-card:nth-child(3) .fg-title');await click('.fg-foot .fg-primary');await saved(5);
  await go(url('index.html'));await click('#figure-library-open');await count(5);
  await wait('document.querySelector(".fg-thumb .plot-bar")?.style.width && document.querySelector(".fg-thumb .seg")?.style.width && document.querySelector(".fg-thumb img")?.naturalWidth>0');
  assert.equal(await evaluate('document.querySelector(".fg-summary").textContent'),'2 篇论文 · 5 项');
  assert.ok(await evaluate('Math.max(...[...document.querySelectorAll(".fg-thumb rect.bar")].map(e=>e.getBoundingClientRect().height))>60'));
  await fill('.fg-filters select','中断示意');await count(1);await fill('.fg-filters select','');
  await fill('.fg-filters select:nth-child(3)','annotation');await count(1);await fill('.fg-filters select:nth-child(3)','');
  await fill('.fg-filters input','缺测时段');await count(1);await click('.fg-title');
  await click('.fg-links a');await wait('location.hash==="#source-C001" && document.querySelector("#block-C001.is-current")');
  console.log('Cross-paper shelf, custom category, tags, note search, and source jump passed.');
  await click('[data-set-language="en"]');await click('#more-toggle');await click('[data-set-theme="night"]');await wait('document.documentElement.dataset.theme==="night"');if(await evaluate('!document.querySelector("#more-menu").hidden'))await click('#more-toggle');await click('#tab-visuals');await click('#figure-library-open');
  await count(5);assert.equal(await evaluate('document.querySelector("#figure-library h2").textContent'),'Figure library');
  await size(390,844);await delay(300);
  await click('.fg-title');await delay(100);
  assert.ok(await evaluate('[...document.querySelectorAll("dialog[open]")].every(d=>d.scrollWidth<=d.clientWidth+1)'));

  await click('#figure-detail .fg-close');
  await size(1400,900);
  await evaluate('window.savedBlob=null; const create=URL.createObjectURL.bind(URL); URL.createObjectURL=b=>{window.savedBlob=b;return create(b)};document.addEventListener("click",e=>{if(e.target.download)e.preventDefault()})');
  await click('.fg-transfer button');await wait('!!window.savedBlob');
  assert.ok(await evaluate('savedBlob.text().then(t=>JSON.parse(t).items.length===5 && !t.includes("file:///"))'));
  await evaluate('window.confirm=()=>true');await click('.fg-title');await click('.fg-remove');await saved(4);
  const imp=async mutate=>{await evaluate('(async()=>{const obj=JSON.parse(await savedBlob.text());'+mutate+';const dt=new DataTransfer();dt.items.add(new File([JSON.stringify(obj)],"backup.json",{type:"application/json"}));const input=document.querySelector(".fg-transfer input");input.files=dt.files;input.dispatchEvent(new Event("change"))})()')};
  await imp('obj.items.find(x=>x.entry.kind==="chart").media=["script",{},["alert(1)"]]');
  await wait('document.querySelector(".fg-status").textContent.includes("Import failed")');await count(4);
  await imp('');await wait('document.querySelector(".fg-status").textContent.includes("Imported 1")');await count(5);
  console.log('Mobile English dark mode, remove, backup, safe restore and duplicate handling passed.');
  await checkLibrary({root,scratch,go,click,fill,wait,evaluate,size,call});
  await checkChat({root,scratch,go,click,fill,wait,evaluate,size,call});
  assert.deepEqual(errors,[]);
} finally {
  if (socket) socket.close();
  if (browser.exitCode === null && browser.signalCode === null) {
    const done = once(browser,'exit');
    browser.kill();
    await done;
  }
  const dir = await realpath(scratch);
  assert.equal(dirname(dir),temp);
  assert.ok(dir === scratch && dir.startsWith(join(temp,'nature-figure-test-')));
  await rm(dir,{recursive:true,maxRetries:6,retryDelay:200});
}
