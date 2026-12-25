'use strict';
// Only inject trusted, session-local state and the one capability needed for this step.
// No filesystem, process, network, logging or archive bindings.
const {check,DAY,id,stamp}=require('./contracts.cjs');
const {discover,selectReferences,createReview,parse}=require('./scan.cjs');
const {practiceProfile,shortlist,coverage,supports}=require('./weekly.cjs');
const date=t=>new Date(t+8*3600000).toISOString().slice(0,10);
const notice='默认不选。回复编号即授权临时分析所选会话在本期前七个完整自然日的用户发言，仅用于本次推荐。接口可能整页返回，工具过滤期外内容、摘要和工具输出。不入档，不按需求联网。可用 1/3、全部跳过或取消。';

const diagnosticNotice='本次可选诊断只按编号显示覆盖程度、缺口类型、页数、跳过数、有效消息数、任务数和识别强度。回复编号并加“，含诊断”才显示，单独回复编号不显示诊断。';
// Only scanner-owned reason codes, ordinal numbers and counters leave this boundary.
function summary(r) {
  return {n:r.n,coverage:r.status!=='ready'?'none':r.gaps.length?'partial':'complete',
    gaps:[...r.gaps],pages:r.pages,skipped:r.skipped,messages:r.messages?.length||0,
    tasks:r.taskCount||0,strength:r.taskCount?r.strength:'none'};
}

function ready(pack,day) {
  return pack?.date===day && id(pack.key) && typeof pack.synthetic==='boolean' &&
    Array.isArray(pack.rows) && Array.isArray(pack.prior) &&
    pack.rows.some((r,i)=>r.approved && typeof pack.reports?.[String(i)]==='string');
}

function pick(pack,results,focus,direct=false) {
  const {tasks}=practiceProfile(results,focus,direct);
  if(!tasks.length)return {status:results.some(x=>x.status==='ready')?'no-intent':'no-material'};
  const items=shortlist(pack.rows,tasks);
  const c=coverage(pack.rows,pack.prior,items,tasks);
  if(!items.length)return {status:c.excluded?'same-week':'no-candidates'};
  const chosen=[];
  for(const row of items){
    if(!row.approved)continue;
    // Topic alone is insufficient for delivery. Require a reviewed concrete operation
    // or a specific, independently satisfied capability constraint.
    const concrete=tasks.some(task=>supports(row,task) &&
      (task.preferred ? (row.reviewed||row.capabilities).includes(task.preferred) :
        task.requirements.some(k=>k!=='learn'&&(!row.reviewed||row.reviewed.includes(k)))));
    if(concrete){
      const subset=[...chosen,pack.rows.indexOf(row)].sort((a,b)=>a-b);
      if(pack.reports[subset.join(',')])chosen.push(pack.rows.indexOf(row));
    }
  }
  if(!chosen.length)return {status:items.some(x=>x.document)?'no-qualified':'missing-evidence'};
  const markdown=pack.reports[chosen.sort((a,b)=>a-b).join(',')];
  check(typeof markdown==='string'&&markdown.startsWith('# GitHub 科技周报'),'preview');
  return {status:'preview',markdown};
}

async function run(a,h) {
  const now=h.now||Date.now, t=now(),day=date(t);
  check(stamp(t)&&id(a.run)&&id(h.self),'scope');
  const old=h.load();
  const mine=old && old.run===a.run && old.self===h.self;
  if(a.op==='cancel'){
    if(mine)h.save(null);
    return {status:'cancelled'};
  }
  if(h.pack && h.pack.synthetic!==h.synthetic)return {status:'not-ready'};
  if(a.op==='offer'){
    check(a.allowed===true && typeof h.list==='function','consent');
    if(old && old.until>t)return {status:'busy'};
    if(!ready(h.pack,day))return {status:'not-ready'};
    const end=Date.parse(day+'T00:00:00+08:00');
    const window={issue:day,run:a.run,start:end-7*DAY,end};
    const slot={run:a.run,self:h.self,issued:t,until:Math.min(t+DAY/2,end+DAY),
      key:h.pack.key,synthetic:h.pack.synthetic,phase:'listing',diagnostics:a.diagnostics===true,
      redact:a.redact===true,olderFragments:h.verifiedFragments===true};
    h.save(slot);
    const owns=()=>{const x=h.load();return x?.phase==='listing'&&x.run===a.run&&x.self===h.self&&x.issued===t;};
    try{
      const result=await discover(h.list,{allowed:true,window,now:t,limit:10,exclude:[h.self]});
      if(!owns())return {status:'cancelled'};
      const after=now();
      if(!stamp(after)||after<t||after>=slot.until||result.future)return {status:'expired'};
      if(!result.candidates.length)return {status:'empty'};
      const entries=result.candidates.map(({title,project,at},i)=>({n:i+1,title,project,day:date(at)}));
      h.save({...slot,phase:'offered',ids:result.candidates.map(x=>x.thread)});
      return {status:'offered',entries,from:date(window.start),untilExclusive:day,
        notice:notice+(slot.diagnostics?diagnosticNotice:'')+(slot.redact?'已获准移除独立路径、网址和邮箱行，保留同条消息的安全文本。':''),deadline:slot.until};
    }finally{if(owns())h.save(null);}
  }
  if(a.op==='direct'){
    check(a.allowed===true&&typeof a.text==='string'&&a.text.length<=1200,'direct');
    if(!ready(h.pack,day))return {status:'not-ready'};
    if(!a.text.trim())return {status:'no-material'};
    return pick(h.pack,[{status:'ready',n:1,gaps:[],messages:[{role:'user',text:a.text}]}],[],true);
  }
  check(a.op==='reply'&&mine&&old.phase==='offered','offer');
  if(t<old.issued||t>=old.until){h.save(null);return {status:'expired'};}
  if(a.noticeShown!==true){h.save(null);return {status:'stopped'};}
  let choice;
  const diagnostic=old.diagnostics===true&&typeof a.reply==='string'&&a.reply.length<=120&&
    /[,，]\s*含诊断\s*$/.test(a.reply);
  const reply=diagnostic?a.reply.replace(/[,，]\s*含诊断\s*$/,''):a.reply;
  try{choice=parse(reply,old.ids.length);}catch{return {status:'invalid-reply'};}
  // Consume the one-shot selection before the first await.
  h.save(null);
  if(choice.mode!=='review')return {status:'cancelled'};
  const pack=h.pack;
  if(!ready(pack,day)||old.key!==pack.key||old.synthetic!==pack.synthetic)return {status:'not-ready'};
  check(typeof h.read==='function'&&!old.ids.includes(h.self),'host');
  const end=Date.parse(day+'T00:00:00+08:00');
  const window={issue:day,run:a.run,start:end-7*DAY,end};
  const selection=selectReferences(window,old.ids.map(thread=>({thread})),choice.numbers);
  const grants=selection.threads.map(thread=>({thread,source:'local-codex',scope:'progress-only',
    issue:day,run:a.run,approvedAt:t,expiresAt:old.until}));
  const active={phase:'reading',run:a.run,self:h.self,issued:t,until:old.until};
  h.save(active);
  const owns=()=>{const x=h.load();return x?.phase==='reading'&&x.run===a.run&&x.self===h.self&&x.issued===t;};
  const results=[];
  try{
    const scanner=createReview({window,selection,grants,now,elapsed:h.elapsed||now,redact:old.redact===true,
      olderFragments:old.olderFragments===true&&h.verifiedFragments===true,
      read:async q=>{
        check(owns()&&q.hostId==='local'&&selection.threads.includes(q.threadId),'scope');
        const result=await h.read(q);
        check(owns(),'cancelled');
        return result;
      }});
    for(const thread of selection.threads){
      const r=await scanner.scan(thread);
      if(!owns())return {status:'cancelled'};
      // Only a bounded local scan is a material gap. Global exhaustion still stops the run.
      const bounded=['budget','page-limit'].includes(r.status)&&r.gaps?.includes(r.status);
      if(!bounded&&!['ready','unchanged','filtered','oversize','no-user','no-text','incomplete','cross-boundary'].includes(r.status))
        return {status:'read-stopped',...(diagnostic?{failure:failureCode(r)}:{})};
      results.push({...r,n:old.ids.indexOf(thread)+1});
    }
    const out=pick(pack,results,choice.focus);
    if(diagnostic)out.diagnostics=results.map(summary);
    return results.some(x=>x.status!=='ready'||x.gaps.length)?{...out,partial:true}:out;
  }finally{results.length=0;if(owns())h.save(null);}
}

// Only literal classes may be shown, never host text, identifiers or prior results.
function failureCode(r){
  if(r.status==='scope'){
    if(['item-revision','page-revision'].includes(r.cause))return 'revision';
    if(['item-turn-count','item-turn-id','item-turn-start','item-turn-end'].includes(r.cause))
      return r.cause;
    if(['item-missing-id','item-missing-thread','item-missing-kind','item-missing-host'].includes(r.cause))
      return 'item-metadata';
    return 'scope';
  }
  return ['cursor','shape','order','clock','denied','timeout','budget','request-limit','source-error']
    .includes(r.status)?r.status:'invalid';
}

async function invoke(a,h){
  try{return await run(a,h);}catch{return {status:'stopped'};}
}

// Interactive smoke test, deliberately accepts no host capabilities or system ID.
async function simulate(action,{pack,load,save}){
  if(pack?.synthetic!==true)return {status:'stopped'};
  const samples=[
    ['长输入时显存不足','我需要降低本地推理显存占用。'],
    ['每周汇总多份工作表','我每周都要合并 Excel 工作表。'],
    ['已完成的文档处理','我正在处理 PDF。','已经全部完成了。']
  ];
  const end=Date.parse(pack.date+'T00:00:00+08:00');
  const threads=samples.map(([title],i)=>({id:'example'+i,hostId:'local',kind:'codex',
    title,cwd:'demo/合成项目',updatedAt:end-(i+1)*3600000}));
  const host={synthetic:true,self:'demo',pack,load,save,
    list:()=>({threads}),
    read:({threadId})=>{
      const i=threads.findIndex(x=>x.id===threadId);
      const thread=threads[i];
      const turns=samples[i].slice(1).reverse().map((text,j)=>{
        const t=thread.updatedAt-j*1000;
        return {id:'t'+j,startedAt:t-50,completedAt:t,status:'completed',
          items:[{id:'u',type:'userMessage',content:[{type:'text',text}]}]};
      });
      return {thread,turns,page:{hasMore:false}};
    }};
  const result=await invoke(action,host);
  if(result.status==='offered')result.notice='合成演示。回复编号只选择虚构任务，不授权也不读取真实会话。可多选或取消。'+
    (action.diagnostics===true?diagnosticNotice:'');
  return result;
}
// Use only the already visible report. No saved selection or new conversation read.
function card(pack,visible,code,action){
  if(!/^P0[1-4]$/.test(code)||!['expand','assess'].includes(action))return {status:'stopped'};
  const keys=Object.keys(pack.reports).filter(k=>pack.reports[k]===visible);
  if(keys.length!==1)return {status:'stopped'};
  const markdown=pack.cards?.[keys[0]]?.[code]?.[action];
  return markdown?{status:'card',markdown}:{status:'stopped'};
}
module.exports={invoke,simulate,card};
