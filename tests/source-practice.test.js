import test from 'node:test';
import assert from 'node:assert/strict';
import { questionScore, answeredWeight } from '../frontend/lib/study-model.js';
import { readingReport } from '../frontend/lib/practice-model.js';
import { adaptImportedListening } from '../frontend/lib/imported-listening.js';
import {readFile} from 'node:fs/promises';

test('unordered written answers count concepts once and ignore empty slots',()=>{
 const q={type:'multiple-text',numbers:[8,9],maxChoices:2,accepted:['music','tapes','photos','photographs'],acceptedChoices:[['music','tapes'],['photos','photographs']]};
 assert.equal(questionScore(q,['photographs','music']),2);
 assert.equal(questionScore(q,['music','tapes']),1);
 assert.equal(questionScore(q,['music','']),1);
 assert.equal(answeredWeight(q,['','photos']),1);
});

test('source reading groups reject two aliases for the same answer',()=>{
 const spec={numbers:[34,35],choices:[['sensory leakage'],['fraud','outright fraud']]};
 const questions=[34,35].map(number=>({id:`q${number}`,number,answer:{accepted:['sensory leakage','fraud','outright fraud'],orderIndependentGroup:spec}}));
 const data={passages:[{groups:[{type:'source-paper',questions}]}]};
 assert.deepEqual(readingReport(data,{q34:'fraud',q35:'outright fraud'}).map(r=>r.correct),[true,false]);
 assert.deepEqual(readingReport(data,{q34:'fraud',q35:'sensory leakage'}).map(r=>r.correct),[true,true]);
});

test('the listening adapter preserves a pair of written answers as two scoring points',()=>{
 const questions=Array.from({length:40},(_,i)=>({id:`q${i+1}`,number:i+1,type:'text',accepted:['answer']}));
 for(const q of questions.slice(7,9))Object.assign(q,{type:'multiple-text',numbers:[8,9],maxChoices:2});
 const data={book:4,test:4,skill:'listening',parts:[{number:1,questions}]};
 const adapted=adaptImportedListening(data,{parts:[{segments:[]}]});
 assert.equal(adapted.parts[0].questions.length,39);
 assert.deepEqual(adapted.parts[0].questions.find(q=>q.number===8).numbers,[8,9]);
});

test('C11 optional currency and pm notation accept the actual gap text without accepting different values',async()=>{
 const load=async test=>JSON.parse(await readFile(new URL(`../resources/cambridge/c11/test-${test}/listening.json`,import.meta.url),'utf8'));
 const amount=(await load(1)).parts[0].questions.find(q=>q.number===2);
 for(const value of ['115','£115','one hundred and fifteen'])assert.equal(questionScore(amount,value),1);
 assert.equal(questionScore(amount,'116'),0);
 const time=(await load(2)).parts[0].questions.find(q=>q.number===9);
 for(const value of ['4.30','4:30','4.30 pm','4:30pm'])assert.equal(questionScore(time,value),1);
 assert.equal(questionScore(time,'5.30'),0);
 assert.equal(questionScore(time,''),0);
});
