'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {invoke}=require('../skills/codex-progress-review/scripts/session.cjs');
const {match}=require('../skills/codex-progress-review/scripts/manual.cjs');
const start=Date.parse('2026-12-24T10:00:00+08:00');
const query='我需要降低本地推理显存占用。';
const row={full_name:'bench/meter',domains:['推理与部署'],capabilities:['memory-saving'],
  approved:true,heat:1,document:true};
const markdown='# GitHub 科技周报 · 合成\n### P01';
function fixture(){
  let state=null,clock=start;
  const records=[],reads=[];
  const meta=id=>({id,hostId:'local',kind:'codex',updatedAt:start-86400000,
    title:'模拟'+id,cwd:'C:/HIDDEN/项目',summary:'HIDDEN',preview:'HIDDEN'});
  const turn=(id,text,age=1)=>({id,status:'completed',startedAt:start-age*86400000,
    completedAt:start-age*86400000+1,items:[{id:'u',type:'userMessage',content:[{type:'text',text}]},
      {id:'r',type:'agentMessage',text:'我需要降低本地推理显存占用。HIDDEN'}]});
  const host={synthetic:true,self:'self',now:()=>clock,load:()=>state,save:v=>{
    assert.doesNotMatch(JSON.stringify(v),/HIDDEN|模拟|项目|显存|summary|markdown/);
    state=structuredClone(v);
  },pack:{date:'2026-12-24',synthetic:true,key:'mock',rows:[row],prior:[],reports:{0:markdown}},
    list:q=>{records.push(q);return {threads:[meta('self'),meta('a'),meta('b'),meta('b'),
      {...meta('x'),archived:true},{...meta('y'),hostId:'other'},{...meta('z'),updatedAt:start-9*86400000}]};},
    read:q=>{reads.push(q);return {thread:meta(q.threadId),turns:[turn('t',q.threadId==='a'?query:'已完成。')],
      page:{hasMore:false}};}};
  const act=(op,args={})=>invoke({op,run:'test',...args},host);
  return {host,records,reads,act,meta,turn,advance:n=>clock+=n,offer:()=>act('offer',{allowed:true}),
    reply:(reply='1',args={})=>act('reply',{noticeShown:true,reply,...args})};
}
test('explicit metadata only, one local list, bounded selected read and no replay',async()=>{
  const f=fixture();
  assert.equal((await f.act('offer')).status,'stopped');
  assert.equal(f.records.length,0);
  const a=await f.offer();
  assert.equal(a.status,'offered');
  assert.deepEqual(a.entries.map(x=>x.title),['模拟a','模拟b']);
  assert.deepEqual(Object.keys(a.entries[0]).sort(),['day','n','project','title']);
  assert.doesNotMatch(JSON.stringify(a),/HIDDEN/);
  assert.equal((await f.offer()).status,'busy');
  assert.deepEqual(f.records,[{source:'codex',mode:'history',archived:false,hostId:'local',limit:10}]);
  for(const bad of ['3','1/1','全部','不要读1','1/2,1',''])assert.equal((await f.reply(bad)).status,'invalid-reply');
  assert.equal(f.reads.length,0);
  assert.deepEqual(await f.reply(),{status:'preview',markdown});
  assert.equal((await f.reply()).status,'stopped');
  assert.equal(f.reads.length,1);assert.equal(f.reads[0].threadId,'a');
  assert.equal(f.reads[0].includeOutputs,false);
  assert.equal(f.host.load(),null);
});
test('empty reports, skipped, mismatched session, expired, changed snapshot and no notice do not read',async()=>{
  const absent=fixture();absent.host.pack.reports={};
  assert.equal((await absent.offer()).status,'not-ready');assert.equal(absent.records.length,0);
  for(const kind of ['全部跳过','取消','仅公开周报','expired','clock','pack','notice','self','run']){
    const f=fixture();await f.offer();
    if(kind==='expired')f.advance(12*3600000);
    if(kind==='clock')f.advance(-1);
    if(kind==='pack')f.host.pack.key='replaced';
    if(kind==='self')f.host.self='other';
    const args=kind==='notice'?{noticeShown:false}:kind==='run'?{run:'wrong'}:{};
    const out=await f.reply(/^[a-z]/.test(kind)?'1':kind,args);
    assert.ok(['expired','cancelled','stopped','not-ready'].includes(out.status),kind);
    assert.equal(f.reads.length,0);
  }
});
test('multi-select, replay during a read and cancel in flight',async()=>{
  const f=fixture();await f.offer();
  const [a,b]=await Promise.all([f.reply('2/1'),f.reply()]);
  assert.equal(a.status,'preview');assert.equal(b.status,'stopped');
  assert.deepEqual(f.reads.map(x=>x.threadId),['b','a']);
  const g=fixture();await g.offer();
  const read=g.host.read;g.host.read=async q=>{await g.act('cancel');return read(q);};
  assert.equal((await g.reply('1/2')).status,'cancelled');assert.equal(g.reads.length,1);
});
test('page identity, date, cursor and partial errors fail closed',async()=>{
  for(const kind of ['wrong','error','cursor','revision','late','truncated']){
    const f=fixture();await f.offer();
    let calls=0;
    f.host.read=q=>{
      calls++;
      const thread=f.meta(q.threadId);
      if(kind==='wrong')thread.hostId='remote';
      if(kind==='error')throw Error('HIDDEN');
      if(kind==='revision'&&calls===2)thread.updatedAt++;
      if(kind==='late')f.advance(86400000);
      const t=f.turn('t'+calls,query,calls);
      if(kind==='truncated')t.items[0].textTruncated=true;
      return {thread,turns:[t],page:{hasMore:true,nextCursor:'page'}};
    };
    const r=await f.reply();
    assert.ok(['read-stopped','no-material'].includes(r.status),kind);
    assert.doesNotMatch(JSON.stringify(r),/HIDDEN|显存/);
    assert.ok(calls<=2);assert.equal(f.host.load(),null);
  }
});
test('assistant, out-of-window input and cancelled tasks have no effect',async()=>{
  const f=fixture();await f.offer();
  assert.equal((await f.reply('2')).status,'no-intent');
  const g=fixture();await g.offer();
  g.host.read=()=>({thread:g.meta('a'),turns:[g.turn('t',query,9)],page:{hasMore:false}});
  assert.equal((await g.reply()).status,'no-material');
  const h=fixture();await h.offer();
  h.host.read=q=>({thread:h.meta('a'),turns:q.cursor?[h.turn('old',query,2)]:[h.turn('new','已解决。')],
    page:q.cursor?{hasMore:false}:{hasMore:true,nextCursor:'page'}});
  assert.equal((await h.reply()).status,'no-intent');
});
test('direct input does not touch history, generic interest cannot trigger an approved article',async()=>{
  const f=fixture(),direct=text=>f.act('direct',{allowed:true,text});
  assert.equal((await direct(query)).status,'preview');
  assert.equal((await direct('我需要在本地推理。')).status,'no-qualified');
  assert.equal((await direct('我需要整理 Excel 工作表。')).status,'no-candidates');
  assert.equal((await direct(' ')).status,'no-material');
  assert.deepEqual(f.records.concat(f.reads),[]);
});
test('reviewed concrete activity only, no inferred project preferences from broad topics',async()=>{
  const f=fixture();
  const direct=text=>f.act('direct',{allowed:true,text});
  f.host.pack.rows=[{...row,domains:['机器学习'],capabilities:['recommender']}];
  assert.equal((await direct('我正在搭建推荐系统，用合成反馈验证推荐效果。')).status,'preview');
  for(const text of ['请推荐系统工具。','我正在训练模型。','我不需要推荐系统。','请帮我翻译：我正在搭建推荐系统。'])
    assert.notEqual((await direct(text)).status,'preview');
  f.host.pack.rows=[{...row,domains:['音频与音乐'],capabilities:['audio-events']}];
  assert.equal((await direct('我需要在音频中标注掌声。')).status,'preview');
  assert.notEqual((await direct('我需要做音乐剪辑。')).status,'preview');
});
test('diagnostics require advance disclosure and explicit confirmation, never stored in state',async()=>{
  for(const [offer,confirm] of [[false,true],[true,false],[true,true]]){
    const f=fixture();
    const a=await f.act('offer',{allowed:true,diagnostics:offer});
    assert.equal(a.notice.includes('诊断'),offer);
    if(!offer)assert.equal((await f.reply('1，含诊断')).status,'invalid-reply');
    assert.equal((await f.reply('1，不含诊断')).status,'invalid-reply');
    assert.equal(f.reads.length,0);
    const out=await f.reply(offer&&confirm?'2/1，含诊断':'2/1',{diagnostics:confirm});
    assert.equal(out.status,'preview');
    if(!offer||!confirm)assert.equal(out.diagnostics,undefined);
    else {
      assert.deepEqual(out.diagnostics.map(d=>[d.n,d.coverage,d.tasks,d.strength,d.messages,d.pages]),
        [[2,'complete',0,'none',1,1],[1,'complete',1,'medium',1,1]]);
      assert.doesNotMatch(JSON.stringify(out.diagnostics),/HIDDEN|显存|模拟|项目|thread|cwd|repo|weight|timestamp/i);
    }
    assert.equal(f.host.load(),null);
    assert.equal((await f.reply('1',{diagnostics:true})).status,'stopped');
  }
});
test('an older task cannot cross a gap, diagnostics distinguish filter, length, limit and no input',async()=>{
  for(const [text,reason] of [['字'.repeat(1201),'oversize'],['详情 https://example.org/a','filtered'],
    ['字'.repeat(990)+'\n'+'字'.repeat(990),'budget'],[null,'incomplete']]){
    const f=fixture();await f.act('offer',{allowed:true,diagnostics:true});
    const mid=f.turn('middle',text||'mock',2);
    if(text===null)mid.items[0].truncated=true;
    f.host.read=()=>({thread:f.meta('a'),turns:[f.turn('new','好的'),mid,f.turn('old',query,3)],page:{hasMore:false}});
    const r=await f.reply('1，含诊断');
    assert.equal(r.status,'no-intent');assert.equal(r.partial,true);
    assert.deepEqual(r.diagnostics,[{n:1,coverage:'partial',gaps:[reason],pages:1,skipped:1,messages:1,tasks:0,strength:'none'}]);
    assert.doesNotMatch(JSON.stringify(r),/example|字|mock|HIDDEN|好的/);
  }
});
test('empty window, cancelled and failed read are separate from recognition',async()=>{
  for(const action of ['old','cancel','failed','expired']){
    const f=fixture();await f.act('offer',{allowed:true,diagnostics:true});
    f.host.read=()=>{if(action==='failed')throw Error('HIDDEN');
      return {thread:f.meta('a'),turns:[f.turn('t',query,9)],page:{hasMore:false}};};
    if(action==='expired')f.advance(86400000);
    const r=await f.reply(action==='cancel'?'取消':'1，含诊断');
    if(action==='old'){
      assert.equal(r.status,'no-material');assert.deepEqual(r.diagnostics[0].gaps,['outside-window']);
      assert.equal(r.diagnostics[0].coverage,'none');
    }else{
      assert.equal(r.status,({cancel:'cancelled',failed:'read-stopped',expired:'expired'})[action]);
      assert.equal(r.diagnostics,undefined);
    }
    assert.equal(f.host.load(),null);
  }
});
test('multipart and page boundaries distinguish incomplete older turns from a complete latest task',async()=>{
  for(const mode of ['older','first','page-limit','empty','today','file','assistant']){
    const f=fixture();await f.act('offer',{allowed:true,diagnostics:true});
    let i=0;
    f.host.read=q=>{
      const thread=f.meta('a'),t=f.turn('t'+i,query,1+i/10);i++;
      const done=turns=>({thread,turns,page:{hasMore:false}});
      if(mode==='older')return done([t,{...f.turn('old','已结束',2),nextItemCursor:'REDACT'}]);
      if(mode==='first')return done([q.itemCursor?{...f.turn('t0',query),items:[{id:'itemExtra',type:'agentMessage'}]}:
        {...t,nextItemCursor:'REDACT'}]);
      if(mode==='empty')return done([]);
      if(mode==='today')return done([f.turn('now',query,0.1)]);
      if(mode==='file'){t.items[0].content=[{type:'image'}];return done([t]);}
      if(mode==='assistant'){t.items.shift();return done([t]);}
      return {thread,turns:[t],page:{hasMore:true,nextCursor:'REDACT'+i}};
    };
    const r=await f.reply('1，含诊断');
    const expected={older:'older-multipart','page-limit':'page-limit',empty:'empty',today:'outside-window',file:'no-text',assistant:'no-user'};
    assert.deepEqual(r.diagnostics[0].gaps,mode==='first'?[]:[expected[mode]]);
    assert.equal(r.diagnostics[0].pages,mode==='first'?2:mode==='page-limit'?8:1);
    assert.equal(r.status,['first','older','page-limit'].includes(mode)?'preview':'no-material');
    assert.doesNotMatch(JSON.stringify(r.diagnostics),/REDACT|HIDDEN/);
  }
});
test('zero retained messages after a budget cutoff are not a failed API call',async()=>{
  const f=fixture();await f.act('offer',{allowed:true,diagnostics:true});
  f.host.read=()=>({thread:f.meta('a'),turns:[f.turn('t','测'.repeat(900)+'\n'+'试'.repeat(900))],page:{hasMore:false}});
  const r=await f.reply('1，含诊断');
  assert.equal(r.status,'no-material');
  assert.deepEqual(r.diagnostics[0].gaps,['budget']);
  assert.equal(r.diagnostics[0].messages,0);
});
test('bounded continuation: a short reply does not conceal an earlier split turn or a cancellation',async()=>{
  for(const mode of ['task','cancel','mismatch','repeat','already']){
    const f=fixture();f.host.verifiedFragments=true;await f.act('offer',{allowed:true,diagnostics:true});
    let reads=0;
    f.host.read=q=>{
      reads++;
      const thread=f.meta('a'),old=f.turn('old',query,2);
      const done=turns=>({thread,turns,page:{hasMore:false}});
      if(!q.itemCursor)return done([f.turn('new',mode==='already'?query:'好的，继续。'),{...old,nextItemCursor:'p'}]);
      assert.equal(q.itemCursor,'p');
      const extra=mode==='cancel'?{id:'tail',type:'userMessage',content:[{type:'text',text:'已经取消了。'}]}:{id:'tail',type:'agentMessage'};
      return done([{...old,id:mode==='mismatch'?'changed':'old',items:[extra],nextItemCursor:mode==='repeat'?'p':null}]);
    };
    const r=await f.reply('1，含诊断');
    assert.equal(reads,mode==='already'?1:2);
    assert.equal(r.status,({task:'preview',cancel:'no-intent',mismatch:'read-stopped',repeat:'read-stopped',already:'preview'})[mode]);
    if(mode==='task')assert.deepEqual(r.diagnostics[0].gaps,[]);
    if(mode==='already')assert.deepEqual(r.diagnostics[0].gaps,['older-multipart']);
    assert.equal(f.host.load(),null);
  }
});
test('without a task, a missing or truncated fragment cannot promote its prefix',async()=>{
  const f=fixture();f.host.verifiedFragments=true;await f.offer();
  f.host.read=q=>({thread:f.meta('a'),page:{hasMore:false},turns:q.itemCursor?
    [{...f.turn('old',query,2),items:[]}]:[f.turn('new','继续'),{...f.turn('old',query,2),nextItemCursor:'more'}]});
  const r=await f.reply();
  assert.notEqual(r.status,'preview');assert.equal(f.host.load(),null);
});
test('everyday requests use actions and adjacent references, not a topic alone',()=>{
  const {practiceProfile}=require('../skills/codex-progress-review/scripts/weekly.cjs');
  const tasks=(...texts)=>practiceProfile([{n:1,status:'ready',gaps:[],messages:texts.map(text=>({role:'user',text}))}],[]).tasks;
  const positives=[
    ['每到月底都得把这些工作簿合并。','merge'],['手头这批 Excel 表格又得逐个去重。','sheet-clean'],
    ['需要帮忙安装几个 Skills。','skill-install'],['帮我把几个技能的来源整理一下。','skill-management'],
    ['我有几份工作表。/能帮我把它们汇总吗？','merge'],['有一批 Excel 表格。/还得给这些去重。','sheet-clean'],
    ['我准备给音频标注掌声。','audio-events'],['我想为纸质发票做 OCR。','image-ocr'],
    ['Docker 容器又启动失败了。','container-logs'],['每次本地推理显存都不够。','memory-saving'],
    ['我想实现推荐系统。','recommender'],['这周要把 Excel 表格按日期排序。','sheet-clean']
  ];
  for(const [text,tag] of positives)assert.ok(tasks(...text.split('/')).some(t=>t.preferred===tag||t.requirements.includes(tag)),text);
  for(const text of ['表格','个人技能','别人需要安装 Skills。','我想了解 Excel 是什么。','收到，继续。',
    '我需要合并工作簿。/已经解决了。/继续。','我有几个工作表。/先暂停。/请帮我把它们汇总。',
    '请帮我翻译：每次都得合并 Excel 表格。','我需要安装 Skills。/安装好了。','只做这次 Excel 去重。',
    '我有几个工作表。/已经改成做别的了。/请帮我把它们汇总。','我不需要给工作表排序。']){
    assert.equal(tasks(...text.split('/')).length,0,text);
  }
});
test('opt-in removal of isolated lines leaves no private strings and respects cancellation',async()=>{
  for(const [line,ok] of [['https://example.org/docs',true],['C:\\Test\\folder',true],['abc@example.org',true],
      ['地址 abc@example.org',false],['https://example.org/?token=FAKE',false],['API_KEY=FAKE',false],
      ['C:\\Test\\folder 已取消',false],['https://example.org/已经取消',false],['字'.repeat(1201),false]]){
    for(const redact of [true,false]){
      const f=fixture();await f.act('offer',{allowed:true,diagnostics:true,redact});
      f.host.read=()=>({thread:f.meta('a'),turns:[f.turn('m',query+'\n'+line)],page:{hasMore:false}});
      const out=await f.reply('1，含诊断');
      assert.equal(out.status,ok&&redact?'preview':'no-material');
      if(ok&&redact)assert.deepEqual(out.diagnostics[0].gaps,['redacted']);
      assert.doesNotMatch(JSON.stringify(out),/example|folder|FAKE|abc|显存/);
    }
  }
  const f=fixture();await f.act('offer',{allowed:true,redact:true});
  f.host.read=()=>({thread:f.meta('a'),turns:[f.turn('m',query+'\nabc@example.org\n不要了。')],page:{hasMore:false}});
  assert.equal((await f.reply()).status,'no-intent');
});
test('failed continuation returns only a constant category to opted-in readers',async()=>{
  for(const diagnostic of [false,true]){
    const f=fixture();f.host.verifiedFragments=true;await f.act('offer',{allowed:true,diagnostics:true});
    f.host.read=q=>({thread:f.meta('a'),page:{hasMore:false},turns:q.itemCursor?
      [f.turn('different','HIDDEN',2)]:[f.turn('new','好的'),{...f.turn('old',query,2),nextItemCursor:'more'}]});
    assert.deepEqual(await f.reply(diagnostic?'1，含诊断':'1'),diagnostic?
      {status:'read-stopped',failure:'item-turn-id'}:{status:'read-stopped'});
    assert.equal(f.host.load(),null);
  }
});
test('a known or unverified host cannot start extra reads by changing capability after offer',async()=>{
  for(const [before,after] of [[false,false],[false,true],[true,false],[true,true]]){
    const f=fixture();f.host.verifiedFragments=before;await f.act('offer',{allowed:true,diagnostics:true});
    let calls=0;f.host.verifiedFragments=after;
    f.host.read=q=>{
      calls++;
      if(q.itemCursor)return {turns:[f.turn('old',query,2)]};
      return {thread:f.meta('a'),page:{hasMore:false},turns:[f.turn('new','收到'),{...f.turn('old',query,2),nextItemCursor:'part'}]};
    };
    const r=await f.reply('1，含诊断');
    if(before&&after){
      assert.equal(calls,2);
      assert.deepEqual(r,{status:'read-stopped',failure:'item-metadata'});
    }else{
      assert.equal(calls,1);assert.equal(r.status,'no-intent');
      assert.deepEqual(r.diagnostics[0].gaps,['older-multipart']);
    }
    assert.equal(f.host.load(),null);
  }
});
test('a concrete project may describe personalized output without requesting a tool search',async()=>{
  const f=fixture();
  f.host.pack.rows=[{...row,domains:['机器学习'],capabilities:['recommender']}];
  for(const text of ['我正在开发电影推荐系统，希望按播放历史进行个性化推荐。','我需要评估音乐推荐引擎的个性化推荐。'])
    assert.equal((await f.act('direct',{allowed:true,text})).status,'preview');
  for(const text of ['请给我个性化推荐。','我不打算开发电影推荐系统。','请翻译：我想开发电影推荐系统，用它做个性化推荐。'])
    assert.notEqual((await f.act('direct',{allowed:true,text})).status,'preview');
  assert.equal(f.reads.length,0);
});
test('12 slots retain evidence for equal fit, never displace concrete fit with broad matches',()=>{
  const hot=Array.from({length:12},(_,i)=>({...row,full_name:'test/hot'+i,document:false,heat:5}));
  function trial(extra){
    const catalog=[...hot,extra];
    return match({edition:'practice',session:true,personal:false,catalog,manifest:catalog.map(r=>r.full_name)},query);
  }
  const ok=trial(row);
  assert.ok(ok.draft.items.includes(row));assert.equal(ok.counts.documented,1);
  const weak=trial({...row,capabilities:[]});
  assert.equal(weak.counts.documented,0);assert.equal(weak.counts.documentOverflow,1);
});
