import { escapeHTML as esc } from '../core.js';
import { compoundAnswerValues } from './practice-model.js';

// Original-paper layouts (table, notes, form, flow-chart) for listening completion groups.
// Text is transcribed from the paper; {{n}} marks the blank for question n.
const BLANK = /\{\{(\d+)\}\}/g;
const numberOf = q => q.numbers?.[0] ?? q.number;
// Two gaps marked "in either order" are one question holding both numbers; each gap fills its own slot.
const questionsByNumber = part => new Map(part.questions.flatMap(q => (q.type === 'multiple-text' ? q.numbers : [numberOf(q)]).map(n => [n, q])));

const cellLines = cell => [cell && typeof cell === 'object' && !Array.isArray(cell) ? cell.text : cell].flat();
// Account for cells continued from earlier rows when checking the table grid.
export function tableGridValid(layout) {
  const width = layout.columns?.length, rows = layout.rows;
  if (!width || !Array.isArray(rows) || !rows.length) return false;
  const occupied = Array(width).fill(0);
  for (let r = 0; r < rows.length; r++) {
    if (!Array.isArray(rows[r])) return false;
    let col = 0;
    for (const cell of rows[r]) {
      while (col < width && occupied[col]) col++;
      const span = cell && !Array.isArray(cell) && typeof cell === 'object' ? cell.rowSpan ?? 1 : 1;
      if (col >= width || !Number.isInteger(span) || span < 1 || r + span > rows.length) return false;
      occupied[col++] = span;
    }
    for (; col < width; col++) if (!occupied[col]) return false;
    for (let c = 0; c < width; c++) if (occupied[c]) occupied[c]--;
  }
  return occupied.every(n => n === 0);
}

function diagramValid({asset,fields}) {
  return [asset?.width,asset?.height].every(n=>Number.isInteger(n)&&n>0)&&Boolean(asset.asset)&&Array.isArray(fields)&&
    fields.every(({box})=>Array.isArray(box)&&box.length===4&&box.every(v=>Number.isFinite(v)&&v>=0&&v<=1)&&box[0]<box[2]&&box[1]<box[3]);
}
function texts(layout) {
  if (layout.kind === 'diagram') return (layout.fields || []).map(field => field.prompt);
  if (layout.kind === 'table') return [...(layout.columns || []), ...(layout.rows || []).flatMap(row => row.flatMap(cellLines))];
  if (layout.kind === 'form') return (layout.rows || []).flat(2);
  if (layout.kind === 'flow-chart') return (layout.steps || []).flat();
  return (layout.lines || []).map(l => typeof l === 'string' ? l : l.text);
}
export function layoutBlanks(layout) {
  return texts(layout).flatMap(t => [...String(t ?? '').matchAll(BLANK)].map(m => Number(m[1])));
}
// One question printed with several gaps ("between ____ and ____"): each gap gets a field, joined into one answer.
function compoundParts(layout,n){
  const parts=layout.answerParts?.[n];
  return Number.isInteger(parts?.count)&&parts.count>=2&&parts.count<=4&&typeof parts.joiner==='string'&&parts.joiner.trim()?parts:null;
}
// A short source-text excerpt for review cards when an inline completion
// question has no standalone OCR prompt. Mark the requested blank when a
// sentence contains more than one answer field.
export function layoutPrompt(layout, number) {
  if (!layout || !Number.isInteger(Number(number))) return null;
  const token = `{{${Number(number)}}}`;
  const source = texts(layout).map(value => String(value ?? '')).find(value => value.includes(token));
  if (!source) return null;
  const index = source.indexOf(token);
  let start = 0, end = source.length;
  if (source.length > 170) {
    const before = source.slice(0, index);
    const prior = [...before.matchAll(/[.!?]\s+/g)].at(-1);
    if (prior) start = prior.index + prior[0].length;
    const following = /[.!?](?:\s|$)/.exec(source.slice(index + token.length));
    if (following) end = index + token.length + following.index + 1;
    if (end - start > 170) {
      start = Math.max(start, index - 70);
      end = Math.min(end, index + token.length + 80);
      if (start > 0) { const nextSpace = source.indexOf(' ', start); if (nextSpace >= 0) start = nextSpace + 1; }
      if (end < source.length) { const priorSpace = source.lastIndexOf(' ', end); if (priorSpace >= start) end = priorSpace; }
    }
  }
  const excerpt = source.slice(start, end).replace(BLANK, (_, n) => {
    const parts=compoundParts(layout,n);
    const gaps=parts?Array(parts.count).fill('____').join(parts.joiner):'____';
    return `${Number(n)===Number(number)?`【${number}】`:''}${gaps}`;
  }).replace(/\s+/g, ' ').trim();
  const text = `${start ? '…' : ''}${excerpt}${end < source.length ? '…' : ''}`;
  if (/[A-Za-z]{2}/.test(text)) return text;
  const label = blankLabel(layout, token);
  return label ? `${label}${label.endsWith('?') ? '' : ':'} ${text}` : text;
}
// Name a blank printed with no words of its own: its form label, its table row and column, or the line above it.
function blankLabel(layout, token) {
  const plain = value => [cellLines(value)].flat().join(' ').replace(BLANK, '____').replace(/^[\s•–-]+|[\s:]+$/g, '').replace(/\s+/g, ' ');
  const worded = value => /[A-Za-z]{2}/.test(value);
  const holds = value => cellLines(value).some(line => String(line ?? '').includes(token));
  if (layout.kind === 'table') {
    const row = layout.rows.find(cells => cells.some(holds));
    // Cells continued from an earlier row shift the columns, so only a full row can name its column.
    const column = row.length === layout.columns.length ? plain(layout.columns[row.findIndex(holds)]) : '';
    return [holds(row[0]) ? '' : plain(row[0]), column].filter(worded).join(' – ');
  }
  if (layout.kind === 'form') {
    const index = layout.rows.findIndex(item => Array.isArray(item) && holds(item[1]));
    const label = index < 0 ? '' : plain(layout.rows[index][0]), above = layout.rows[index - 1];
    // An empty label belongs to the full-width heading printed just above it.
    return worded(label) ? label : typeof above === 'string' ? plain(above) : '';
  }
  const lines = texts(layout), index = lines.findIndex(holds);
  return lines.slice(0, index).map(plain).findLast(worded) || '';
}
// The imported prompts for these questions are paraphrases or bare numbers, and some give away a neighbour's answer.
// The review pages show prompts, so use the printed line instead.
export function withLayoutPrompts(test, layouts) {
  return {...test, parts: test.parts.map(part => {
    const printed = new Map(usableLayouts(layouts, part).flatMap(layout => layout.questionNumbers.map(n => [n, layoutPrompt(layout, n)])));
    return {...part, questions: part.questions.map(q => {
      const lines = [...new Set((q.type === 'multiple-text' ? q.numbers : [numberOf(q)]).map(n => printed.get(n)).filter(Boolean))];
      return lines.length ? {...q, prompt: lines.join(' / ')} : q;
    })};
  })};
}
// A layout is used only when its blanks are exactly its declared questions and each is a text question
// in this part (a shared either-order pair must be wholly inside it); otherwise the questions fall back to the plain list so nothing becomes unanswerable.
export function usableLayouts(layouts, part) {
  const byNumber = questionsByNumber(part);
  return (layouts || []).filter(layout => {
    if (layout?.part !== part.number || !['table', 'notes', 'form', 'flow-chart', 'sentences', 'diagram'].includes(layout.kind)) return false;
    if (layout.kind === 'diagram' && !diagramValid(layout)) return false;
    if (layout.kind === 'table' && !tableGridValid(layout)) return false;
    const blanks = layoutBlanks(layout), declared = layout.questionNumbers || [];
    if (!blanks.length || blanks.length !== new Set(blanks).size || blanks.length !== declared.length) return false;
    return declared.every(n => {
      const q = byNumber.get(n);
      if (!q || !blanks.includes(n)) return false;
      return q.type === 'multiple-text' ? q.numbers.every(m => blanks.includes(m)) : q.type === 'text' && (q.numbers?.length ?? 1) === 1;
    });
  });
}
export function layoutHTML(layout, part, answers = {}, imageURL) {
  const byNumber = questionsByNumber(part);
  const blank = n => {
    const q = byNumber.get(n), id = `study-${q.id}`;
    if(q.type==='multiple-text'){
      const slot=q.numbers.indexOf(n),value=Array.isArray(answers[q.id])?answers[q.id][slot]||'':'';
      return `<span class="layout-blank"${slot?'':` id="study-q-${esc(q.id)}"`}><label class="sr-only" for="${esc(id)}-${slot}">第 ${n} 题（与第 ${q.numbers.filter(m=>m!==n).join('、')} 题顺序不限）</label><span class="layout-question-number" aria-hidden="true">${n}</span><input id="${esc(id)}-${slot}" type="text" data-response="${esc(q.id)}" data-slot="${slot}" value="${esc(value)}" autocomplete="off" spellcheck="false"></span>`;
    }
    const parts=compoundParts(layout,n);
    if(parts){
      const fields=compoundAnswerValues(answers[q.id],parts).map((value,index)=>{
        const partId=index?`${id}-${index+1}`:id;
        return `<span class="layout-answer-part"><label class="sr-only" for="${esc(partId)}">第 ${n} 题，第 ${index+1} 空</label><input id="${esc(partId)}" type="text" data-response="${esc(q.id)}" data-answer-part="${index}" data-answer-joiner="${esc(parts.joiner)}" value="${esc(value)}" autocomplete="off" spellcheck="false"></span>`;
      }).join(esc(parts.joiner));
      return `<span class="layout-blank layout-compound" id="study-q-${esc(q.id)}"><span class="layout-question-number" aria-hidden="true">${n}</span>${fields}</span>`;
    }
    return `<span class="layout-blank" id="study-q-${esc(q.id)}"><label class="sr-only" for="${esc(id)}">第 ${n} 题</label><span class="layout-question-number" aria-hidden="true">${n}</span><input id="${esc(id)}" type="text" data-response="${esc(q.id)}" value="${esc(answers[q.id] || '')}" autocomplete="off" spellcheck="false"></span>`;
  };
  // The range is shown only when the layout covers part of the section; the section heading already names a full one.
  const instructions=(layout.instructions||[]).map(text=>`<p class="listening-instruction">${esc(text)}</p>`).join('');
  return instructions+renderLayout(layout, { blank, imageURL, showRange: layout.showRange ?? layout.questionNumbers.length !== part.questions.length });
}
// Shared renderer: `blank(n)` returns the answer control for question n (listening and reading bind answers differently).
export function renderLayout(layout, { blank, showRange = false, imageURL }) {
  const line = text => esc(String(text ?? '')).replace(BLANK, (_, n) => blank(Number(n)));
  const range = `Questions ${Math.min(...layout.questionNumbers)}–${Math.max(...layout.questionNumbers)}`;
  const head = `${showRange ? `<p class="layout-range">${range}</p>` : ''}${layout.title ? `<h3 class="layout-title">${line(layout.title)}</h3>` : ''}`;
  if (layout.kind === 'diagram') {
    const asset=layout.asset;
    if(!imageURL||!asset||!Number.isInteger(asset.width)||!Number.isInteger(asset.height)||asset.width<=0||asset.height<=0)throw Error('Diagram source image is missing');
    const fields=layout.fields.map(field=>{
      const box=field.box;
      if(!Array.isArray(box)||box.length!==4||box.some(v=>!Number.isFinite(v)||v<0||v>1)||box[0]>=box[2]||box[1]>=box[3])throw Error('Invalid diagram answer position');
      return `<div class="layout-diagram-field" style="top:${box[0]*100}%;left:${box[1]*100}%;width:${(box[3]-box[1])*100}%;height:${(box[2]-box[0])*100}%">${blank(field.number)}</div>`;
    }).join('');
    return `<section class="listening-layout-block"><div class="layout-diagram-scroll" tabindex="0" aria-label="图题，可横向滚动"><div class="layout-diagram"><img src="${esc(imageURL(asset))}" width="${asset.width}" height="${asset.height}" alt="${esc(asset.alt||'原卷图题')}" loading="lazy">${fields}</div></div></section>`;
  }
  if (layout.kind === 'table') {
    if (!tableGridValid(layout)) throw Error('Invalid table geometry');
    return `<section class="listening-layout-block">${head}<div class="layout-table-wrap"><table class="layout-table">${layout.columns.some(c => String(c).trim()) ? `<thead><tr>${layout.columns.map(c => `<th scope="col">${line(c)}</th>`).join('')}</tr></thead>` : ''}<tbody>${layout.rows.map(row => `<tr>${row.map(cell => `<td${cell?.rowSpan > 1 ? ` rowspan="${cell.rowSpan}"` : ''}>${cellLines(cell).map(l => `<div>${line(l)}</div>`).join('')}</td>`).join('')}</tr>`).join('')}</tbody></table></div></section>`;
  }
  // A form is a two-column label/value grid; a plain string row is a section heading across both columns.
  if (layout.kind === 'form') {
    return `<section class="listening-layout-block layout-form">${head}<div class="layout-table-wrap"><table class="layout-table layout-form-table"><tbody>${layout.rows.map(row => typeof row === 'string' ? `<tr class="form-heading"><th colspan="2" scope="colgroup">${line(row)}</th></tr>` : `<tr><th scope="row">${[row[0]].flat().map(l => `<div>${line(l)}</div>`).join('')}</th><td>${[row[1]].flat().map(l => `<div>${line(l)}</div>`).join('')}</td></tr>`).join('')}</tbody></table></div></section>`;
  }
  if (layout.kind === 'flow-chart') {
    return `<section class="listening-layout-block">${head}<ol class="layout-flow">${layout.steps.map(step => `<li>${[step].flat().map(l => `<div>${line(l)}</div>`).join('')}</li>`).join('')}</ol></section>`;
  }
  const lines = layout.lines.map(l => typeof l === 'string' ? { text: l } : l);
  return `<section class="listening-layout-block layout-${layout.kind}">${head}<div class="layout-lines">${lines.map(l => `<p class="${l.heading ? 'is-heading' : ''}${l.level ? ` level-${Math.min(3, l.level)}` : ''}${l.bullet ? ' is-bullet' : ''}">${line(l.text)}</p>`).join('')}</div></section>`;
}
