import { normalizeAnswer } from '../core.js';
// Several printed blanks can belong to one scoring point. Keep the saved
// value a string so existing drafts, history snapshots and grading still work.
export function compoundAnswerValues(value,{count,joiner}){
  const text=String(value||'');
  const separator=new RegExp(joiner.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),'i');
  let parts=text.split(separator);
  if(parts.length===1){
    const words=text.trim().split(/\s+/);
    if(words.length===count)parts=words;
  }
  if(parts.length>count)parts=[...parts.slice(0,count-1),parts.slice(count-1).join(joiner)];
  return Array.from({length:count},(_,i)=>parts[i]||'');
}
export function joinCompoundAnswer(values,joiner){
  return values.every(value=>!String(value).trim())?'':values.join(joiner);
}
export function practiceRemaining(state,now=Date.now()){return state.deadline ? Math.max(0,Math.ceil((state.deadline-now)/1000)) : state.remaining;}
export function pausePractice(state,now=Date.now()){state.remaining=practiceRemaining(state,now);state.deadline=null;return state;}
export function readingItems(data){return (data.passages||[]).flatMap(p=>(p.groups||[]).flatMap(g=>g.questions||[]));}
export function readingReport(data,answers){
  const seen=new Set();
  const sourceGroups=new Map();
  const sourceQuestionGroups=new Map();
  for(const q of readingItems(data)){
    const spec=q.answer?.orderIndependentGroup;
    if(!Array.isArray(spec?.numbers)||!Array.isArray(spec?.choices))continue;
    const key=spec.numbers.join('-');
    if(!sourceGroups.has(key))sourceGroups.set(key,{choices:spec.choices,used:new Set()});
    sourceQuestionGroups.set(q.id,sourceGroups.get(key));
  }
  const multiLetterGroups=new Map();
  for(const passage of data.passages||[])for(const group of passage.groups||[]){
    const questions=group.questions||[];
    if(questions.length<2||group.type!=='multiple-choice')continue;
    const first=questions[0].answer?.accepted;
    if(!Array.isArray(first)||first.length!==questions.length||!first.every(a=>/^[A-Z]$/i.test(a)))continue;
    const signature=first.map(normalizeAnswer).sort().join('|');
    if(!questions.every(q=>Array.isArray(q.answer?.accepted)&&q.answer.accepted.map(normalizeAnswer).sort().join('|')===signature))continue;
    const used=new Set();
    for(const question of questions)multiLetterGroups.set(question.id,{accepted:first,used});
  }
  return readingItems(data).filter(q=>{if(seen.has(q.id))return false;seen.add(q.id);return true;}).map(q=>{
    const accepted=q.answer?.accepted || data.answerKey?.[q.number]?.accepted;
    const multiLetters=multiLetterGroups.get(q.id);
    const given=normalizeAnswer(answers[q.id]);
    let correct=Array.isArray(accepted)&&accepted.length ? accepted.some(a=>normalizeAnswer(a)===given) : null;
    if(multiLetters&&correct){correct=!multiLetters.used.has(given);multiLetters.used.add(given);}
    const sourceGroup=sourceQuestionGroups.get(q.id);
    if(sourceGroup&&correct){
      const choice=sourceGroup.choices.findIndex((variants,i)=>!sourceGroup.used.has(i)&&variants.some(v=>normalizeAnswer(v)===given));
      correct=choice>=0;
      if(correct)sourceGroup.used.add(choice);
    }
    return {id:q.id,number:q.number,given:answers[q.id]||'',accepted:accepted||null,
      correct};
  });
}
export function loadPractice(key,skill,storage=localStorage){
  const initial={version:1,skill,index:0,answers:{},flags:[],remaining:skill==='speaking'?120:3600,deadline:null,submitted:null};
  try{const s=JSON.parse(storage.getItem(key));if(s?.version===1&&s.skill===skill&&s.answers&&typeof s.answers==='object'&&Array.isArray(s.flags)&&Number.isFinite(s.remaining)&&s.remaining>=0)return {...initial,...s};}catch{}
  return initial;
}
export function assetURL(base,path){
  if(typeof path!=='string'||!/^\.\/assets\/[\w.-]+$/.test(path))throw new Error('Invalid asset path');
  return base+path.slice(2);
}
