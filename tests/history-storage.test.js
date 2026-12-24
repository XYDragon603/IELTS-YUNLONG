import test from 'node:test';
import assert from 'node:assert/strict';
import {pack,unpack,encodeHistory,decodeHistory,historySummary,compactHistories} from '../frontend/lib/history-storage.js';
import {listeningHistory,archiveListening} from '../frontend/lib/listening-history.js';

function storage(initial={}){
  const values=new Map(Object.entries(initial));
  return {get length(){return values.size;},key:i=>[...values.keys()][i],getItem:k=>values.get(k)??null,setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)};
}
const entry=(id,answer)=>({id,submitted:'2026-12-24T01:02:03.000Z',session:{answers:{q1:answer}},
  paper:{book:9,title:'剑桥 “café” £ 😀',parts:Array.from({length:40},(_,i)=>({number:i+1,evidence:[{text:'the same transcript segment '.repeat(20)}]}))}});

test('packing restores any text, including runs, long input and non-Latin characters',()=>{
  let seed=7;const random=()=>(seed=seed*1103515245+12345&0x7fffffff)/0x7fffffff;
  const noise=Array.from({length:400000},()=>String.fromCharCode(32+Math.floor(random()*90))).join('');
  for(const text of ['','a','aaaaaaa','abababababab','听力 “quoted” £ 😀 é',noise])assert.equal(unpack(pack(text)),text);
  assert.doesNotMatch(pack(noise),/[\ud800-\udfff]/);
});
test('histories are restored exactly and another attempt at the same paper costs little',()=>{
  const one=[entry('a','x')],five=['a','b','c','d','e'].map(id=>entry(id,`answer ${id}`));
  assert.deepEqual(decodeHistory(encodeHistory(five)),five);
  assert.ok(encodeHistory(one).length<JSON.stringify(one).length/10);
  assert.ok(encodeHistory(five).length<encodeHistory(one).length+800);
  assert.deepEqual(historySummary(encodeHistory(five)).map(e=>e.id),['a','b','c','d','e']);
  assert.equal(historySummary(encodeHistory(one))[0].submitted,one[0].submitted);
  const restored=decodeHistory(encodeHistory(five));
  restored[0].paper.parts[0].evidence[0].text='edited';
  assert.notEqual(restored[1].paper.parts[0].evidence[0].text,'edited');
});
test('old plain histories stay readable, are compressed once, and damaged or unrelated data is untouched',()=>{
  const old=JSON.stringify([entry('a','x')]),listen='ielts-c9-t1-import-preview-v1',damaged='[{broken';
  const store=storage({[listen+'-history']:old,'ielts-practice-v1-c9-t1-reading-history':old,'ielts-practice-v1-c9-t2-reading-history':damaged,'ielts-history':old,[listen]:old});
  assert.equal(historySummary(old)[0].id,'a');
  compactHistories(store);
  for(const key of [listen+'-history','ielts-practice-v1-c9-t1-reading-history']){assert.ok(store.getItem(key).startsWith('h1:'));assert.deepEqual(decodeHistory(store.getItem(key)),JSON.parse(old));}
  assert.equal(store.getItem('ielts-practice-v1-c9-t2-reading-history'),damaged);
  assert.equal(store.getItem('ielts-history'),old);assert.equal(store.getItem(listen),old);
  archiveListening(listen,{attemptId:'b',submitted:'later'},entry('b','y').paper,[],store);
  assert.deepEqual(listeningHistory(listen,store).map(e=>e.id),['b','a']);
});
test('truncated packed histories are reported instead of being read as empty',()=>{
  const raw=encodeHistory([entry('a','x')]);
  assert.throws(()=>decodeHistory(raw.slice(0,-20)));
  assert.throws(()=>listeningHistory('run',storage({'run-history':raw.slice(0,-20)})),/历史记录损坏/);
});
