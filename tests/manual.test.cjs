'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {match}=require('../skills/codex-progress-review/scripts/manual.cjs');
const {preview}=require('../skills/personal-tech-weekly/scripts/private-preview.cjs');
const row={domains:['图表与可视化'],full_name:'example/plot',capabilities:[],heat:3};
const pool={edition:'practice',session:true,personal:false,catalog:[row],manifest:['test']};
const text='我需要给论文绘制图表，请推荐工具。';
test('no material and no intent are distinct',()=>{
  assert.equal(match(pool,' ').status,'no-material');
  assert.equal(match(pool,'已解决，不再需要。').status,'no-intent');
});
test('public subset only, no text or evidence of private tasks in draft',()=>{
  const before=JSON.stringify(pool);
  const result=match(pool,text+' PRIVATE_TEST');
  assert.equal(result.status,'review-pending');
  assert.deepEqual(result.draft.items,[row]);
  assert.equal('catalog' in result.draft,false);
  assert.doesNotMatch(JSON.stringify(result),/PRIVATE_TEST|需要给|weights/);
  assert.equal(JSON.stringify(pool),before);
});
test('same-week exclusion differs from missing supply',()=>{
  const empty={...pool,catalog:[],manifest:[]};
  assert.equal(match(empty,text).counts.unmatched,1);
  const result=match({...empty,prior:[row]},text);
  assert.equal(result.counts.excluded,1);
  assert.equal(result.candidates,0);
  assert.equal('prior' in result.draft,false);
});
test('queue cap and bad envelopes',()=>{
  const catalog=Array.from({length:16},(_,i)=>({...row, full_name:'example/r'+i}));
  assert.equal(match({...pool,catalog,manifest:catalog.map(r=>r.full_name)},text).candidates,12);
  for(const changed of [{personal:true},{session:false},{edition:'base'},{items:[]},{manifest:[]}])
    assert.throws(()=>match({...pool,...changed},text));
  assert.throws(()=>match(pool,'图'.repeat(1366)));
});
test('no evidence means no private preview',async()=>{
  assert.equal((await preview(match(pool,text).draft,{python:process.execPath})).status,'invalid');
});
