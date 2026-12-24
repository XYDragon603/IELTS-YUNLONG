import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {readingReport} from '../frontend/lib/practice-model.js';

const load=async t=>JSON.parse(await readFile(`resources/cambridge/c9/test-${t}/reading.json`,'utf8'));

test('C9 native groups retain complete usable options, examples and source evidence',async()=>{
  let groups=0,points=0,singlePoints=0,sharedPoints=0;
  for(let t=1;t<=4;t++){
    const paper=await load(t);
    const layouts=JSON.parse(await readFile(`resources/cambridge/c9/test-${t}/reading-layouts.json`,'utf8')).layouts;
    const inline=new Set(layouts.flatMap(l=>l.questionNumbers));
    for(const p of paper.passages)for(const g of p.groups){
      if(inline.has(g.questionRange[0]))continue;
      groups++;points+=g.questions.length;
      assert.equal(g.presentation,'native');assert.ok(g.instructions.length>=2);
      assert.equal(g.textReview.sourceSha256,paper.sources.paper.sha256);
      if(g.type==='matching-headings'){
        assert.deepEqual(g.questions.map(q=>q.prompt),['Paragraph B','Paragraph C','Paragraph D','Paragraph E']);
        assert.equal(g.options.length,7);assert.equal(g.example.answer,'v');
      }
      for(const q of g.questions){
        assert.ok(q.prompt&&!q.prompt.includes('\n'));
        assert.equal(q.source.confidence,null);
        const options=q.options||g.options;
        if(options){
          assert.ok(options.every(o=>o.label&&!o.label.includes('请对照')));
          assert.ok(q.answer.accepted.every(a=>options.some(o=>o.value===a)));
        }
        if(q.options){assert.equal(q.options.length,4);singlePoints++;}
      }
      if(g.selectionCount){
        assert.equal(g.selectionCount,g.questions.length);
        assert.ok(g.choicePrompt);sharedPoints+=g.selectionCount;
      }
    }
    assert.equal(paper.questionPresentationReview.reviewedQuestions,40);
    assert.equal(paper.questionPresentationReview.passageProofreadingPending,true);
  }
  assert.deepEqual([groups,points,singlePoints,sharedPoints],[30,131,14,7]);
});

test('source titles are restored without inventing an article title for the untitled passage',async()=>{
  const p1=await load(1),p2=await load(2),p3=await load(3),p4=await load(4);
  assert.equal(p1.passages[1].title,'IS THERE ANYBODY OUT THERE?');
  assert.equal(p1.passages.filter(p=>p.subtitle).length,2);
  assert.equal(p2.passages[0].title,'Reading Passage 1');
  assert.match(p2.passages[0].titleReview.sourceNotes[0],/no article title/);
  assert.equal(p2.passages[2].title,'A neuroscientist reveals how to think differently');
  assert.equal(p3.passages[2].title,'Information theory – the big idea');
  assert.equal(p4.passages[2].title,'The Development of Museums');
  assert.match(p4.passages[2].groups[0].textReview.sourceNotes[0],/B–F/);
});

test('both two-word orders for C9 T1 Q28 score once and a duplicated term scores zero',async()=>{
  const paper=await load(1);
  for(const answer of ['breathing reproduction','reproduction breathing','breathing and reproduction','reproduction and breathing']){
    assert.equal(readingReport(paper,{q28:answer}).find(q=>q.number===28).correct,true);
  }
  assert.equal(readingReport(paper,{q28:'breathing breathing'}).find(q=>q.number===28).correct,false);
});
