import { escapeHTML as esc } from '../core.js';
import { imageSizeAttributes } from './practice-images.js';

// Only reviewed, complete groups may replace the source-image presentation.
export function usableQuestionGroups(part) {
  const used=new Set();
  return (part.questionGroups||[]).filter(group=>{
    const numbers=group.questionNumbers;
    if(group.presentation!=='native'||!['single','multiple','matching','map'].includes(group.kind)||
      !Array.isArray(numbers)||!numbers.length||new Set(numbers).size!==numbers.length||
      !Array.isArray(group.instructions)||!group.instructions.length||
      numbers.some(n=>used.has(n)||!part.questions.some(q=>(q.numbers||[q.number]).includes(n)&&q.type!=='text')))return false;
    if(group.kind==='map'&&(!group.asset?.asset||!(group.asset.width>0)||!(group.asset.height>0)))return false;
    if(group.kind==='matching'&&(!Array.isArray(group.options)||!group.options.length))return false;
    // A grouped multi-select must stay within its original scoring group.
    if(part.questions.some(q=>(q.numbers||[q.number]).some(n=>numbers.includes(n))&&
      (q.numbers||[q.number]).some(n=>!numbers.includes(n))))return false;
    numbers.forEach(n=>used.add(n));return true;
  });
}

export function questionGroupHeader(group,imageURL) {
  const numbers=group.questionNumbers;
  const range=numbers.length===1?`Question ${numbers[0]}`:`Questions ${numbers[0]}–${numbers.at(-1)}`;
  const bank=group.kind==='matching'?`<div class="listening-option-bank">${group.optionsTitle?`<h4>${esc(group.optionsTitle)}</h4>`:''}${group.options.map(o=>`<p><strong>${esc(o.value)}</strong><span>${esc(o.label)}</span></p>`).join('')}</div>`:'';
  const example=group.example?`<aside class="listening-example"><strong>Example</strong><p>${esc(group.example.prompt)}</p>${group.example.options.map(o=>`<p${o.value===group.example.answer?' class="example-answer"':''}><b>${esc(o.value)}</b> ${esc(o.label)}${o.value===group.example.answer?' ✓':''}</p>`).join('')}</aside>`:'';
  // A choice group may also carry a printed picture above its questions.
  const map=group.asset?`<figure class="listening-group-map" tabindex="0" aria-label="地图，可横向滚动"><img src="${esc(imageURL(group.asset))}"${imageSizeAttributes(group.asset)} alt="${esc(group.asset.alt||group.title||range)}"></figure>`:'';
  return `<header class="listening-group-heading"><h3>${esc(range)}</h3>${group.instructions.map(t=>`<p class="listening-instruction">${esc(t)}</p>`).join('')}${group.title?`<h4>${esc(group.title)}</h4>`:''}</header>${example}${bank}${map}${group.itemsTitle?`<h4>${esc(group.itemsTitle)}</h4>`:''}`;
}
