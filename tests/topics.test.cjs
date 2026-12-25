'use strict';
const test=require('node:test'), assert=require('node:assert/strict');
const {topics,once}=require('../skills/codex-progress-review/scripts/topics.cjs');
const at=Date.parse('2026-12-22T12:00:00+08:00');
const user=text=>({role:'user',text});
const threads=['self','a','b','other'].map(id=>({id,hostId:'local',kind:'codex',cwd:'mock/lab',title:id,updatedAt:at}));
const selection=['a','b'].map(title=>({title,project:'lab'}));
const input={selection,allowed:true};
function fixture(changes={}){
  const calls=[];
  const review=once({self:'self',run:'mock',now:()=>at+86400000,list:()=>({threads}),
    read:q=>{
      assert.equal(q.includeOutputs,false);assert.equal(q.itemLimit,100);
      calls.push(q.threadId);
      const thread=threads.find(t=>t.id===q.threadId);
      const text=thread.id==='a'?'每周需要合并工作表':'请安装这个 skill';
      const items=[{type:'userMessage',content:[{type:'text',text}]}];
      for(let i=0;i<72;i++)items.push({type:'agentMessage',content:'我需要清洗数据'});
      return {thread,turns:[{id:'turn',startedAt:at,completedAt:at,status:'completed',items}],page:{hasMore:false}};
    },...changes});
  return {calls,review};
}
test('only named records, full turns, no raw text, single use',async()=>{
  const {calls,review}=fixture();
  const out=await review(input);
  assert.deepEqual(calls,['a','b']);
  assert.deepEqual(out.signals.map(x=>x.codes),[['merge'],['install']]);
  assert.ok(!JSON.stringify(out).includes('工作表'));
  assert.equal((await review(input)).status,'spent');
});
test('no listing without permission, no reads on ambiguous or missing entries',async()=>{
  await assert.rejects(fixture().review({...input,allowed:false}));
  for(const rows of [threads.slice(0,2),[...threads,{...threads[1],id:'dup'}]]){
    const {calls,review}=fixture({list:()=>({threads:rows})});
    assert.equal((await review(input)).status,'ambiguous');assert.deepEqual(calls,[]);
  }
});
test('identity error discards the result',async()=>{
  const f=fixture({read:()=>({thread:threads[3]})});
  assert.deepEqual(await f.review(input),{status:'stopped'});
});
test('honors withdrawn needs, does not export arbitrary strings',()=>{
  assert.deepEqual(topics([user('我要合并 Excel。'),user('全部取消')]),[]);
  assert.deepEqual(topics([user('我需要清洗 Excel，内部别名 testExample。')]),['clean']);
  assert.deepEqual(topics([user('我需要管理 skills。')]),['manage']);
  assert.deepEqual(topics([{role:'assistant',text:'需要合并工作表'}]),[]);
});
