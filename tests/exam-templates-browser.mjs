// Exhaustive read-only UI inventory in an isolated browser profile.
import {spawn} from 'node:child_process';
import {readFile, writeFile, mkdir} from 'node:fs/promises';
import path from 'node:path';
import {adaptImportedListening} from '../frontend/lib/imported-listening.js';

const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const origin='http://127.0.0.1:4180', out=path.resolve('artifacts/template-browser');
const debugPort=10000+process.pid%40000;
await mkdir(out,{recursive:true});
const server=spawn(process.execPath,['backend/server.js'],{env:{...process.env,PORT:'4180'},windowsHide:true,stdio:'ignore'});
const chrome=spawn(process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe',[
  '--headless=new','--no-first-run','--no-default-browser-check',`--remote-debugging-port=${debugPort}`,
  `--user-data-dir=${path.resolve(`.chrome-template-audit-${process.pid}-profile`)}`,'about:blank'
],{windowsHide:true,stdio:'ignore'});
const report={screens:[],issues:[],runtimeErrors:[],screenshots:[]};
let ws, closeBrowser, launchError, sequence=0;
const pending=new Map();
chrome.on('error',error=>{launchError=error;});
server.on('error',error=>{launchError=error;});
try {
  let tab;
  for(let i=0;i<100;i++){
    if(launchError)throw launchError;
    try{tab=(await(await fetch(`http://127.0.0.1:${debugPort}/json`)).json()).find(t=>t.type==='page');if(tab&&await fetch(origin).then(r=>r.ok))break;}catch{}
    await sleep(100);
  }
  if(!tab)throw Error('Chrome did not start');
  ws=new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});
  ws.onmessage=({data})=>{
    const message=JSON.parse(data);
    if(message.id){const item=pending.get(message.id);if(item){pending.delete(message.id);message.error?item.reject(Error(message.error.message)):item.resolve(message.result);}}
    if(message.method==='Runtime.exceptionThrown')report.runtimeErrors.push(message.params.exceptionDetails.exception?.description||message.params.exceptionDetails.text);
  };
  const send=(method,params={})=>new Promise((resolve,reject)=>{
    const id=++sequence,timer=setTimeout(()=>{pending.delete(id);reject(Error(`CDP timeout ${method}`));},15000);
    pending.set(id,{resolve:r=>{clearTimeout(timer);resolve(r);},reject:e=>{clearTimeout(timer);reject(e);}});ws.send(JSON.stringify({id,method,params}));
  });
  closeBrowser=()=>send('Browser.close');
  const evaluate=async expression=>{
    const result=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
    if(result.exceptionDetails)throw Error(result.exceptionDetails.exception?.description||result.exceptionDetails.text);
    return result.result.value;
  };
  const wait=async expression=>{for(let i=0;i<120;i++){if(await evaluate(expression))return;await sleep(75);}const state=await evaluate('({url:location.href,ready:document.readyState,text:document.body.innerText.slice(-500)})');throw Error(`Timed out ${expression}; state=${JSON.stringify(state)}`);};
  const screenshot=async(name,selector)=>{
    await evaluate(`document.querySelector(${JSON.stringify(selector)})?.scrollIntoView({block:'start'})`);
    await sleep(80);
    const result=await send('Page.captureScreenshot',{format:'png'});
    await writeFile(path.join(out,name),Buffer.from(result.data,'base64'));report.screenshots.push(name);
  };
  await send('Page.enable');await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
  const sampled=new Set();
  for(let book=4;book<=20;book++){
    if(book===12)continue;
    for(let test=1;test<=4;test++)for(const skill of ['listening','reading','writing','speaking']){
      const folder=`resources/cambridge/c${book}/test-${test}`;
      const raw=JSON.parse(await readFile(`${folder}/${skill}.json`,'utf8'));
      const data=skill==='listening'?adaptImportedListening(raw,JSON.parse(await readFile(`${folder}/audioscript.json`,'utf8'))):raw;
      const url=skill==='listening'?`/import-preview.html?book=${book}&test=${test}`:`/practice.html?skill=${skill}&book=${book}&test=${test}`;
      await send('Page.navigate',{url:origin+url});
      const selector=skill==='listening'?'.listening-sheet':skill==='reading'?'.practice-reading':'.practice-grid';
      await wait(`location.search===${JSON.stringify(url.slice(url.indexOf('?')))}&&document.readyState==='complete'&&!!document.querySelector(${JSON.stringify(selector)})`);
      const units=skill==='reading'?data.passages:skill==='writing'?data.tasks:data.parts;
      for(let index=0;index<units.length;index++){
        const unit=units[index], tabSelector=skill==='listening'?`.listening-parts [data-part="${unit.number}"]`:`.practice-tabs [data-index="${index}"]`;
        await evaluate(`document.querySelector(${JSON.stringify(tabSelector)}).click()`);
        await wait(`document.querySelector(${JSON.stringify(tabSelector)})?.getAttribute('aria-pressed')==='true'`);
        let audioStatus=null;
        if(skill==='listening'){
          await wait('document.querySelector("audio").readyState>=1||Boolean(document.querySelector("audio").error)');
          const audio=await evaluate('(()=>{const a=document.querySelector("audio");return {src:decodeURIComponent(new URL(a.currentSrc).pathname),duration:a.duration,error:a.error?.code||null}})()');
          audioStatus=audio;
          if(audio.error||!(audio.duration>30)||audio.src!=='/'+data.audio[unit.number].path)report.issues.push({book,test,skill,unit:index+1,code:'audio-metadata',...audio});
        }
        const questions=skill==='listening'?unit.questions:skill==='reading'?unit.groups.flatMap(g=>g.questions):skill==='writing'?[unit]:[{id:`notes-${unit.part}`}], expected=questions.map(q=>q.id).sort();
        const fields=skill==='listening'?'.listening-sheet [data-response]':'.practice-editor [data-answer]';
        const actual=await evaluate(`(()=>{
          const fields=[...document.querySelectorAll(${JSON.stringify(fields)})];
          const root=document.querySelector(${JSON.stringify(selector)});
          const ids=[...root.querySelectorAll('[id]')].map(e=>e.id);
          return {ids:[...new Set(fields.map(e=>e.dataset.response||e.dataset.answer))].sort(),
            duplicateIds:ids.filter((id,i)=>ids.indexOf(id)!==i),
            disabled:fields.filter(e=>e.disabled).length,
            emptyOptions:fields.filter(e=>e.tagName==='SELECT'&&e.options.length<2).length,
            imageCount:root.querySelectorAll('img').length,
            partTotals:[...document.querySelectorAll('.progress-part h3 span')].map(e=>Number(e.textContent.split('/')[1])),
            layoutKinds:[...root.querySelectorAll('.listening-layout-block')].map(e=>e.querySelector('.layout-table')?'table':e.querySelector('.layout-flow')?'flow-chart':'text'),
            overflow:document.documentElement.scrollWidth>innerWidth+2};
        })()`);
        const row={book,test,skill,unit:index+1,questions:expected.length,...actual,...(audioStatus?{audio:audioStatus}:{})};report.screens.push(row);
        if(JSON.stringify(actual.ids)!==JSON.stringify(expected))report.issues.push({...row,code:'answer-controls',expected});
        if(actual.duplicateIds.length||actual.disabled||actual.emptyOptions||actual.overflow)report.issues.push({...row,code:'render-integrity'});
        if(skill==='listening'&&actual.partTotals.some(n=>n!==10))report.issues.push({...row,code:'part-scoring-count'});
        const sample=book===13&&test===1&&index===0&&skill==='reading'?'reading-table':
          book===18&&test===1&&index===0&&skill==='listening'?'listening-form':
          actual.layoutKinds.includes('flow-chart')?`${skill}-flow`:
          book===4&&test===1&&index===0&&['listening','reading'].includes(skill)?`c4-${skill}-source`:
          book===11&&test===1&&index===1&&skill==='reading'?'c11-diagram-source':
          book===11&&test===3&&index===2&&skill==='listening'?'c11-listening-table':
          book===11&&test===4&&index===1&&skill==='listening'?'c11-listening-map':
          book===10&&test===1&&index===0&&skill==='reading'?'c10-table-source':null;
        const capture=sample&&!sampled.has(sample);
        const target=capture?(sample==='reading-table'?'.layout-table':sample.endsWith('-flow')?'.layout-flow':sample==='c11-diagram-source'?'.practice-editor section:last-child img':sample==='c10-table-source'?'.practice-editor section:last-child img':selector):selector;
        if(capture){
          sampled.add(sample);
          await screenshot(`${sample}.png`,target);
        }
        if(['listening','reading'].includes(skill)){
          await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
          if(skill==='reading')await evaluate(`document.querySelector('[data-reading-panel="questions"]')?.click()`);
          await evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))');
          const mobile=await evaluate(`({overflow:document.documentElement.scrollWidth>392||innerWidth>392, width:document.documentElement.scrollWidth,viewport:innerWidth})`);
          row.mobile=mobile;
          if(mobile.overflow)report.issues.push({book,test,skill,unit:index+1,code:'mobile-overflow',...mobile});
          if(capture)await screenshot(`${sample}-mobile.png`,target);
          await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
        }
      }
    }
    console.log(`C${book}: checked all four skills`);
  }
  console.log(JSON.stringify({screens:report.screens.length,issues:report.issues.length,runtimeErrors:report.runtimeErrors.length,screenshots:report.screenshots.length}));
  if(report.issues.length||report.runtimeErrors.length)process.exitCode=1;
} finally {
  await writeFile(path.join(out,'report.json'),JSON.stringify(report,null,2)+'\n');
  if(ws?.readyState===WebSocket.OPEN&&closeBrowser){try{await closeBrowser();}catch{}}
  if(ws){try{ws.close();}catch{}}
  chrome.kill();server.kill();
}
