// Read-only inventory of the layouts that the practice pages can actually use.
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import path from 'node:path';
import { adaptImportedListening } from '../../frontend/lib/imported-listening.js';
import { layoutBlanks, usableLayouts, renderLayout, tableGridValid } from '../../frontend/lib/listening-layouts.js';
import { usableQuestionGroups } from '../../frontend/lib/listening-question-groups.js';

const root = path.resolve('resources/cambridge');
const read = async file => { try { return JSON.parse(await readFile(file, 'utf8')); } catch (e) { if(e.code === 'ENOENT') return null; throw e; } };
const completion = /^(?:(notes?|summary|table|sentence|flow-chart|form)-completion|diagram-label(?:ing|-completion))$/;
const report = { date: '2026-10-29', scope: 'Cambridge 4–20; effective listening and reading layouts; C12 withheld', officialAccuracyVerified: false,
  officialReference: 'https://ielts.org/take-a-test/preparation-resources/sample-test-questions/academic-test', papers: [], issues: [] };
for (let book = 4; book <= 20; book++) for (let test = 1; test <= 4; test++) for (const skill of ['listening', 'reading']) {
  const folder = path.join(root, `c${book}`, `test-${test}`), data = await read(path.join(folder, `${skill}.json`));
  const row = { book, test, skill, present: !!data && book!==12, withheld:book===12, questionCount: 0, imageQuestions: 0, inlineQuestions: 0, nativeQuestions: 0, missingTextPrompts: 0, kinds: {}, groups: [] };
  report.papers.push(row);
  if (!row.present) continue;
  const file = await read(path.join(folder, `${skill}-layouts.json`));
  const active = file?.book === book && file?.test === test && file?.source?.sha256 === data.sources?.paper?.sha256;
  const layouts = active ? file.layouts || [] : [];
  const issue = (code, detail) => report.issues.push({ book, test, skill, code, detail });
  if (file && !active) issue('inactive-layout-file', 'Layout identity or PDF SHA does not match');
  let units;
  if (skill === 'listening') {
    try { units = adaptImportedListening(data, await read(path.join(folder, 'audioscript.json'))).parts; }
    catch(e) { issue('question-adapter', e.message); continue; }
  } else units = data.passages || [];
  const allNumbers = [], used = new Set();
  for (const unit of units) {
    if(skill === 'listening') {
      const accepted = data.sourceDisplay === 'image' ? [] : usableLayouts(layouts, unit);
      const native = data.sourceDisplay === 'image' ? [] : usableQuestionGroups(unit);
      if((unit.questionGroups||[]).length!==native.length)issue('unusable-question-group',unit.number);
      const nativeOwners=new Map(native.flatMap(g=>g.questionNumbers.map(n=>[n,g])));
      const owners = new Map();
      for(const layout of accepted) {
        used.add(layout);
        for(const n of layout.questionNumbers) { if(owners.has(n)) issue('overlapping-layouts', n); owners.set(n, layout); }
      }
      for(const q of unit.questions) {
        const numbers = q.numbers || [q.number], layout = owners.get(numbers[0]);
        allNumbers.push(...numbers);
        const nativeGroup=nativeOwners.get(numbers[0]);
        if(layout&&nativeGroup)issue('overlapping-question-group',numbers);
        const mode = data.sourceDisplay === 'image' ? 'source-image' : layout ? `inline-${layout.kind}` : nativeGroup ? `native-${nativeGroup.kind}` : 'separate-answer';
        row.groups.push({ numbers, type: q.type, mode, completion: q.type === 'text' || q.type === 'multiple-text' });
        if (mode === 'source-image') row.imageQuestions += numbers.length;
        if (layout) row.inlineQuestions += numbers.length;
        if (nativeGroup) row.nativeQuestions += numbers.length;
        if (!q.prompt && !layout && mode !== 'source-image') issue('empty-prompt', numbers);
        if (/^Question \d+$/.test(q.prompt) && !layout && mode !== 'source-image') issue('placeholder-prompt', numbers);
      }
    } else for(const group of unit.groups || []) {
      const numbers = group.questions.map(q => q.number); allNumbers.push(...numbers);
      const layout = layouts.find(l => { const blanks = layoutBlanks(l); return blanks.length === numbers.length && new Set(blanks).size === blanks.length && numbers.every(n => blanks.includes(n)); });
      if (layout) used.add(layout);
      const mode = group.type === 'source-paper' ? 'source-image' : layout ? `inline-${layout.kind}` : group.presentation==='native' ? `native-${group.type}` : 'separate-answer';
      const sourceImages = group.assets || (group.asset ? [group.asset] : []);
      row.groups.push({ numbers, type: group.type, mode, completion: completion.test(group.type), sourceImages:sourceImages.length });
      if(mode === 'source-image') row.imageQuestions += numbers.length;
      if(layout) row.inlineQuestions += numbers.length;
      if(mode.startsWith('native-'))row.nativeQuestions += numbers.length;
      for(const q of group.questions) if(!q.prompt && !layout && mode !== 'source-image') {
        row.missingTextPrompts++;
        if(!sourceImages.length) issue('empty-prompt-without-image', q.number);
      }
      if(completion.test(group.type) && !layout) issue('completion-without-inline-layout', numbers);
    }
  }
  row.questionCount = allNumbers.length;
  if(JSON.stringify([...allNumbers].sort((a,b)=>a-b)) !== JSON.stringify(Array.from({length:40},(_,i)=>i+1))) issue('numbering', allNumbers);
  for(const layout of used) {
    row.kinds[layout.kind] = (row.kinds[layout.kind] || 0) + 1;
    const blanks = layoutBlanks(layout);
    if(JSON.stringify([...blanks].sort((a,b)=>a-b)) !== JSON.stringify([...layout.questionNumbers].sort((a,b)=>a-b))) issue('declared-blanks', layout.questionNumbers);
    try {
      const html = renderLayout(layout, { blank: n => `<input data-audit="${n}">`, imageURL: asset => asset.asset });
      const actual = [...html.matchAll(/data-audit="(\d+)"/g)].map(m=>Number(m[1]));
      if(JSON.stringify(actual.sort((a,b)=>a-b)) !== JSON.stringify([...blanks].sort((a,b)=>a-b))) issue('rendered-blanks', layout.questionNumbers);
    } catch(e) { issue('layout-render', e.message); }
    if(layout.kind === 'table' && !tableGridValid(layout)) issue('table-width', layout.questionNumbers);
  }
  for(const layout of layouts) if(!used.has(layout) && data.sourceDisplay !== 'image') issue('unused-layout', layout.questionNumbers);
}
report.summary = [];
for(let book=4;book<=20;book++) {
  const rows = report.papers.filter(p=>p.book===book), summary = {book, present:rows.filter(p=>p.present).length, questions:0, imageQuestions:0, inlineQuestions:0, nativeQuestions:0, separateCompletionQuestions:0, missingTextPrompts:0, kinds:{}};
  for(const row of rows) {
    for(const key of ['questions','imageQuestions','inlineQuestions','nativeQuestions']) summary[key] += row[key==='questions'?'questionCount':key];
    summary.separateCompletionQuestions += row.groups.filter(g=>g.completion&&g.mode==='separate-answer').reduce((s,g)=>s+g.numbers.length,0);
    summary.missingTextPrompts += row.missingTextPrompts;
    for(const [kind,count] of Object.entries(row.kinds)) summary.kinds[kind]=(summary.kinds[kind]||0)+count;
  }
  report.summary.push(summary);
}
await mkdir('artifacts', {recursive:true});
await writeFile('artifacts/exam-template-audit.json', JSON.stringify(report,null,2)+'\n');
console.table(report.summary);
console.log('Issues:', report.issues.length, Object.fromEntries([...new Set(report.issues.map(i=>i.code))].map(code=>[code,report.issues.filter(i=>i.code===code).length])));
console.log(JSON.stringify(report.issues.slice(0,15),null,2));
