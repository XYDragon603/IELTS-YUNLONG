import test from 'node:test';
import assert from 'node:assert/strict';
import {listeningHistory,archiveListening,submitListening} from '../frontend/lib/listening-history.js';

function storage(initial={}){
 const values=new Map(Object.entries(initial));
 return {getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)};
}
const paper={book:18,test:1,skill:'listening',parts:[{questions:[{id:'q1',accepted:['original']}]}]};
const state={answers:{q1:'original'},flags:[],audio:{},part:1,submitted:false};

test('listening history preserves its question, layout and answer snapshot when the library changes',()=>{
 const store=storage(),current=structuredClone(paper),layouts=[{kind:'notes',lines:['{{1}}']}];
 const submitted=submitListening('run',state,current,layouts,{storage:store});
 current.parts[0].questions[0].accepted=['changed'];layouts[0].lines=['changed'];
 archiveListening('run',submitted,current,layouts,store);
 const entries=listeningHistory('run',store);
 assert.equal(entries.length,1);
 assert.deepEqual(entries[0].paper.parts[0].questions[0].accepted,['original']);
 assert.deepEqual(entries[0].layouts[0].lines,['{{1}}']);
 assert.equal(state.submitted,false);
});

test('corrupt listening history is not replaced during submission',()=>{
 const store=storage({'run-history':'broken','run':'original state'});
 assert.throws(()=>submitListening('run',state,paper,[],{storage:store}),/历史记录损坏/);
 assert.equal(store.getItem('run-history'),'broken');
 assert.equal(store.getItem('run'),'original state');
});

test('failed current-session save rolls back the archive and keeps the draft intact',()=>{
 const store=storage({'run-history':'[]','run':'original state'}),write=store.setItem;
 store.setItem=(key,value)=>{if(key==='run')throw Error('QuotaExceededError');write(key,value);};
 assert.throws(()=>submitListening('run',state,paper,[],{storage:store}),/Quota/);
 assert.equal(store.getItem('run-history'),'[]');assert.equal(store.getItem('run'),'original state');
 assert.equal(state.submitted,false);
});

test('non-archiving submission persists progress without creating a history record',()=>{
 const store=storage(),next=submitListening('mock',state,paper,[],{storage:store,archive:false});
 assert.ok(next.submitted);assert.equal(store.getItem('mock-history'),null);
 assert.deepEqual(JSON.parse(store.getItem('mock')).answers,state.answers);
});
