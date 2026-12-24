import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {layoutBlanks,layoutPrompt,renderLayout} from '../frontend/lib/listening-layouts.js';
import {readingReport,compoundAnswerValues} from '../frontend/lib/practice-model.js';

const load=async (test,name)=>JSON.parse(await readFile(`resources/cambridge/c9/test-${test}/${name}.json`,'utf8'));

test('C9 completion groups have usable layouts and sentence endings retain their option bank',async()=>{
  let points=0,groups=0;
  for(let t=1;t<=4;t++){
    const paper=await load(t,'reading'),file=await load(t,'reading-layouts');
    assert.equal(file.source.sha256,paper.sources.paper.sha256);
    for(const layout of file.layouts){
      const blanks=layoutBlanks(layout);
      assert.deepEqual(blanks.toSorted((a,b)=>a-b),layout.questionNumbers);
      assert.equal(new Set(blanks).size,blanks.length);
      const group=paper.passages.flatMap(p=>p.groups).find(g=>g.questions.map(q=>q.number).join()===layout.questionNumbers.join());
      assert.ok(group);
      for(const n of blanks)assert.ok(layoutPrompt(layout,n));
      const html=renderLayout(layout,{blank:n=>`<input data-test="${n}">`,imageURL:a=>a.asset});
      assert.deepEqual([...html.matchAll(/data-test="(\d+)"/g)].map(m=>Number(m[1])).toSorted((a,b)=>a-b),layout.questionNumbers);
      points+=blanks.length;groups++;
    }
    for(const group of paper.passages.flatMap(p=>p.groups)){
      if(/-completion$|^diagram-labeling$/.test(group.type))assert.ok(file.layouts.some(l=>l.questionNumbers.join()===group.questions.map(q=>q.number).join()));
    }
    if(t===2){
      const group=paper.passages[2].groups.find(g=>g.questionRange[0]===38);
      assert.equal(group.type,'matching-sentence-endings');
      assert.equal(group.presentation,'native');
      assert.deepEqual(group.options.map(o=>o.value),['A','B','C','D','E']);
      assert.ok(group.options.every(o=>o.label.length>20));
    }
  }
  assert.equal(points,29);assert.equal(groups,6);
});

test('the two Voyager double gaps each retain one score and accept either order',async()=>{
  const paper=await load(3,'reading');
  const layout=(await load(3,'reading-layouts')).layouts.find(l=>l.questionNumbers[0]===33);
  const given={q33:'Saturn and Jupiter',q35:'circuits and sensors'};
  const rows=readingReport(paper,given).filter(r=>[33,35].includes(r.number));
  assert.equal(rows.length,2);assert.ok(rows.every(r=>r.correct));
  assert.ok(readingReport(paper,{q33:'Jupiter and Jupiter',q35:'sensors'}).filter(r=>[33,35].includes(r.number)).every(r=>!r.correct));
  assert.deepEqual(compoundAnswerValues(' and Saturn',layout.answerParts[33]),['','Saturn']);
  assert.deepEqual(compoundAnswerValues('sensors circuits',layout.answerParts[35]),['sensors','circuits']);
  assert.match(layoutPrompt(layout,33),/【33】____ and ____/);
  assert.match(layoutPrompt(layout,35),/【35】____ and ____/);
});

test('the turbine crop and all answer fields stay inside the original diagram',async()=>{
  const diagram=(await load(3,'reading-layouts')).layouts.find(l=>l.kind==='diagram');
  const bytes=await readFile(`resources/cambridge/c9/test-3/${diagram.asset.asset}`);
  const {createHash}=await import('node:crypto');
  assert.equal(createHash('sha256').update(bytes).digest('hex'),diagram.asset.sha256);
  assert.deepEqual(diagram.fields.map(f=>f.number),[23,24,25,26]);
  for(const {box:[top,left,bottom,right]} of diagram.fields){
    assert.ok(top>=0&&left>=0&&bottom<=1&&right<=1&&top<bottom&&left<right);
  }
});
