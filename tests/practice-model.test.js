import test from 'node:test';
import assert from 'node:assert/strict';
import { readingReport, practiceRemaining, pausePractice, loadPractice, assetURL, compoundAnswerValues, joinCompoundAnswer } from '../frontend/lib/practice-model.js';

test('compound blanks restore partial and legacy drafts without losing a scoring point',()=>{
 const spec={count:2,joiner:' and '};
 for(const [saved,expected] of [['',['','']],['alpha and ',['alpha','']],[' and beta',['','beta']],['alpha AND beta',['alpha','beta']],['alpha beta',['alpha','beta']],['alpha beta and gamma',['alpha beta','gamma']],['alpha and beta and gamma',['alpha','beta and gamma']]]){
  assert.deepEqual(compoundAnswerValues(saved,spec),expected);
 }
 assert.equal(joinCompoundAnswer(['',''],' and '),'');
 assert.equal(joinCompoundAnswer(['alpha',''],' and '),'alpha and ');
 assert.equal(joinCompoundAnswer(['','beta'],' and '),' and beta');
 const data={passages:[{groups:[{questions:[{id:'q23',number:23,answer:{accepted:['alpha and beta','alpha beta']}}]}]}]};
 assert.deepEqual(readingReport(data,{q23:joinCompoundAnswer(['alpha','beta'],' and ')}).map(q=>q.correct),[true]);
 assert.deepEqual(readingReport(data,{q23:joinCompoundAnswer(['alpha',''],' and ')}).map(q=>q.correct),[false]);
});
test('unknown reading answers are not marked incorrect and duplicates do not add points',()=>{
 const data={passages:[{groups:[{questions:[{id:'q1',number:1,answer:{accepted:['TRUE']}},{id:'q2',number:2,answer:{accepted:null}},{id:'q1',number:1,answer:{accepted:['TRUE']}}]}]}]};
 const results=readingReport(data,{q1:' true '});assert.equal(results.length,2);assert.equal(results[0].correct,true);assert.equal(results[1].correct,null);
});
test('two-letter reading choices require two distinct correct letters',()=>{
 const questions=[22,23].map(n=>({id:`q${n}`,number:n,answer:{accepted:['B','D']}}));
 const data={passages:[{groups:[{type:'multiple-choice',questions}]}]};
 assert.deepEqual(readingReport(data,{q22:'B',q23:'D'}).map(r=>r.correct),[true,true]);
 assert.deepEqual(readingReport(data,{q22:'D',q23:'B'}).map(r=>r.correct),[true,true]);
 assert.deepEqual(readingReport(data,{q22:'B',q23:'B'}).map(r=>r.correct),[true,false]);
 assert.deepEqual(readingReport(data,{q22:'A',q23:'B'}).map(r=>r.correct),[false,true]);
});
test('five-letter reading groups accept any order and count each choice only once',()=>{
 const questions=[18,19,20,21,22].map(n=>({id:`q${n}`,number:n,answer:{accepted:['A','D','E','F','J']}}));
 const data={passages:[{groups:[{type:'multiple-choice',questions}]}]};
 assert.deepEqual(readingReport(data,{q18:'J',q19:'E',q20:'A',q21:'D',q22:'F'}).map(r=>r.correct),[true,true,true,true,true]);
 assert.deepEqual(readingReport(data,{q18:'A',q19:'A',q20:'D',q21:'F',q22:'X'}).map(r=>r.correct),[true,false,true,true,false]);
});
test('timer pause retains exact remaining time and expires at zero',()=>{
 const s={remaining:3600,deadline:11000};assert.equal(practiceRemaining(s,2000),9);pausePractice(s,2000);assert.equal(s.deadline,null);assert.equal(practiceRemaining(s,90000),9);assert.equal(practiceRemaining({deadline:1000},2000),0);
});
test('corrupt or mismatched saved state falls back without erasing other keys',()=>{
 assert.equal(loadPractice('x','writing',{getItem:()=>'{broken'}).remaining,3600);
 assert.equal(loadPractice('x','reading',{getItem:()=>JSON.stringify({version:1,skill:'writing'})}).skill,'reading');
 assert.throws(()=>assetURL('/resources/','../../secret'));assert.throws(()=>assetURL('/resources/','https://example.com/a.png'));
 assert.equal(assetURL('/resources/','./assets/chart.png'),'/resources/assets/chart.png');
});
