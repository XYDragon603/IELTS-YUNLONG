// Check internal answer/control consistency; this cannot certify source answers.
import {readFile,writeFile,mkdir,stat} from 'node:fs/promises';
import {readingReport} from '../../frontend/lib/practice-model.js';
import {adaptImportedListening} from '../../frontend/lib/imported-listening.js';
import {questionScore,questionWeight} from '../../frontend/lib/study-model.js';
import {normalizeAnswer} from '../../frontend/core.js';
import {createReadStream} from 'node:fs';
import {createHash} from 'node:crypto';

const load=async path=>JSON.parse(await readFile(path,'utf8'));
const hashes=new Map();
async function digest(file){if(hashes.has(file))return hashes.get(file);const hash=createHash('sha256');for await(const chunk of createReadStream(file))hash.update(chunk);const value=hash.digest('hex');hashes.set(file,value);return value;}
const result={papers:0,scoringPoints:0,issues:[],audioFiles:0,pdfSources:0};
const pdfs=new Set();
for(let book=4;book<=20;book++){
 if(book===12)continue;
 for(let test=1;test<=4;test++)for(const skill of ['reading','listening']){
  const folder=`resources/cambridge/c${book}/test-${test}`,data=await load(`${folder}/${skill}.json`);
  const issue=(code,number,detail)=>result.issues.push({book,test,skill,code,number,detail});
  result.papers++;
  const source=data.sources.paper;
  if(await digest(source.path)!==source.sha256)issue('pdf-hash',null,source.path);
  pdfs.add(source.path);
  if(skill==='listening'){
   const paper=adaptImportedListening(data,await load(`${folder}/audioscript.json`));
   for(const part of paper.parts){
    const media=paper.audio[part.number];
    if(!media?.path||!(await stat(media.path)).size)issue('audio-missing',part.number,media);
    if(media?.sha256&&await digest(media.path)!==media.sha256)issue('audio-hash',part.number,media.path);
    result.audioFiles++;
    for(const q of part.questions){
     const weight=questionWeight(q);result.scoringPoints+=weight;
     const given=['multiple','multiple-text'].includes(q.type)?(q.acceptedChoices?q.acceptedChoices.map(v=>v[0]):q.accepted?.slice(0,weight)):q.accepted?.[0];
     const score=questionScore(q,given);
     if(score!==weight)issue('reference-score',q.numbers,{given,score,weight});
     if(q.options?.length){
      const allowed=new Set(q.options.map(o=>normalizeAnswer(o.value)));
      const keys=q.acceptedChoices?q.acceptedChoices.flat():q.accepted||[];
      for(const key of keys)if(!allowed.has(normalizeAnswer(key)))issue('key-not-in-options',q.numbers,key);
     }
    }
   }
  }else{
   const answers={},used=new Map();
   for(const p of data.passages)for(const g of p.groups)for(const q of g.questions){
    const accepted=q.answer?.accepted||data.answerKey?.[q.number]?.accepted||[];
    const unordered=q.answer?.orderIndependentGroup;
    let chosen=accepted[0];
    if(unordered){
     const key=unordered.numbers.join('-'),index=used.get(key)||0;
     chosen=unordered.choices[index]?.[0];used.set(key,index+1);
    }else if(g.type==='multiple-choice'&&g.questions.length>1&&accepted.length===g.questions.length&&accepted.every(a=>/^[A-Z]$/i.test(a))&&g.questions.every(other=>JSON.stringify(other.answer?.accepted)===JSON.stringify(accepted))){
     chosen=accepted[g.questions.indexOf(q)];
    }
    answers[q.id]=chosen;
    const options=q.options?.length?q.options:g.options||[];
    if(options.length){
     const allowed=new Set(options.map(o=>normalizeAnswer(o.value)));
     for(const key of accepted)if(!allowed.has(normalizeAnswer(key)))issue('key-not-in-options',q.number,key);
     if(Array.isArray(q.options)&&!q.options.length&&g.options?.length)issue('empty-local-options-mask-group',q.number,g.type);
    }
   }
   const rows=readingReport(data,answers);result.scoringPoints+=rows.length;
   for(const row of rows)if(row.correct!==true)issue('reference-score',row.number,row);
  }
 }
}
result.pdfSources=pdfs.size;
await mkdir('artifacts',{recursive:true});
await writeFile('artifacts/practice-behavior-audit.json',JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({...result,issues:result.issues.slice(0,35)},null,2));
console.log('Total issues:',result.issues.length);
