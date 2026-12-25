import test from 'node:test';
import assert from 'node:assert/strict';
import { usableLayouts, layoutHTML, layoutBlanks, layoutPrompt, withLayoutPrompts, renderLayout, tableGridValid } from '../frontend/lib/listening-layouts.js';

const part = { number: 1, questions: [1, 2, 3].map(n => ({ id: `q${n}`, number: n, numbers: [n], type: 'text' })) };
const table = { part: 1, kind: 'table', questionNumbers: [1, 2], columns: ['Name', 'Note'], rows: [[['The {{1}}'], ['<b>£{{2}}</b> per person', 'Quite expensive']]] };

test('merged table cells retain their blanks and reject broken row geometry', () => {
  const merged = { ...table, rows: [[{ text: 'Room {{1}}', rowSpan: 2 }, 'first task'], ['second task {{2}}']] };
  assert.ok(tableGridValid(merged));
  assert.deepEqual(layoutBlanks(merged), [1, 2]);
  assert.equal(layoutPrompt(merged, 1), 'Room 【1】____');
  assert.equal(usableLayouts([merged], part).length, 1);
  const html = layoutHTML(merged, part, {q1:'Kitchen', q2:'paint'});
  assert.ok(html.includes('rowspan="2"'));
  assert.equal((html.match(/data-response=/g) || []).length, 2);
  assert.equal((html.match(/class="layout-question-number"/g) || []).length, 2);
  for (const rows of [
    [[{text:'Room',rowSpan:3},'{{1}}'],['{{2}}']],
    [[{text:'Room',rowSpan:2},'{{1}}'],['extra','{{2}}']],
    [['{{1}}'],['{{2}}']],
    [[{text:'Room',rowSpan:'2'},'{{1}}'],['{{2}}']]
  ]) {
    const invalid={...merged,rows};
    assert.equal(tableGridValid(invalid),false);
    assert.equal(usableLayouts([invalid],part).length,0);
    assert.throws(()=>renderLayout(invalid,{blank:n=>String(n)}),/Invalid table geometry/);
  }
});

test('a review excerpt preserves two printed spaces under one question number',()=>{
  const layout={kind:'sentences',questionNumbers:[23,24],lines:['Choose {{23}} at home and {{24}} outside.'],answerParts:{23:{count:2,joiner:' and '}}};
  assert.deepEqual(layoutBlanks(layout),[23,24]);
  assert.equal(layoutPrompt(layout,23),'Choose 【23】____ and ____ at home and ____ outside.');
  assert.equal(layoutPrompt(layout,24),'Choose ____ and ____ at home and 【24】____ outside.');
});

test('layouts are used only when their blanks match their declared text questions', () => {
  assert.deepEqual(layoutBlanks(table), [1, 2]);
  assert.equal(usableLayouts([table], part).length, 1);
  assert.equal(usableLayouts([{ ...table, part: 2 }], part).length, 0);
  assert.equal(usableLayouts([{ ...table, questionNumbers: [1, 2, 3] }], part).length, 0);
  assert.equal(usableLayouts([{ ...table, rows: [[['{{1}} {{1}}'], ['{{2}}']]] }], part).length, 0);
  const choice = { ...part, questions: part.questions.map(q => q.number === 2 ? { ...q, type: 'single' } : q) };
  assert.equal(usableLayouts([table], choice).length, 0);
});

test('layout text is escaped and each blank becomes an answer input bound to its question', () => {
  const html = layoutHTML(table, part, { q2: '"30"' });
  assert.ok(html.includes('&lt;b&gt;£'));
  assert.ok(!html.includes('<b>'));
  assert.equal((html.match(/data-response="q\d"/g) || []).length, 2);
  assert.ok(html.includes('id="study-q-q1"'));
  assert.ok(html.includes('value="&quot;30&quot;"'));
  assert.ok(html.includes('Questions 1–2'));
  const notes = layoutHTML({ part: 1, kind: 'notes', questionNumbers: [1, 2, 3], title: 'Notes', lines: [{ text: 'Topic', heading: true }, { text: 'size: {{1}}', level: 1, bullet: true }, 'cost {{2}} and {{3}}'] }, part);
  assert.ok(notes.includes('class="is-heading"'));
  assert.ok(notes.includes('level-1 is-bullet'));
  assert.ok(!notes.includes('Questions 1–3'));
});

test('form layouts render label/value rows and section headings with their blanks', () => {
  const form = { part: 1, kind: 'form', questionNumbers: [1, 2], rows: ['Details', ['Name:', 'Sophie Bird'], ['Place:', ['the {{1}}', '{{2}} Street']]] };
  assert.deepEqual(layoutBlanks(form), [1, 2]);
  assert.equal(usableLayouts([form], part).length, 1);
  const html = layoutHTML(form, part);
  assert.ok(html.includes('class="form-heading"'));
  assert.ok(html.includes('<th scope="row"><div>Name:</div></th>'));
  assert.equal((html.match(/data-response=/g) || []).length, 2);
});

test('the shared renderer takes the caller\'s answer control and omits an empty table header', () => {
  const html = renderLayout({ kind: 'table', questionNumbers: [8], columns: ['', ''], rows: [[['Middle Ages'], ['by the {{8}}']]] }, { blank: n => `<input data-answer="q${n}">` });
  assert.ok(html.includes('<input data-answer="q8">'));
  assert.ok(!html.includes('<thead>'));
});

test('diagram fields preserve source geometry and provide review text', () => {
  const diagram = {kind:'diagram',questionNumbers:[20],asset:{asset:'diagram.png',width:900,height:600},fields:[{number:20,box:[.1,.2,.15,.4],prompt:'A pair of {{20}} are lifted.'}]};
  const options={blank:n=>`<input data-answer="q${n}">`,imageURL:asset=>'/local/'+asset.asset};
  assert.deepEqual(layoutBlanks(diagram),[20]);
  assert.equal(layoutPrompt(diagram,20),'A pair of 【20】____ are lifted.');
  const html=renderLayout(diagram,options);
  assert.ok(html.includes('src="/local/diagram.png" width="900" height="600"'));
  assert.ok(html.includes('data-answer="q20"'));
  assert.ok(html.includes('top:10%;left:20%;width:20%'));
  assert.throws(()=>renderLayout({...diagram,fields:[{...diagram.fields[0],box:[.3,.2,.1,.4]}]},options),/Invalid diagram answer position/);
  assert.throws(()=>renderLayout(diagram,{blank:options.blank}),/source image is missing/);
});

test('sentence completion keeps the exact word limit and one answer control per blank', () => {
  const layout={part:1,kind:'sentences',questionNumbers:[1,2],instructions:['Complete the sentences below.','Write ONE WORD ONLY for each answer.'],lines:['Visit the {{1}}.','Take {{2}}.']};
  assert.equal(usableLayouts([layout],part).length,1);
  const html=layoutHTML(layout,part);
  assert.ok(html.includes('Write ONE WORD ONLY for each answer.'));
  assert.equal((html.match(/data-response=/g)||[]).length,2);
});

test('one question with two printed gaps gets two fields that restore a saved answer',()=>{
  const part={number:2,questions:[{id:'q12',number:12,type:'text'}]};
  const layout={part:2,kind:'notes',questionNumbers:[12],lines:['between {{12}}'],answerParts:{12:{count:2,joiner:' and '}},showRange:false};
  assert.equal(usableLayouts([layout],part).length,1);
  const html=layoutHTML(layout,part,{q12:'Friday and Sunday'});
  assert.equal((html.match(/data-answer-part=/g)||[]).length,2);
  assert.match(html,/value="Friday"[\s\S]*<\/span> and <span[\s\S]*value="Sunday"/);
  assert.equal(new Set([...html.matchAll(/<input id="([^"]+)"/g)].map(m=>m[1])).size,2);
});

test('listening gaps can be typed on a printed plan, and an incomplete plan falls back to the plain list',()=>{
  const part={number:2,questions:[{id:'q12',number:12,type:'text'}]};
  const plan={part:2,kind:'diagram',questionNumbers:[12],asset:{asset:'./plan.png',width:800,height:600,alt:'Plan'},fields:[{number:12,prompt:'{{12}} Area',box:[.1,.2,.2,.4]}]};
  assert.equal(usableLayouts([plan],part).length,1);
  const html=layoutHTML(plan,part,{q12:'Forest'},asset=>`/files/${asset.asset}`);
  assert.match(html,/src="\/files\/\.\/plan\.png"/);assert.match(html,/top:10%;left:20%/);assert.match(html,/data-response="q12" value="Forest"/);
  for(const broken of [{asset:undefined},{fields:[{...plan.fields[0],box:[.2,.2,.1,.4]}]}])assert.equal(usableLayouts([{...plan,...broken}],part).length,0);
});

test('gaps answered in either order fill two slots of one question and are never split',()=>{
  const part={number:1,questions:[{id:'q2',number:2,numbers:[2,3],type:'multiple-text'},{id:'q4',number:4,type:'text'}]};
  const layout={part:1,kind:'form',questionNumbers:[2,3,4],rows:[['Invite:',['the {{2}}','all the {{3}}']],['Date:','{{4}}']]};
  assert.equal(usableLayouts([layout],part).length,1);
  const html=layoutHTML(layout,part,{q2:['staff','students']});
  assert.match(html,/data-response="q2" data-slot="0" value="staff"/);assert.match(html,/data-response="q2" data-slot="1" value="students"/);
  assert.equal((html.match(/id="study-q-q2"/g)||[]).length,1);
  const half={...layout,questionNumbers:[2,4],rows:[['Invite:','the {{2}}'],['Date:','{{4}}']]};
  assert.equal(usableLayouts([half],part).length,0);
});

test('a blank printed without words is named by its form label, table row and column, or the line above', () => {
  const grid = { kind: 'table', columns: ['Date', 'Event', 'Price'], rows: [['19 Oct', '{{1}}', '£{{2}}'], ['{{3}}', 'Talk', '']] };
  assert.equal(layoutPrompt(grid, 1), '19 Oct – Event: 【1】____');
  assert.equal(layoutPrompt(grid, 3), 'Date: 【3】____');
  const form = { kind: 'form', rows: ['Details', ['Postcode:', '{{1}}'], ['Which meals?', '{{2}}'], 'Crime number', ['', '{{3}}']] };
  assert.equal(layoutPrompt(form, 1), 'Postcode: 【1】____');
  assert.equal(layoutPrompt(form, 2), 'Which meals? 【2】____');
  assert.equal(layoutPrompt(form, 3), 'Crime number: 【3】____');
  const notes = { kind: 'notes', lines: ['Ask guests to bring:', { text: '– {{1}}' }, { text: '– {{2}}' }] };
  assert.equal(layoutPrompt(notes, 2), 'Ask guests to bring: – 【2】____');
  assert.equal(layoutPrompt({ kind: 'notes', lines: ['{{1}}'] }, 1), '【1】____');
});

test('review prompts use the printed line instead of an imported paraphrase', () => {
  const paper = { parts: [{ ...part, questions: part.questions.map(q => ({ ...q, prompt: 'Paraphrase giving away roof' })) }] };
  const [first, second, third] = withLayoutPrompts(paper, [table]).parts[0].questions;
  assert.equal(first.prompt, 'The 【1】____');
  assert.equal(second.prompt, '<b>£【2】____</b> per person');
  assert.equal(third.prompt, 'Paraphrase giving away roof');
  assert.equal(paper.parts[0].questions[0].prompt, 'Paraphrase giving away roof');
  const pair = { number: 1, questions: [{ id: 'q1', number: 1, numbers: [1, 2], type: 'multiple-text', prompt: 'x' }] };
  const lines = { part: 1, kind: 'notes', questionNumbers: [1, 2], lines: ['some {{1}}', 'more {{2}}'] };
  assert.equal(withLayoutPrompts({ parts: [pair] }, [lines]).parts[0].questions[0].prompt, 'some 【1】____ / more 【2】____');
});
