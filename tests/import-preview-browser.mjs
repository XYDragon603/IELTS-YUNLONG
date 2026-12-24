import { spawn } from 'node:child_process';
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

const sleep = ms => new Promise(r => setTimeout(r, ms));
const chrome = process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const out = path.resolve('artifacts');
await mkdir(out, { recursive: true });
await writeFile(path.join(out,'c11-template-regression.json'),JSON.stringify({status:'running',startedAt:new Date().toISOString(),pid:process.pid}));
const port=process.env.TEST_PORT||'4174',origin=`http://127.0.0.1:${port}`;
const debugPort=10000+process.pid%40000;
const server=spawn(process.execPath,['backend/server.js'],{env:{...process.env,PORT:port},windowsHide:true,stdio:'ignore'});
const child = spawn(chrome, ['--headless=new', '--no-first-run', '--no-default-browser-check', `--remote-debugging-port=${debugPort}`, `--user-data-dir=${path.resolve(`.chrome-import-preview-${process.pid}-profile`)}`, '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required', 'about:blank'], { windowsHide: true, stdio: 'ignore' });
let launchError;
child.on('error', e => { launchError = e; });
let ws,closeBrowser;
try {
  let tab;
  for (let i = 0; i < 80; i++) {
    if (launchError) throw launchError;
    try { tab = (await (await fetch(`http://127.0.0.1:${debugPort}/json`)).json()).find(t => t.type === 'page'); if (tab) break; } catch {}
    await sleep(150);
  }
  if (!tab) throw new Error('Chrome did not start');
  ws = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  let sequence = 0;
  const pending = new Map(), errors = [];
  ws.onmessage = ({ data }) => {
    const message = JSON.parse(data);
    if (message.id) { const p = pending.get(message.id); if (p) { pending.delete(message.id); message.error ? p.reject(new Error(message.error.message)) : p.resolve(message.result); } }
    if (message.method === 'Runtime.exceptionThrown') errors.push(message.params.exceptionDetails.text + ': ' + (message.params.exceptionDetails.exception?.description || ''));
  };
  ws.onclose = event => { for (const p of pending.values()) p.reject(new Error(`Chrome connection closed: ${event.code} ${event.reason}`)); pending.clear(); };
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++sequence;
    const timer = setTimeout(() => { pending.delete(id); reject(new Error('CDP timeout: ' + method)); }, 12000);
    pending.set(id, { resolve: value => { clearTimeout(timer); resolve(value); }, reject: error => { clearTimeout(timer); reject(error); } });
    ws.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async expression => {
    const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true, userGesture: true });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
    return result.result.value;
  };
  closeBrowser=()=>send('Browser.close');
  const waitFor = async expression => {
    for (let i = 0; i < 120; i++) {
      try { if (await evaluate(expression)) return; }
      catch(error) { if(!/navigated or closed|Cannot find context|Execution context was destroyed/.test(error.message))throw error; }
      await sleep(100);
    }
    throw new Error('Timed out: ' + expression);
  };
  const click = selector => evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
  const reload = async selector => {
    await evaluate('window.__reloadMarker=true');
    await send('Page.reload');
    await waitFor(`!window.__reloadMarker && document.readyState==='complete' && Boolean(document.querySelector(${JSON.stringify(selector)}))`);
  };
  const screenshot = async name => { const result = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true }); await writeFile(path.join(out, name), Buffer.from(result.data, 'base64')); };
  await send('Page.enable'); await send('Runtime.enable');
  await send('Network.enable');await send('Network.setCacheDisabled',{cacheDisabled:true});
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1100, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', {url:origin+'/favicon.svg'});
  await waitFor('location.pathname==="/favicon.svg"');
  await evaluate('localStorage.removeItem("ielts-c18-t1-import-preview-v1");localStorage.removeItem("ielts-c14-t1-import-preview-v1");localStorage.removeItem("ielts-review-v1")');
  await send('Page.navigate', {url:origin+'/import-preview.html'});
  await waitFor('Boolean(document.querySelector("#submit-preview"))');
  assert.equal(await evaluate('document.querySelectorAll(".study-question, .layout-blank").length'),10);
  await waitFor('document.querySelector("audio").readyState >= 1');
  await evaluate('document.querySelector("audio").currentTime=12');
  await evaluate('const input=document.querySelector("[data-response=q1]"); input.value="example"; input.dispatchEvent(new Event("input",{bubbles:true}))');
  await evaluate(`window.originalAnchorClick=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(){if(this.download&&this.href.startsWith('blob:')){window.exportCapture=null;fetch(this.href).then(r=>r.text()).then(text=>window.exportCapture=text);}else window.originalAnchorClick.call(this);};`);
  await click('#export-preview');await waitFor('Boolean(window.exportCapture)');
  assert.equal(await evaluate('JSON.parse(window.exportCapture).answers.q1'),'example');
  assert.equal(await evaluate('JSON.parse(window.exportCapture).verified'),false);
  await evaluate('HTMLAnchorElement.prototype.click=window.originalAnchorClick');
  await reload('#submit-preview');
  assert.equal(await evaluate('document.querySelector("[data-response=q1]").value'),'example');
  await waitFor('document.querySelector("audio").readyState >= 1');
  assert.ok(await evaluate('document.querySelector("audio").currentTime >= 11'));
  await click('[data-part="2"]');
  assert.ok(await evaluate('document.querySelector(".progress-part.is-current h3 span").textContent.endsWith(" / 10")'));
  assert.equal(await evaluate('document.querySelectorAll(".study-question").length'),9);
  await evaluate('for(const el of [...document.querySelectorAll("[data-response=q14]")].slice(0,3)){el.checked=true;el.dispatchEvent(new Event("input",{bubbles:true}));}');
  assert.equal(await evaluate('document.querySelectorAll("[data-response=q14]:checked").length'),2);
  await click('[data-part="3"]');
  assert.equal(await evaluate('document.querySelectorAll(".study-question").length'),8);
  await click('[data-part="4"]');
  await send('Emulation.setDeviceMetricsOverride', {width:390,height:844,deviceScaleFactor:1,mobile:true});
  assert.equal(await evaluate('document.documentElement.scrollWidth <= innerWidth'),true);
  await click('#submit-preview');
  assert.equal(await evaluate('document.querySelectorAll("#preview-results details").length'),37);
  assert.ok(await evaluate('document.querySelector("#preview-results h2").textContent.includes("/ 40")'));
  const archivedListening=await evaluate(`import('/lib/history-storage.js').then(({decodeHistory})=>{const key='ielts-c18-t1-import-preview-v1-history',entries=decodeHistory(localStorage.getItem(key));if(!entries[0].paper||!entries[0].layouts.length)throw Error('Missing paper/layout snapshot');entries[0].paper.parts[0].questions.find(q=>q.id==='q1').accepted=['SNAPSHOT-KEY'];localStorage.setItem(key,JSON.stringify(entries));return entries[0].id;})`);
  await send('Page.navigate',{url:origin+'/import-preview.html?book=18&test=1&attempt='+archivedListening});
  await waitFor('Boolean(document.querySelector("#preview-results h2"))');
  assert.ok(await evaluate('document.querySelector("#preview-results details").textContent.includes("SNAPSHOT-KEY")'));
  await click('[data-part="1"]');
  assert.equal(await evaluate('document.querySelectorAll(".layout-blank").length'),10);
  assert.ok(await evaluate('[...document.querySelectorAll(".listening-sheet input")].every(el=>el.disabled)'));
  await send('Page.navigate', {url:origin+'/import-preview.html?book=14&test=1'});
  await waitFor('Boolean(document.querySelector("#submit-preview"))');
  await evaluate(`window.originalStorageWrite=Storage.prototype.setItem;Storage.prototype.setItem=function(key,value){if(key==='ielts-c14-t1-import-preview-v1-history')throw Error('simulated quota failure');return window.originalStorageWrite.call(this,key,value);};`);
  await click('#submit-preview');
  assert.ok(await evaluate('Boolean(document.querySelector("#submit-preview"))&&document.querySelector("#preview-status").textContent.includes("提交保存失败")'));
  assert.equal(await evaluate('Boolean(JSON.parse(localStorage.getItem("ielts-c14-t1-import-preview-v1"))?.submitted)'),false);
  await evaluate('Storage.prototype.setItem=window.originalStorageWrite');
  await click('#submit-preview');
  assert.ok(await evaluate('document.querySelectorAll("#preview-results .synonym-note").length > 0'));
  const synonymId=await evaluate('document.querySelector("[data-save-synonym]").dataset.saveSynonym');
  await click('[data-save-synonym]');
  assert.equal(await evaluate(`JSON.parse(localStorage.getItem('ielts-vocabulary-v1')).progress[${JSON.stringify(synonymId)}].starred`),true);
  await click('[data-add-review="q1"]');
  assert.ok(await evaluate('JSON.parse(localStorage.getItem("ielts-review-v1")).items.some(item=>item.id==="c14-t1-listening-q1")'));
  await send('Page.navigate',{url:origin+'/favicon.svg'});
  await waitFor('location.pathname==="/favicon.svg"');
  await evaluate('localStorage.removeItem("ielts-c4-t4-import-preview-v1");localStorage.removeItem("ielts-c8-t1-import-preview-v1");localStorage.removeItem("ielts-practice-v1-c8-t1-reading")');
  await send('Page.navigate',{url:origin+'/import-preview.html?book=4&test=4'});
  await waitFor('document.querySelectorAll("[data-response=q8][data-slot]").length===2');
  await evaluate('for(const [slot,value] of [[0,"music"],[1,"photos"]]){const el=document.querySelector(`[data-response=q8][data-slot="${slot}"]`);el.value=value;el.dispatchEvent(new Event("input",{bubbles:true}));}');
  await reload('#submit-preview');
  assert.equal(await evaluate('document.querySelectorAll("[data-response=q8]")[1].value'),'photos');
  // The transcribed paper keeps its page scan folded for comparison; it loads when opened.
  await evaluate('for(let el=document.querySelector(".practice-asset");el;el=el.parentElement)if(el.tagName==="DETAILS")el.open=true;document.querySelector(".practice-asset").scrollIntoView()');
  await waitFor('document.querySelector(".practice-asset").naturalWidth>300');
  await click('#submit-preview');
  assert.ok(await evaluate('[...document.querySelectorAll("#preview-results summary")].some(el=>el.textContent.includes("Q8–9")&&el.textContent.includes("2 / 2"))'));
  await send('Page.navigate',{url:origin+'/import-preview.html?book=8&test=1'});
  await waitFor('Boolean(document.querySelector("#submit-preview"))');
  await click('[data-part="2"]');
  await evaluate('for(const value of ["C","F","G"]){const el=document.querySelector(`[data-response=q16][value="${value}"]`);if(!el)throw Error("Missing source choice "+value);el.checked=true;el.dispatchEvent(new Event("input",{bubbles:true}));}');
  assert.equal(await evaluate('document.querySelectorAll("[data-response=q16]:checked").length'),3);
  assert.equal(await evaluate('document.querySelector(".progress-part.is-current h3 span").textContent'),'3 / 10');
  await send('Page.navigate',{url:origin+'/practice.html?book=8&test=1&skill=reading'});
  await waitFor('Boolean(document.querySelector("#submit-practice"))');
  await click('[data-reading-panel="article"]');
  await waitFor('document.querySelector("article.practice-paper img")?.naturalWidth>300');
  assert.equal(await evaluate('document.querySelectorAll("article.practice-paper img").length'),2);
  assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true);
  await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
  const sourceView=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
  await writeFile(path.join(out,'c8-original-reading-browser.png'),Buffer.from(sourceView.data,'base64'));
  await send('Page.navigate',{url:origin+'/practice.html?book=10&test=1&skill=reading'});
  await waitFor('Boolean(document.querySelector("#submit-practice"))');
  await click('.practice-tabs [data-index="2"]');
  assert.ok(await evaluate('Boolean(document.querySelector(".practice-editor img[src*=reading-question-source-p22]"))'),'C10 T1 sentence endings must retain the actual original question page');
  assert.equal(await evaluate('Boolean(document.querySelector(".practice-editor img[src*=reading-question-source-p21],.practice-editor img[src*=reading-question-source-p23]"))'),false,'Excluded advertisement pages must never be question continuations');
  await send('Page.navigate',{url:origin+'/practice.html?book=11&test=1&skill=reading'});
  await waitFor('Boolean(document.querySelector("#submit-practice"))');
  await click('.practice-tabs [data-index="1"]');
  assert.ok(await evaluate('Boolean(document.querySelector(".practice-editor img[src*=reading-question-source-p25]"))'),'C11 T1 Falkirk diagram must be visible in the question pane');
  await send('Page.navigate',{url:origin+'/import-preview.html?book=9&test=2'});
  await waitFor('Boolean(document.querySelector("#submit-preview"))');
  await click('[data-part="2"]');
  assert.equal(await evaluate('document.querySelector("[data-response=q11]").tagName'),'INPUT');
  assert.equal(await evaluate('document.querySelector("#preview-content").textContent.includes("seniors")'),false);
  await send('Page.navigate',{url:origin+'/practice.html?book=9&test=1&skill=reading&new=1'});
  await waitFor('Boolean(document.querySelector("#submit-practice"))');
  await click('.practice-tabs [data-index="2"]');
  assert.deepEqual(await evaluate('[...document.querySelectorAll("#question-q40 input[type=radio]")].map(o=>o.value)'),['A','B','C','D']);
  await click('#question-q40 input[value="D"]');
  await evaluate('document.querySelector("#question-q40").parentElement.querySelector("details").open=true');
  await evaluate('const sourceImages=[...document.querySelector("#question-q40").parentElement.querySelectorAll("img")];for(const image of sourceImages)image.loading="eager";sourceImages[0].scrollIntoView({block:"start"});');
  await waitFor('[...document.querySelector("#question-q40").parentElement.querySelectorAll("img")].every(img=>img.complete&&img.naturalWidth>0)');
  await evaluate('document.querySelector("#answer-q40").scrollIntoView({block:"center"})');
  assert.ok(await evaluate('[...document.querySelector("#question-q40").parentElement.querySelectorAll("img")].every(img=>img.hasAttribute("width")&&img.hasAttribute("height"))'));
  await evaluate('document.querySelector("#question-q40").parentElement.querySelector("details").open=false');
  const repairedChoices=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
  await writeFile(path.join(out,'c9-reading-repaired-choices.png'),Buffer.from(repairedChoices.data,'base64'));
  await reload('#answer-q40');
  assert.equal(await evaluate('document.querySelector("#question-q40 input:checked").value'),'D');
  let c9InlinePoints=0,c9PhysicalFields=0;
  for(let test=1;test<=4;test++){
    const folder=`resources/cambridge/c9/test-${test}`;
    const paper=JSON.parse(await readFile(`${folder}/reading.json`,'utf8'));
    const layouts=JSON.parse(await readFile(`${folder}/reading-layouts.json`,'utf8')).layouts;
    const key=`ielts-practice-v1-c9-t${test}-reading`,saved={};
    await evaluate(`localStorage.removeItem(${JSON.stringify(key)})`);
    await send('Page.navigate',{url:`${origin}/practice.html?book=9&test=${test}&skill=reading`});
    await waitFor(`location.search.includes('book=9')&&location.search.includes('test=${test}')&&Boolean(document.querySelector('#submit-practice'))`);
    for(let index=0;index<3;index++){
      await click(`.practice-tabs [data-index="${index}"]`);
      const passage=paper.passages[index],localLayouts=layouts.filter(l=>l.passage===index+1);
      assert.equal(await evaluate('document.querySelector("article.practice-paper h2").textContent'),passage.title);
      assert.equal(await evaluate('document.querySelector(".practice-subtitle")?.textContent||null'),passage.subtitle||null);
      for(const group of passage.groups.filter(g=>g.presentation==='native')){
        const selector=`#question-q${group.questionRange[0]}`;
        assert.ok(await evaluate(`${JSON.stringify(group.instructions)}.every(text=>document.querySelector(${JSON.stringify(selector)}).parentElement.textContent.includes(text))`));
        if(group.example)assert.ok(await evaluate(`document.querySelector(${JSON.stringify(selector)}).parentElement.querySelector('.layout-example').textContent.includes('Paragraph A')`));
        if(group.selectionCount){
          assert.equal(await evaluate(`document.querySelector(${JSON.stringify(selector)}).parentElement.querySelectorAll('.shared-choice-prompt').length`),1);
          assert.equal(await evaluate(`document.querySelector(${JSON.stringify(selector)}).parentElement.querySelectorAll('.layout-options>span').length`),group.options.length);
          assert.deepEqual(await evaluate(`[...document.querySelector(${JSON.stringify(selector)}).querySelector('select').options].slice(1).map(o=>o.textContent)`),group.options.map(o=>o.value));
        }
        for(const q of group.questions)if(q.options?.length)assert.deepEqual(await evaluate(`[...document.querySelectorAll('#question-${q.id} .reading-choice-options label>span')].map(el=>el.textContent)`),q.options.map(o=>`${o.value} ${o.label}`));
      }
      const inline=localLayouts.flatMap(l=>l.questionNumbers);
      const physical=localLayouts.flatMap(l=>l.questionNumbers.flatMap(n=>Array(l.answerParts?.[n]?.count||1).fill(n))).toSorted((a,b)=>a-b);
      c9InlinePoints+=inline.length;c9PhysicalFields+=physical.length;
      assert.deepEqual(await evaluate('[...document.querySelectorAll(".layout-blank [data-answer]")].map(el=>Number(el.dataset.answer.slice(1))).sort((a,b)=>a-b)'),physical);
      for(const group of passage.groups){
        const first=group.questions[0].answer.accepted;
        const unordered=group.type==='multiple-choice'&&group.questions.length>1&&first.length===group.questions.length&&first.every(a=>/^[A-Z]$/.test(a));
        group.questions.forEach((q,i)=>saved[q.id]=q.answer.accepted[unordered?i:0]);
      }
      if(test===3&&index===2){
        await evaluate(`(()=>{const el=document.querySelector('#answer-q33');el.value='Jupiter';el.dispatchEvent(new Event('input',{bubbles:true}));const right=document.querySelector('#answer-q35-2');right.value='circuits';right.dispatchEvent(new Event('input',{bubbles:true}));})()`);
        await reload('#answer-q33-2');
        assert.deepEqual(await evaluate('[...document.querySelectorAll("#question-q33 input")].map(el=>el.value)'),['Jupiter','']);
        assert.deepEqual(await evaluate('[...document.querySelectorAll("#question-q35 input")].map(el=>el.value)'),['','circuits']);
        // Seed an old draft while the practice page is closed, so its exit-save cannot overwrite the fixture.
        await send('Page.navigate',{url:origin+'/favicon.svg'});await waitFor('location.pathname==="/favicon.svg"');
        await evaluate(`(()=>{const key=${JSON.stringify(key)},state=JSON.parse(localStorage.getItem(key));state.answers.q33='Jupiter Saturn';state.answers.q35='sensors circuits';localStorage.setItem(key,JSON.stringify(state));})()`);
        await send('Page.navigate',{url:`${origin}/practice.html?book=9&test=3&skill=reading`});
        await waitFor('Boolean(document.querySelector("#answer-q35-2"))');
        assert.deepEqual(await evaluate('[...document.querySelectorAll("#question-q33 input")].map(el=>el.value)'),['Jupiter','Saturn']);
        assert.deepEqual(await evaluate('[...document.querySelectorAll("#question-q35 input")].map(el=>el.value)'),['sensors','circuits']);
        saved.q33='Saturn and Jupiter';saved.q35='circuits and sensors';
      }
      await evaluate(`(()=>{const values=${JSON.stringify(saved)};for(const el of document.querySelectorAll('.practice-editor [data-answer]')){const answer=values[el.dataset.answer];if(el.type==='radio'){if(el.value!==answer)continue;el.checked=true;}else el.value=el.dataset.answerPart!==undefined?answer.split(' and ')[Number(el.dataset.answerPart)]:answer;el.dispatchEvent(new Event('input',{bubbles:true}));}})()`);
      if((test===2&&index===0)||(test===3&&index===1)){
        const first=test===2?11:18;
        await evaluate(`document.querySelector('#question-q${first}').parentElement.scrollIntoView({block:'start'})`);
        const shot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
        await writeFile(path.join(out,`c9-t${test}-shared-choices.png`),Buffer.from(shot.data,'base64'));
      }
      assert.deepEqual(await evaluate('[...document.querySelectorAll(".layout-question-number")].map(el=>Number(el.textContent))'),localLayouts.filter(l=>l.kind!=='diagram').flatMap(l=>l.questionNumbers));
      if(test===2&&index===2){
        assert.deepEqual(await evaluate('[...document.querySelector("#answer-q38").options].map(o=>o.value)'),['','A','B','C','D','E']);
        assert.equal(await evaluate('document.querySelector("#question-q38").parentElement.querySelectorAll(".layout-options>span").length'),5);
        assert.ok(await evaluate('document.querySelector("#question-q38").parentElement.textContent.includes("perceptual and social intelligence")'));
      }
      for(const layout of localLayouts){
        const selector=`#question-q${layout.questionNumbers[0]}`;
        await evaluate(`document.querySelector(${JSON.stringify(selector)}).closest('.listening-layout-block').scrollIntoView({block:'center'})`);
        if(layout.kind==='diagram'){
          await waitFor('document.querySelector(".layout-diagram img").complete&&document.querySelector(".layout-diagram img").naturalWidth>0');
          await send('Emulation.setDeviceMetricsOverride',{width:2200,height:1800,deviceScaleFactor:1,mobile:false});
          await evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))');
          await evaluate(`document.querySelector(${JSON.stringify(selector)}).closest('.listening-layout-block').scrollIntoView({block:'start'})`);
          assert.ok(await evaluate('[...document.querySelectorAll(".layout-diagram-field")].every(el=>{const a=el.getBoundingClientRect(),b=el.querySelector("input").getBoundingClientRect();return Math.abs(a.width-b.width)<1&&Math.abs(a.height-b.height)<1})'));
        }
        const clip=await evaluate(`(()=>{const r=document.querySelector(${JSON.stringify(selector)}).closest('.listening-layout-block').getBoundingClientRect();return {x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height,scale:1}})()`);
        const shot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,clip});
        await writeFile(path.join(out,`c9-t${test}-q${layout.questionNumbers[0]}-inline.png`),Buffer.from(shot.data,'base64'));
        await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        await click('[data-reading-panel="questions"]');
        assert.equal(await evaluate('document.documentElement.scrollWidth<=392'),true);
        if(layout.kind==='diagram'){
          await evaluate('document.querySelector(".layout-diagram-scroll").scrollLeft=9999;document.querySelector("#question-q24").scrollIntoView({block:"center"})');
          assert.ok(await evaluate('document.querySelector(".layout-diagram-scroll").scrollLeft>0'));
        }
        const mobile=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
        await writeFile(path.join(out,`c9-t${test}-q${layout.questionNumbers[0]}-mobile.png`),Buffer.from(mobile.data,'base64'));
        await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
      }
      await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
      await click('[data-reading-panel="questions"]');
      assert.equal(await evaluate('document.documentElement.scrollWidth<=392'),true);
      assert.ok(await evaluate('[...document.querySelectorAll(".reading-choice-options>label>span")].every(el=>el.clientWidth>150)'));
      await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
    }
    await reload('#submit-practice');
    assert.deepEqual(await evaluate(`JSON.parse(localStorage.getItem(${JSON.stringify(key)})).answers`),saved);
    await click('#submit-practice');await click('#practice-submit button[value="submit"]');
    await waitFor('Boolean(document.querySelector(".practice-review"))');
    const entry=await evaluate(`import('/lib/history-storage.js').then(m=>m.decodeHistory(localStorage.getItem('${key}-history'))[0])`);
    assert.equal(entry.readingResults.length,40);
    assert.equal(entry.readingResults.filter(r=>r.correct).length,40);
    assert.deepEqual(entry.session.answers,saved);
    if(test===3){
      assert.equal(await evaluate('document.querySelectorAll("#question-q33 input,#question-q35 input").length'),4);
      assert.ok(await evaluate('[...document.querySelectorAll("#question-q33 input,#question-q35 input")].every(el=>el.disabled)'));
      assert.ok(await evaluate('document.querySelector(".practice-review").textContent.includes("____ and ____")'));
    }
    await reload('.practice-review');
    assert.ok(await evaluate('Boolean(document.querySelector(".practice-review"))'));
    console.log(`C9 Test ${test}: layouts, all 40 reading points, compound drafts, grading and history checked`);
  }
  assert.equal(c9InlinePoints,29);assert.equal(c9PhysicalFields,31);
  // These are independent book fixtures in a disposable browser profile.
  // Clear the already-verified C9 snapshots before the C10/C11 storage tests.
  await send('Page.navigate',{url:origin+'/favicon.svg'});await waitFor('location.pathname==="/favicon.svg"');
  await evaluate(`for(const t of [1,2,3,4]){const key='ielts-practice-v1-c9-t'+t+'-reading';localStorage.removeItem(key);localStorage.removeItem(key+'-history');}`);
  const qanat=JSON.parse(await readFile('resources/cambridge/c16/test-4/reading-layouts.json','utf8')).layouts.find(l=>l.kind==='diagram');
  await send('Page.navigate',{url:origin+'/practice.html?book=16&test=4&skill=reading&new=1'});
  await waitFor('Boolean(document.querySelector(".layout-diagram img"))');
  await waitFor('document.querySelector(".layout-diagram img").complete&&document.querySelector(".layout-diagram img").naturalWidth>0');
  assert.deepEqual(await evaluate('[...document.querySelectorAll(".layout-diagram [data-answer]")].map(el=>Number(el.dataset.answer.slice(1)))'),[1,2,3,4,5,6]);
  await evaluate(`(()=>{const values=['posts','canal','ventilation','lid','weight','climbing'];for(const [index,el] of [...document.querySelectorAll('.layout-diagram [data-answer]')].entries()){el.value=values[index];el.dispatchEvent(new Event('input',{bubbles:true}));}})()`);
  await reload('#answer-q6');
  assert.deepEqual(await evaluate('[...document.querySelectorAll(".layout-diagram [data-answer]")].map(el=>el.value)'),['posts','canal','ventilation','lid','weight','climbing']);
  await send('Emulation.setDeviceMetricsOverride',{width:2200,height:2000,deviceScaleFactor:1,mobile:false});
  await evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))');
  await evaluate('document.querySelector(".layout-diagram").scrollIntoView({block:"start"})');
  const qanatClip=await evaluate('(()=>{const r=document.querySelector(".layout-diagram").getBoundingClientRect();return {x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height,scale:1}})()');
  const qanatShot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,clip:qanatClip});
  await writeFile(path.join(out,'c16-t4-qanat-inline.png'),Buffer.from(qanatShot.data,'base64'));
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await click('[data-reading-panel="questions"]');
  assert.equal(await evaluate('document.documentElement.scrollWidth<=392'),true);
  await evaluate('document.querySelector(".layout-diagram-scroll").scrollLeft=9999');
  assert.ok(await evaluate('document.querySelector(".layout-diagram-scroll").scrollLeft>0'));
  await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
  let c10InlinePoints=0,c10PhysicalFields=0,c10Paragraphs=0,c10Subtitles=0,c10Footnotes=0;
  for(let test=1;test<=4;test++){
    const folder=`resources/cambridge/c10/test-${test}`;
    const paper=JSON.parse(await readFile(`${folder}/reading.json`,'utf8'));
    const layouts=JSON.parse(await readFile(`${folder}/reading-layouts.json`,'utf8')).layouts;
    const key=`ielts-practice-v1-c10-t${test}-reading`,saved={};
    await evaluate(`localStorage.removeItem(${JSON.stringify(key)})`);
    await send('Page.navigate',{url:`${origin}/practice.html?book=10&test=${test}&skill=reading`});
    await waitFor(`location.search.includes('book=10')&&location.search.includes('test=${test}')&&Boolean(document.querySelector('#submit-practice'))`);
    for(let index=0;index<3;index++){
      await click(`.practice-tabs [data-index="${index}"]`);
      const passage=paper.passages[index],questions=passage.groups.flatMap(g=>g.questions);
      const numbers=questions.map(q=>q.number),localLayouts=layouts.filter(l=>l.passage===index+1);
      const inline=localLayouts.flatMap(l=>l.questionNumbers);
      c10InlinePoints+=inline.length;c10PhysicalFields+=inline.length+Number(test===2&&index===1);
      assert.deepEqual(await evaluate('[...new Set([...document.querySelectorAll(".practice-editor [data-answer]")].map(el=>Number(el.dataset.answer.slice(1))))].sort((a,b)=>a-b)'),numbers);
      assert.equal(await evaluate('document.querySelectorAll(".layout-blank [data-answer]").length'),inline.length+Number(test===2&&index===1));
      assert.deepEqual(await evaluate('[...document.querySelectorAll("article.practice-paper [data-reading-block]")].map(el=>el.textContent)'),passage.blocks.map(b=>b.text));
      c10Paragraphs+=passage.blocks.length;c10Subtitles+=Number(Boolean(passage.subtitle));c10Footnotes+=(passage.footnotes||[]).length;
      assert.equal(await evaluate('document.querySelector(".practice-subtitle")?.textContent||null'),passage.subtitle||null);
      assert.deepEqual(await evaluate('[...document.querySelectorAll("article.practice-paper .practice-footnotes p")].map(el=>el.textContent)'),(passage.footnotes||[]).map(note=>note.text));
      assert.equal(await evaluate('document.querySelectorAll("#reading-block-jump option").length'),passage.blocks.length+1);
      await evaluate(`(()=>{const el=document.querySelector('#reading-block-jump');el.value='${passage.blocks.length-1}';el.dispatchEvent(new Event('change',{bubbles:true}));})()`);
      assert.equal(await evaluate('document.activeElement.id'),`reading-block-${passage.blocks.length-1}`);
      if(passage.footnotes?.length){
        await evaluate('document.querySelector(".practice-footnotes").scrollIntoView({block:"center"})');
        const shot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
        await writeFile(path.join(out,`c10-t${test}-p${index+1}-footnotes.png`),Buffer.from(shot.data,'base64'));
      }
      for(const group of passage.groups){
        assert.ok(await evaluate(`${JSON.stringify(group.instructions)}.every(text=>document.querySelector('.practice-editor').textContent.includes(text))`));
        for(const q of group.questions){
          saved[q.id]=q.answer.accepted[0];
          if(q.options)assert.deepEqual(await evaluate(`[...document.querySelectorAll('#question-${q.id} .reading-choice-options label>span')].map(el=>el.textContent)`),q.options.map(o=>`${o.value} ${o.label}`));
        }
      }
      if(test===2&&index===1){
        assert.equal(await evaluate('document.querySelectorAll("#question-q23 [data-answer]").length'),2);
        assert.ok(await evaluate('document.querySelector("#question-q23").textContent.includes(" and ")'));
        await evaluate(`(()=>{const el=document.querySelector('#answer-q23');el.value=${JSON.stringify(saved.q23.split(' and ')[0])};el.dispatchEvent(new Event('input',{bubbles:true}));})()`);
        await reload('#answer-q23-2');
        assert.equal(await evaluate('document.querySelector("#answer-q23-2").value'),'');
        assert.equal(await evaluate(`JSON.parse(localStorage.getItem('${key}')).answers.q23`),saved.q23.split(' and ')[0]+' and ');
        await send('Page.navigate',{url:origin+'/favicon.svg'});await waitFor('location.pathname==="/favicon.svg"');
        await evaluate(`(()=>{const key='${key}',state=JSON.parse(localStorage.getItem(key));state.answers.q23=${JSON.stringify(saved.q23.replace(' and ',' '))};localStorage.setItem(key,JSON.stringify(state));})()`);
        await send('Page.navigate',{url:`${origin}/practice.html?book=10&test=2&skill=reading`});
        await waitFor('Boolean(document.querySelector("#answer-q23-2"))');
        assert.deepEqual(await evaluate('[...document.querySelectorAll("#question-q23 input")].map(el=>el.value)'),saved.q23.split(' and '));
      }
      await evaluate(`(()=>{const values=${JSON.stringify(saved)};for(const el of document.querySelectorAll('.practice-editor [data-answer]')){const answer=values[el.dataset.answer];if(el.type==='radio'){if(el.value!==answer)continue;el.checked=true;}else el.value=el.dataset.answerPart!==undefined?answer.split(' and ')[Number(el.dataset.answerPart)]:answer;el.dispatchEvent(new Event('input',{bubbles:true}));}})()`);
      assert.deepEqual(await evaluate('[...document.querySelectorAll(".layout-question-number")].map(el=>Number(el.textContent))'),inline);
      for(const layout of localLayouts){
        await evaluate(`document.querySelector('#question-q${layout.questionNumbers[0]}').closest('.listening-layout-block').scrollIntoView({block:'center'})`);
        await evaluate('document.fonts.ready.then(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))))');
        const bounds=await evaluate('[...document.querySelectorAll(".practice-editor,.layout-lines,.layout-lines p")].map(el=>({tag:el.tagName,width:el.clientWidth,scroll:el.scrollWidth})).filter(r=>r.scroll>r.width+2)');
        assert.deepEqual(bounds,[],`C10 T${test} desktop text must fit its question pane`);
        const clip=await evaluate(`(()=>{const r=document.querySelector('#question-q${layout.questionNumbers[0]}').closest('.listening-layout-block').getBoundingClientRect();return {x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height,scale:1}})()`);
        const shot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,clip});
        await writeFile(path.join(out,`c10-t${test}-q${layout.questionNumbers[0]}-inline.png`),Buffer.from(shot.data,'base64'));
        if(test===2&&layout.questionNumbers[0]===27){
          const viewport=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
          await writeFile(path.join(out,'c10-summary-desktop-viewport.png'),Buffer.from(viewport.data,'base64'));
        }
      }
      await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
      await click('[data-reading-panel="article"]');
      assert.equal(await evaluate('innerWidth'),390);
      assert.equal(await evaluate('document.documentElement.scrollWidth<=392'),true);
      assert.ok(await evaluate('[...document.querySelectorAll(".reading-mobile-tabs .btn")].every(button=>button.clientHeight<=48&&button.scrollWidth<=button.clientWidth+1)'),'Mobile article/question buttons must remain on one line');
      if(passage.subtitle){
        await evaluate('window.scrollTo(0,0)');
        const shot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
        await writeFile(path.join(out,`c10-t${test}-p${index+1}-article-mobile.png`),Buffer.from(shot.data,'base64'));
      }
      await click('[data-reading-panel="questions"]');
      assert.equal(await evaluate('innerWidth'),390);
      assert.equal(await evaluate('document.documentElement.scrollWidth<=392'),true);
      const allIds=await evaluate('[...document.querySelectorAll("[id]")].map(el=>el.id)');
      assert.equal(allIds.length,new Set(allIds).size,'Compound fields need unique DOM IDs');
      if(test===2&&index===1){
        await evaluate('document.querySelector("#question-q23").scrollIntoView({block:"center"})');
        const shot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
        await writeFile(path.join(out,'c10-two-blanks-one-point-mobile.png'),Buffer.from(shot.data,'base64'));
      }
      await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
    }
    await reload('#submit-practice');
    assert.deepEqual(await evaluate(`JSON.parse(localStorage.getItem('${key}')).answers`),saved);
    await click('#submit-practice');await click('#practice-submit button[value="submit"]');
    await waitFor('Boolean(document.querySelector(".practice-review"))');
    assert.ok(await evaluate('document.querySelector(".practice-review>p").textContent.includes("40 / 40")'));
    if(test===2)assert.ok(await evaluate('document.querySelectorAll(".practice-review details")[22].textContent.includes("____ and ____")'));
    const entry=await evaluate(`import('/lib/history-storage.js').then(m=>m.decodeHistory(localStorage.getItem('${key}-history'))[0])`);
    assert.equal(entry.readingResults.length,40);
    assert.deepEqual(entry.session.answers,saved);
    assert.equal(entry.readingResults.filter(r=>r.number===23).length,1);
    await send('Page.navigate',{url:`${origin}/practice.html?book=10&test=${test}&skill=reading&attempt=${entry.id}`});
    await waitFor('Boolean(document.querySelector(".practice-review"))');
    if(test===2){
      await click('.practice-tabs [data-index="1"]');
      assert.deepEqual(await evaluate('[...document.querySelectorAll("#question-q23 input")].map(el=>({value:el.value,disabled:el.disabled}))'),saved.q23.split(' and ').map(value=>({value,disabled:true})));
    }
    console.log(`C10 Test ${test}: all 40 reading points, mobile, saved drafts, grading and history checked`);
  }
  assert.equal(c10InlinePoints,37);assert.equal(c10PhysicalFields,38);
  assert.equal(c10Paragraphs,112);assert.equal(c10Subtitles,10);assert.equal(c10Footnotes,2);
  let c11Blanks=0,readingPassages=0,readingSubtitles=0;
  for(let test=1;test<=4;test++){
    const folder=`resources/cambridge/c11/test-${test}`;
    const paper=JSON.parse(await readFile(`${folder}/reading.json`,'utf8'));
    const layouts=JSON.parse(await readFile(`${folder}/reading-layouts.json`,'utf8')).layouts;
    await send('Page.navigate',{url:`${origin}/practice.html?book=11&test=${test}&skill=reading&new=1`});
    await waitFor(`location.search.includes('test=${test}')&&Boolean(document.querySelector('#submit-practice'))`);
    const saved={};
    for(let index=0;index<3;index++){
      await click(`.practice-tabs [data-index="${index}"]`);
      const passage=paper.passages[index];
      readingPassages++;readingSubtitles+=Number(Boolean(passage.subtitle));
      assert.deepEqual(await evaluate('[...document.querySelectorAll("article.practice-paper [data-reading-block]")].map(el=>el.textContent)'),passage.blocks.map(b=>b.text));
      assert.equal(await evaluate('document.querySelector(".practice-subtitle")?.textContent||null'),passage.subtitle||null);
      if(passage.subtitle){
        await evaluate('window.scrollTo(0,0);document.querySelector("article.practice-paper").scrollTop=0');
        const shot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
        await writeFile(path.join(out,`c11-t${test}-reading-p${index+1}-subtitle.png`),Buffer.from(shot.data,'base64'));
      }
      assert.equal(await evaluate('document.querySelectorAll("#reading-block-jump option").length'),passage.blocks.length+1);
      await evaluate(`(()=>{const el=document.querySelector('#reading-block-jump');el.value='${passage.blocks.length-1}';el.dispatchEvent(new Event('change',{bubbles:true}));})()`);
      assert.equal(await evaluate('document.activeElement.id'),`reading-block-${passage.blocks.length-1}`);
      if(test===4&&index===2){
        await evaluate('window.scrollTo(0,0);const article=document.querySelector("article.practice-paper"),target=document.querySelector("#reading-block-4");article.scrollTop+=target.getBoundingClientRect().top-article.getBoundingClientRect().top-24;');
        const shot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
        await writeFile(path.join(out,'c11-reading-language-characters.png'),Buffer.from(shot.data,'base64'));
      }
      const numbers=paper.passages[index].groups.flatMap(g=>g.questions.map(q=>q.number));
      const localLayouts=layouts.filter(l=>l.questionNumbers.every(n=>numbers.includes(n)));
      const expected=localLayouts.flatMap(l=>l.questionNumbers);
      assert.deepEqual(await evaluate('[...document.querySelectorAll(".layout-blank [data-answer]")].map(el=>Number(el.dataset.answer.slice(1))).sort((a,b)=>a-b)'),expected.toSorted((a,b)=>a-b));
      c11Blanks+=expected.length;
      for(const q of paper.passages[index].groups.flatMap(g=>g.questions))saved[q.id]=q.answer.accepted[0];
      await evaluate(`(()=>{const values=${JSON.stringify(saved)};for(const el of document.querySelectorAll('.practice-editor [data-answer]')){if(el.type==='radio'){if(el.value!==values[el.dataset.answer])continue;el.checked=true;}else el.value=values[el.dataset.answer];el.dispatchEvent(new Event('input',{bubbles:true}));}})()`);
      assert.deepEqual(await evaluate('[...document.querySelectorAll(".layout-question-number")].map(el=>Number(el.textContent))'),localLayouts.filter(l=>l.kind!=='diagram').flatMap(l=>l.questionNumbers));
      assert.equal(await evaluate('[...document.querySelectorAll(".practice-editor img")].every(img=>Boolean(img.closest("details"))||Boolean(img.closest(".layout-diagram")))'),true);
      assert.ok(await evaluate('[...document.querySelectorAll(".reading-choice-options>label")].every(label=>label.querySelector("span").getBoundingClientRect().width>label.getBoundingClientRect().width*.7)'));
      if(test===2&&index===2){
        assert.deepEqual(await evaluate('[...document.querySelectorAll("#question-q27 .reading-choice-options input")].map(el=>el.value)'),['A','B','C','D']);
        assert.ok(await evaluate('document.querySelector("#question-q28").textContent.includes("Angelina Hawley-Dolan")'));
        await evaluate('document.querySelector("#question-q27").scrollIntoView({block:"center"})');
        const choiceImage=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
        await writeFile(path.join(out,'c11-native-reading-choices.png'),Buffer.from(choiceImage.data,'base64'));
      }
      for(const layout of localLayouts){
        await evaluate(`document.getElementById('question-q${layout.questionNumbers[0]}').closest('.listening-layout-block').scrollIntoView({block:'center'})`);
        await waitFor('[...document.querySelectorAll(".layout-diagram img")].every(img=>img.complete&&img.naturalWidth>0)');
        if(layout.kind==='diagram'){
          // A wide viewport exposes the whole source crop for visual alignment QA.
          await send('Emulation.setDeviceMetricsOverride',{width:2200,height:1800,deviceScaleFactor:1,mobile:false});
          await evaluate(`document.getElementById('question-q${layout.questionNumbers[0]}').closest('.listening-layout-block').scrollIntoView({block:'center'})`);
          assert.ok(await evaluate(`[...document.querySelectorAll('.layout-diagram-field')].every(field=>{const a=field.getBoundingClientRect(),b=field.querySelector('input').getBoundingClientRect();return Math.abs(a.height-b.height)<1&&Math.abs(a.width-b.width)<1})`));
        }
        await evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))');
        assert.ok(await evaluate(`[...document.querySelectorAll('.listening-layout-block')].every(block=>{const text=block.querySelector('.layout-lines');return !text||text.getBoundingClientRect().bottom<=block.getBoundingClientRect().bottom+1})`));
        const clip=await evaluate(`(()=>{const r=document.getElementById('question-q${layout.questionNumbers[0]}').closest('.listening-layout-block').getBoundingClientRect();return {x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height,scale:1}})()`);
        const templateImage=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,clip});
        await writeFile(path.join(out,`c11-t${test}-q${layout.questionNumbers[0]}-inline.png`),Buffer.from(templateImage.data,'base64'));
        if(layout.kind==='diagram'){
          const viewportImage=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
          await writeFile(path.join(out,`c11-t${test}-diagram-viewport.png`),Buffer.from(viewportImage.data,'base64'));
        }
        await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        await click('[data-reading-panel="questions"]');
        assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth+2'),true);
        if(layout.kind==='diagram'){
          await evaluate('document.querySelector(".layout-diagram-scroll").scrollLeft=9999');
          assert.ok(await evaluate('document.querySelector(".layout-diagram-scroll").scrollLeft>0'));
          await evaluate(`document.getElementById('question-q${layout.questionNumbers.at(-1)}').scrollIntoView({block:'center'})`);
          const mobileImage=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
          await writeFile(path.join(out,`c11-t${test}-diagram-mobile.png`),Buffer.from(mobileImage.data,'base64'));
        }
        await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
      }
      await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
      await click('[data-reading-panel="questions"]');
      await evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))');
      assert.equal(await evaluate('innerWidth'),390,`C11 T${test} reading passage ${index+1}`);
      assert.ok(await evaluate('[...document.querySelectorAll(".reading-choice-options>label>span")].every(span=>span.getBoundingClientRect().width>150)'));
      assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth+2'),true);
      await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
    }
    await reload('#submit-practice');
    assert.deepEqual(await evaluate(`JSON.parse(localStorage.getItem('ielts-practice-v1-c11-t${test}-reading')).answers`),saved);
    await click('#submit-practice');await click('#practice-submit button[value="submit"]');
    await waitFor('Boolean(document.querySelector(".practice-review"))');
    if(test===4){
      assert.equal(await evaluate('document.querySelectorAll(".practice-review .practice-warning a").length'),8);
      assert.ok(await evaluate('document.querySelector(".practice-review .practice-warning a").href.endsWith("#page=154")'));
    }
    assert.ok(await evaluate('[...document.querySelectorAll(".layout-blank [data-answer]")].every(el=>el.disabled)'));
    await reload('.practice-review');
    assert.ok(await evaluate('Boolean(document.querySelector(".practice-review"))'));
  }
  assert.equal(c11Blanks,60);
  assert.equal(readingPassages,12);assert.equal(readingSubtitles,4);
  const listeningTotals={};
  for(const book of [4,5,6,7,8,9,10,11]){
  let listeningBlanks=0,listeningChoicePoints=0,listeningChoiceGroups=0;
  for(let test=1;test<=4;test++){
    const folder=`resources/cambridge/c${book}/test-${test}`;
    const paper=JSON.parse(await readFile(`${folder}/listening.json`,'utf8'));
    const layouts=JSON.parse(await readFile(`${folder}/listening-layouts.json`,'utf8')).layouts;
    await evaluate(`localStorage.removeItem('ielts-c${book}-t${test}-import-preview-v1')`);
    await send('Page.navigate',{url:`${origin}/import-preview.html?book=${book}&test=${test}`});
    await waitFor(`location.pathname==='/import-preview.html'&&location.search.includes('book=${book}')&&location.search.includes('test=${test}')&&Boolean(document.querySelector('#submit-preview'))`);
    const saved={};
    for(let part=1;part<=4;part++){
      await click(`[data-part="${part}"]`);
      if(book===10)assert.equal(await evaluate('document.querySelector(".listening-sheet h2").textContent'),`Part ${part}`);
      const expected=layouts.filter(l=>l.part===part).flatMap(l=>l.questionNumbers).toSorted((a,b)=>a-b);
      const physical=layouts.filter(l=>l.part===part).flatMap(l=>l.questionNumbers.flatMap(n=>Array(l.answerParts?.[n]?.count||1).fill(n))).toSorted((a,b)=>a-b);
      assert.deepEqual(await evaluate('[...document.querySelectorAll(".layout-blank [data-response]")].map(el=>Number(el.dataset.response.slice(1))+Number(el.dataset.slot||0)).sort((a,b)=>a-b)'),physical);
      listeningBlanks+=expected.length;
      if(book===11&&((test===3&&part===3)||(test===4&&part===1))){
        const first=test===3?27:8;
        assert.ok(await evaluate(`Boolean(document.querySelector('.layout-table').compareDocumentPosition(document.querySelector('[data-group-first="${first}"]'))&Node.DOCUMENT_POSITION_FOLLOWING)`));
      }
      const groups=paper.parts[part-1].questionGroups;
      assert.equal(await evaluate('document.querySelectorAll(".listening-question-group").length'),groups.length);
      listeningChoiceGroups+=groups.length;
      listeningChoicePoints+=groups.reduce((n,g)=>n+g.questionNumbers.length,0);
      for(const group of groups){
        const selector=`[data-group-first="${group.questionNumbers[0]}"]`;
        assert.ok(await evaluate(`${JSON.stringify(group.instructions)}.every(text=>document.querySelector(${JSON.stringify(selector)}).textContent.includes(text))`));
        if(group.kind==='matching'){
          assert.equal(await evaluate(`document.querySelectorAll('${selector} .listening-option-bank p').length`),group.options.length);
          assert.deepEqual(await evaluate(`[...document.querySelector('${selector} select').options].slice(1).map(o=>o.textContent)`),group.options.map(o=>o.value));
        }
        if(group.kind==='map'){
          await waitFor(`document.querySelector('${selector} img').complete&&document.querySelector('${selector} img').naturalWidth>0`);
          assert.deepEqual(await evaluate(`[...document.querySelector('${selector} select').options].slice(1).map(o=>o.value)`),group.options.map(o=>o.value));
        }
      }
      const seen=new Set();
      for(const q of paper.parts[part-1].questions.filter(q=>q.type!=='text'&&q.type!=='multiple-text')){
        const first=q.numbers?.[0]??q.number;
        if(q.figure)await waitFor(`document.querySelector('#study-q-${q.id} .question-figure img')?.naturalWidth>0`);
        if(seen.has(first))continue;seen.add(first);
        saved[q.id]=q.type==='multiple'?q.accepted:q.accepted[0];
        if(q.type==='multiple'){
          await evaluate(`(()=>{for(const el of [...document.querySelectorAll('[data-response="${q.id}"]')].slice(0,${q.maxChoices+1})){el.checked=true;el.dispatchEvent(new Event('input',{bubbles:true}));}})()`);
          assert.equal(await evaluate(`document.querySelectorAll('[data-response="${q.id}"]:checked').length`),q.maxChoices);
          await evaluate(`(()=>{for(const el of document.querySelectorAll('[data-response="${q.id}"]:checked')){el.checked=false;el.dispatchEvent(new Event('input',{bubbles:true}));}})()`);
          for(const value of q.accepted)await click(`[data-response="${q.id}"][value="${value}"]`);
        }else if(q.type==='matching'){
          await evaluate(`(()=>{const el=document.querySelector('[data-response="${q.id}"]');el.value=${JSON.stringify(q.accepted[0])};el.dispatchEvent(new Event('input',{bubbles:true}));})()`);
        }else await click(`[data-response="${q.id}"][value="${q.accepted[0]}"]`);
      }
      for(const q of paper.parts[part-1].questions.filter(q=>expected.includes(q.number))){
        // Either-order gaps are one question; answer them in reverse to prove the order is ignored.
        const parts=layouts.find(l=>l.answerParts?.[q.number])?.answerParts[q.number];
        if(q.type!=='multiple-text')saved[q.id]=parts?q.accepted.find(v=>v.split(parts.joiner).length===parts.count):q.accepted[0];
        else if(q.number===q.numbers[0])saved[q.id]=q.acceptedChoices.map(v=>v[0]).reverse();
      }
      await evaluate(`(()=>{const values=${JSON.stringify(saved)};for(const el of document.querySelectorAll('.layout-blank [data-response]')){const answer=values[el.dataset.response];el.value=el.dataset.slot!==undefined?answer[Number(el.dataset.slot)]:el.dataset.answerPart!==undefined?answer.split(el.dataset.answerJoiner)[Number(el.dataset.answerPart)]:answer;el.dispatchEvent(new Event('input',{bubbles:true}));}})()`);
      assert.deepEqual(await evaluate('[...document.querySelectorAll(".layout-question-number")].map(el=>Number(el.textContent)).sort((a,b)=>a-b)'),expected);
      if(book===10&&test===4&&part===1){
        assert.equal(await evaluate('document.querySelector(".layout-table tbody tr:first-child td").rowSpan'),2);
        assert.equal(await evaluate('document.querySelector(".layout-table tbody tr:nth-child(2)").cells.length'),2);
      }
      await waitFor('document.querySelector("audio").readyState>=1');
      assert.ok(await evaluate('document.querySelector("audio").duration>30'));
      assert.equal(await evaluate('decodeURIComponent(new URL(document.querySelector("audio").src).pathname.slice(1))'),paper.audio[part].path);
      await evaluate('document.querySelector("audio").currentTime=12');
      await waitFor(`JSON.parse(localStorage.getItem('ielts-c${book}-t${test}-import-preview-v1')).audio[${part}]>=11.5`);
      if(groups.length){
        await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
        for(const group of groups){
          await evaluate(`document.querySelector('[data-group-first="${group.questionNumbers[0]}"]').scrollIntoView({block:'start'})`);
          const img=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
          await writeFile(path.join(out,`c${book}-t${test}-listening-choice-${group.questionNumbers[0]}.png`),Buffer.from(img.data,'base64'));
        }
        await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        await evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))');
        const mobileBounds=await evaluate(`(()=>({width:innerWidth,overflow:[...document.querySelectorAll('.listening-sheet *')].map(el=>({tag:el.tagName,cls:el.className,width:el.getBoundingClientRect().width,right:el.getBoundingClientRect().right})).filter(el=>el.right>390&&el.width>300).slice(0,15)}))()`);
        assert.equal(mobileBounds.width,390,`C${book} T${test} Part ${part}: ${JSON.stringify(mobileBounds)}`);
        assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth+2'),true);
        assert.ok(await evaluate('[...document.querySelectorAll(".answer-options label>span:last-child")].every(span=>span.getBoundingClientRect().width>100)'));
        for(const group of groups.filter(g=>g.kind==='map')){
          await evaluate(`document.querySelector('[data-group-first="${group.questionNumbers[0]}"] .listening-group-map').scrollIntoView({block:'center'})`);
          await evaluate(`document.querySelector('[data-group-first="${group.questionNumbers[0]}"] .listening-group-map').scrollLeft=9999`);
          const bounds=await evaluate(`(()=>{const el=document.querySelector('[data-group-first="${group.questionNumbers[0]}"] .listening-group-map');return {left:el.scrollLeft,width:el.clientWidth,scrollWidth:el.scrollWidth,viewport:innerWidth,min:getComputedStyle(el.querySelector('img')).minWidth}})()`);
          assert.ok(bounds.left>0,JSON.stringify(bounds));
          const mobileMap=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
          await writeFile(path.join(out,`c${book}-t${test}-listening-map-mobile.png`),Buffer.from(mobileMap.data,'base64'));
        }
        await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
      }
      if(expected.length){
        assert.ok(await evaluate('Boolean(document.querySelector(".listening-instruction"))'));
        await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1800,deviceScaleFactor:1,mobile:false});
        await evaluate('document.querySelector(".listening-layout-block").scrollIntoView({block:"center"})');
        const templateImage=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
        await writeFile(path.join(out,`c${book}-t${test}-listening-part${part}.png`),Buffer.from(templateImage.data,'base64'));
        await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
        assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth+2'),true);
        await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
      }
    }
    await reload('#submit-preview');
    assert.deepEqual(await evaluate(`JSON.parse(localStorage.getItem('ielts-c${book}-t${test}-import-preview-v1')).answers`),saved);
    await waitFor('document.querySelector("audio").readyState>=1&&document.querySelector("audio").currentTime>=11.5');
    await click('#submit-preview');
    await waitFor('Boolean(document.querySelector("#preview-results h2"))');
    assert.ok(await evaluate('document.querySelector("#preview-results h2").textContent.includes("40 / 40")'));
    const entry=await evaluate(`import('/lib/history-storage.js').then(m=>m.decodeHistory(localStorage.getItem('ielts-c${book}-t${test}-import-preview-v1-history'))[0])`);
    assert.equal(entry.layouts.length,layouts.length);
    assert.deepEqual(entry.session.answers,saved);
    assert.deepEqual(entry.paper.parts.flatMap(p=>p.questionGroups),paper.parts.flatMap(p=>p.questionGroups));
    await send('Page.navigate',{url:`${origin}/import-preview.html?book=${book}&test=${test}&attempt=${entry.id}`});
    await waitFor('Boolean(document.querySelector("#preview-results h2"))&&Boolean(document.querySelector(".listening-sheet"))');
    await click('[data-part="4"]');
    assert.equal(await evaluate('document.querySelectorAll(".layout-blank [data-response]:not([data-answer-part]),.layout-compound").length'),layouts.filter(l=>l.part===4).flatMap(l=>l.questionNumbers).length);
    assert.ok(await evaluate('[...document.querySelectorAll(".layout-blank [data-response]")].every(el=>el.disabled)'));
    console.log(`C${book} Test ${test}: listening template flow checked`);
  }
  assert.equal(listeningBlanks,{4:96,5:122,6:119,7:107,8:87,9:107,10:95,11:81}[book]);
  assert.equal(listeningChoicePoints,{4:64,5:38,6:41,7:53,8:73,9:53,10:65,11:79}[book]);assert.equal(listeningChoiceGroups,{4:17,5:11,6:11,7:12,8:20,9:14,10:17,11:20}[book]);
  listeningTotals[book]={inline: listeningBlanks,nativePoints:listeningChoicePoints,nativeGroups:listeningChoiceGroups};
  }
  // All of these attempts together must stay far below the browser's 5M-character quota.
  const historySize=await evaluate('Object.entries(localStorage).filter(([k])=>k.endsWith("-history")).reduce((n,[k,v])=>n+v.length,0)');
  console.log('history characters',historySize);assert.ok(historySize<1500000,`history uses ${historySize} characters`);
  assert.deepEqual(errors,[]);
  await writeFile(path.join(out,'c11-template-regression.json'),JSON.stringify({status:'passed',completedAt:new Date().toISOString(),c9ReadingPoints:160,c9InlinePoints,c9PhysicalFields,c10ReadingPoints:160,c10InlinePoints,c10PhysicalFields,c10Paragraphs,c10Subtitles,c10Footnotes,readingControls:160,readingPassages,readingSubtitles,readingInlineBlanks:c11Blanks,listeningTotals,runtimeErrors:errors},null,2)+'\n');
  console.log('PASS: C9 all 160 reading points, 29 inline points with 31 fields; existing audio/history/source regressions; C10 all 320 reading/listening points, compound reading blanks, 95 inline listening blanks and 65 native points; C11 all 160 reading controls, 60 inline reading blanks, 81 inline listening blanks, diagrams, mobile, save/reload and submission.');
} finally {
  if(ws?.readyState===WebSocket.OPEN&&closeBrowser){try{await closeBrowser();}catch{}}
  ws?.close();
  child.kill();
  server.kill();
}
