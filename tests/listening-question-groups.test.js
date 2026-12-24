import test from 'node:test';
import assert from 'node:assert/strict';
import { usableQuestionGroups, questionGroupHeader } from '../frontend/lib/listening-question-groups.js';
import {readFileSync,existsSync} from 'node:fs';
import {assetURL} from '../frontend/lib/practice-model.js';
import {adaptImportedListening} from '../frontend/lib/imported-listening.js';

const group={presentation:'native',kind:'multiple',questionNumbers:[11,12],instructions:['Choose TWO letters, A–E.']};
const part={questions:[{number:11,numbers:[11,12],type:'multiple'}],questionGroups:[group]};

test('reviewed listening groups cannot split a multi-select, overlap or hide missing questions',()=>{
  assert.deepEqual(usableQuestionGroups(part),[group]);
  for(const patch of [{questionNumbers:[11]},{questionNumbers:[11,12,13]},{questionNumbers:[11,11]},
    {presentation:'image'},{instructions:[]},{kind:'map'},{kind:'matching'}]){
    assert.deepEqual(usableQuestionGroups({...part,questionGroups:[{...group,...patch}]}),[]);
  }
  assert.equal(usableQuestionGroups({...part,questionGroups:[group,group]}).length,1);
});

test('matching banks show complete labels once, while map headers preserve dimensions and instructions',()=>{
  const matching={...group,kind:'matching',title:'<Topic>',optionsTitle:'Plans',itemsTitle:'Facilities',
    options:[{value:'A',label:'Move & reopen'},{value:'B',label:'Longer hours'}]};
  const html=questionGroupHeader(matching);
  assert.ok(html.includes('Questions 11–12'));
  assert.ok(html.includes('&lt;Topic&gt;'));
  assert.ok(html.includes('Move &amp; reopen'));
  assert.equal((html.match(/Longer hours/g)||[]).length,1);
  const map={...group,kind:'map',asset:{asset:'map.png',width:900,height:600,alt:'Original map'}};
  const rendered=questionGroupHeader(map,asset=>'/assets/'+asset.asset);
  assert.ok(rendered.includes('src="/assets/map.png" width="900" height="600"'));
  assert.ok(rendered.includes('Choose TWO letters, A–E.'));
});

test('local reviewed question groups render with the production asset path validator',()=>{
  for(let t=1;t<=4;t++){
    const folder=`resources/cambridge/c11/test-${t}`;
    if(!existsSync(`${folder}/listening.json`))continue;
    const data=JSON.parse(readFileSync(`${folder}/listening.json`,'utf8'));
    const transcript=JSON.parse(readFileSync(`${folder}/audioscript.json`,'utf8'));
    for(const p of adaptImportedListening(data,transcript).parts){
      assert.equal(usableQuestionGroups(p).length,p.questionGroups.length);
      for(const g of usableQuestionGroups(p))assert.ok(questionGroupHeader(g,a=>assetURL(`/resources/cambridge/c11/test-${t}/`,a.asset)).length>0);
    }
  }
});

test('a choice group may carry a printed picture above its questions',()=>{
  const single={...group,kind:'single',asset:{asset:'chart.png',width:900,height:600,alt:'Outline map'}};
  assert.match(questionGroupHeader(single,a=>'/assets/'+a.asset),/src="\/assets\/chart\.png"[^>]*alt="Outline map"/);
  assert.ok(!questionGroupHeader(group).includes('<figure'));
});
