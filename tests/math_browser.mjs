import assert from 'node:assert/strict';
import {writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';

export async function checkMath({evaluate, call, size, wait}, mode) {
  await wait('!!document.querySelector("#source-E001 .katex math")');
  const tex = await evaluate('document.querySelector(".equation-tex").dataset.latex');
  assert.match(tex,/\\boldsymbol/);
  assert.equal(await evaluate('document.querySelector(".equation-number").textContent'), '(1)');
  assert.equal(await evaluate('NatureReader.plainText(document.querySelector(".equation-tex"))'), tex);
  assert.ok(await evaluate('!!document.querySelector("#source-E001 math msup") && !!document.querySelector("#source-E001 math msub")'));
  for (const width of [1440,390]) {
    await size(width,900);
    await evaluate('document.querySelector("#source-E001").scrollIntoView({block:"center",behavior:"instant"})');
    await evaluate('document.fonts.ready.then(()=>true)');
    await delay(320);
    const fonts = await evaluate('[...document.fonts].filter(f=>f.family.includes("KaTeX") && f.status==="loaded").map(f=>f.family)');
    assert.ok(fonts.includes('KaTeX_Main') && fonts.includes('KaTeX_Math'),JSON.stringify(fonts));
    const layout = await evaluate(`(()=>{
      const row=document.querySelector("#source-E001"), m=row.querySelector(".reader-math");
      const n=row.querySelector(".equation-number").getBoundingClientRect(), r=row.getBoundingClientRect();
      const parts=[...m.querySelectorAll(".katex-display")].map(el=>el.getBoundingClientRect());
      return {overflow:m.scrollWidth-m.clientWidth, number:n.left>=m.getBoundingClientRect().right-1 && n.right<=r.right,
        wrapped:parts.length===2 && parts[1].top>=parts[0].bottom,
        clip:{x:Math.floor(r.x)-6,y:Math.floor(r.y)-6,width:Math.ceil(r.width)+12,height:Math.ceil(r.height)+12,scale:2}};
    })()`);
    if(process.env.READER_MATH_SHOTS){
      const shot=await call('Page.captureScreenshot',{format:'png',...(width>400 ? {clip:layout.clip} : {}),captureBeyondViewport:false});
      await writeFile(join(process.env.READER_MATH_SHOTS,mode+'-'+width+'.png'),Buffer.from(shot.data,'base64'));
    }
    assert.ok(layout.overflow<=1 && layout.number,JSON.stringify(layout));
    assert.equal(layout.wrapped,width===390);
  }
  await size(1440,960);
  const sample=String.raw`$x$ and \(y_i^2\), $$\frac{a}{b}$$ and \[\sqrt{2}\]. Invalid \(\notARealCommand{x}\).`;
  const result=await evaluate('(()=>{const p=document.createElement("p");p.textContent='+JSON.stringify(sample)+';NatureReader.renderMathIn(p);return [p.querySelectorAll(".katex").length,NatureReader.plainText(p)]})()');
  assert.deepEqual(result,[4,sample]);
  if(mode==='hosted'){
    // Resize and scroll both dismiss the selection toolbar. Let layout settle before selecting.
    await evaluate('document.querySelector("#source-E001").scrollIntoView({block:"center",behavior:"instant"})');
    await evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(resolve))))');
    await evaluate('(()=>{const eq=document.querySelector("#source-E001 .katex-html");const r=document.createRange();r.selectNodeContents(eq);getSelection().removeAllRanges();getSelection().addRange(r);eq.dispatchEvent(new MouseEvent("mouseup",{bubbles:true}))})()');
    await wait('!document.querySelector("#selection-pop").hidden');
    await evaluate('document.querySelector("[data-sel-action=ask]").click()');
    assert.equal(await evaluate('document.querySelector("#agent-excerpt").textContent'),tex);
    await evaluate('getSelection().removeAllRanges();document.querySelector("#agent-detach").click()');
  }
  console.log(mode+' math, fonts, mobile fit, original TeX and invalid-input fallback passed.');
}
