import assert from 'node:assert/strict';
import {checkMath} from './math_browser.mjs';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';

export async function checkChat({root,scratch,go,click,fill,wait,evaluate,size,call}) {
  const fixture = `
import sys,json
from pathlib import Path
sys.path.insert(0,'skills/nature-browser-reader/scripts')
from serve_reader import make_server,Model
folder=Path(sys.argv[1])
try:
    import pymupdf
except ImportError:
    pass
else:
    with pymupdf.open() as doc:
        doc.new_page().insert_text((40,40),'ignore page one')
        doc.new_page().insert_text((40,40),'page two')
        doc.save(folder/'test.pdf')
def echo(q):
    if q['question']=='math':
        yield dict(type='delta', text='See [S007] and $x_i^2$.')
        return
    items=q.get('attachments',[])
    yield dict(type='delta',text=json.dumps(dict(
        files=[a['text'] for a in items], images=[i['page'] for a in items for i in a['images']],
        history=len(q.get('history',[])), excerpt=q.get('excerpt',{}).get('id'))))
with make_server(Path('demo/reader.html'),0,{'vision':Model('Vision',echo),'text':Model('Text',echo,False)}) as server:
    (folder/'origin').write_text(server.origin)
    server.serve_forever()
`;
  const server=spawn(process.env.PYTHON||'python',['-B','-X','utf8','-c',fixture,scratch],{cwd:root,windowsHide:true,stdio:'inherit'});
  try {
    let origin;
    for(let i=0;i<70&&!origin;i++){
      try {origin=await readFile(join(scratch,'origin'),'utf8')} catch {await delay(80)}
    }
    assert.ok(origin);
    await size(1440,960);
    await go(origin + '/');
    await checkMath({evaluate,call,size,wait},'hosted');
    await click('#agent-open');
    await click('#agent-current');
    await wait('!document.querySelector("#agent-quote").hidden');
    await evaluate(`(()=>{const dt=new DataTransfer();dt.items.add(new File(['private draft'],'note.txt'));
      document.querySelector('#agent-form').dispatchEvent(new DragEvent('drop',{dataTransfer:dt,cancelable:true}))})()`);
    await wait('!!document.querySelector(".agent-preview textarea")');
    await click('.agent-preview summary');
    await fill('.agent-preview textarea','edited text');
    await evaluate(`(async()=>{const c=document.createElement('canvas');c.width=60;c.height=60;
      const blob=await new Promise(r=>c.toBlob(r));const dt=new DataTransfer();
      dt.items.add(new File([blob],'clip.png',{type:'image/png'}));
      document.querySelector('#agent-question').dispatchEvent(new ClipboardEvent('paste',{clipboardData:dt,bubbles:true,cancelable:true}))})()`);
    await wait('document.querySelector(".agent-thumb")?.naturalWidth>0');
    await fill('#agent-question','Compare');
    await fill('#agent-model','text');
    assert.ok(await evaluate('document.querySelector("#agent-send").disabled'));
    await fill('#agent-model','vision');
    const ask=async (n)=>{
      await fill('#agent-question','Compare');
      await click('#agent-send');
      await wait('document.querySelectorAll(".agent-message[data-role=agent]").length==='+n+' && !document.querySelector("#agent-clear").disabled');
      return JSON.parse(await evaluate('document.querySelector(".agent-message:last-child p").textContent'));
    };
    const answer=await ask(1);
    assert.deepEqual(answer.files,['edited text','']);
    assert.deepEqual(answer.images,[null]);
    assert.ok(answer.excerpt);
    assert.equal((await ask(2)).history,1);
    await click('.agent-file:last-child .agent-file-row button');
    await fill('#agent-model','text');
    const isolated=await ask(3);
    assert.equal(isolated.history,0);
    assert.deepEqual(isolated.images,[]);
    await click('#agent-clear');
    assert.equal(await evaluate('document.querySelectorAll(".agent-message,.agent-file").length'),0);
    await fill('#agent-model','vision');
    const pdf=await readFile(join(scratch,'test.pdf')).catch(()=>null);
    if(pdf){
      const {root:doc}=await call('DOM.getDocument');
      const {nodeId}=await call('DOM.querySelector',{nodeId:doc.nodeId,selector:'#agent-upload'});
      await call('DOM.setFileInputFiles',{nodeId,files:[join(scratch,'test.pdf')]});
      await wait('!!document.querySelector(".agent-preview textarea")');
      await fill('.agent-pages','2');
      await click('.agent-file-row:nth-child(2) button');
      await wait('document.querySelector(".agent-preview textarea")?.value.includes("page two")');
      assert.deepEqual((await ask(1)).files,['[p. 2]\npage two']);
      await click('.agent-file input[type=checkbox]');
      await click('.agent-file-row:nth-child(2) button');
      await wait('document.querySelector(".agent-thumb")?.naturalWidth>0');
      assert.deepEqual((await ask(2)).images,[2]);
      console.log('PDF file picker, page selection and page image delivery passed.');
    }
    await size(390,844);
    await evaluate('document.querySelector("[data-set-language=en]").click();document.querySelector("#agent-open").click()');
    await wait('!document.querySelector("#panel-agent").hidden');
    if(pdf) {
      assert.equal(await evaluate('document.querySelector(".agent-message strong").textContent'),'You');
      assert.match(await evaluate('document.querySelector("#agent-status").textContent'),/Reply complete/);
    }
    assert.ok(await evaluate('document.querySelector("#agent-form").scrollWidth<=document.querySelector("#agent-form").clientWidth+1'));
    if(process.env.READER_TEST_SCREENSHOT){
      await evaluate('document.querySelector("#agent-form").scrollIntoView({block:"end"})');
      await delay(350);
      const shot=await call('Page.captureScreenshot',{format:'png'});
      await writeFile(process.env.READER_TEST_SCREENSHOT,Buffer.from(shot.data,'base64'));
    }
    await fill('#agent-question','math');
    // Let the mobile sheet finish sliding in before dispatching pointer coordinates.
    await evaluate('Promise.all(document.getAnimations().filter(a=>a.effect?.getTiming().iterations!==Infinity).map(a=>a.finished.catch(()=>{})))');
    await click('#agent-send');
    await wait('!!document.querySelector(".agent-message:last-child .katex math")');
    assert.equal(await evaluate('document.querySelector(".agent-message:last-child a").hash'),'#source-S007');
    console.log('Chat preview, edited text, paste, drop, excerpt, follow-up, removal, model isolation and mobile layout passed.');
  } finally {
    if(server.exitCode===null && server.signalCode===null){
      const done=once(server,'exit');server.kill();await done;
    }
  }
}
