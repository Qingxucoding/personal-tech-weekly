'use strict';
const C=require('./contracts.cjs');
const {MAX,check,stamp,id,safe}=C;
const {opportunities}=require('./weekly.cjs');

function millis(value) {
  if (!Number.isSafeInteger(value)) return NaN;
  const n=value<1e10 ? value*1000 : value;
  return stamp(n) ? n : NaN;
}
const local=t=>t && t.kind==='codex' && t.hostId==='local'
  && (t.archived===undefined||t.archived===false)
  && (t.isArchived===undefined||t.isArchived===false) && id(t.id);
// Distinguish missing metadata from an actual mismatch. Only fixed codes may leave the scanner.
function origin(meta,expected) {
  if(!meta||typeof meta!=='object')return 'missing-thread';
  if(!id(meta.id))return 'missing-id';
  if(meta.id!==expected)return 'wrong-id';
  if(meta.hostId!=='local')return meta.hostId==null?'missing-host':'wrong-host';
  if(meta.kind!=='codex')return meta.kind==null?'missing-kind':'wrong-kind';
  return local(meta)?null:'archive-state';
}
function unpack(r) {
  if (!r || r.isError) throw Error('tool');
  return r.structuredContent ?? (r.content ? JSON.parse(r.content[0].text) : r);
}
function options(n) {
  check(Number.isInteger(n)&&n>=1&&n<=MAX.threads,'limit');
  return {hostId:'local',source:'codex',mode:'history',archived:false,limit:n};
}

// The callback MUST be bound to local Codex history by the trusted host.
// Emit only explicit metadata. Never copy the summary, preview, full path or raw result.
async function discover(list, {allowed=false,now,window,exclude=[],limit=10}={}) {
  check(allowed===true && stamp(now),'discovery consent');
  C.policy(window);
  const {start,end}=window;
  check(now>=end && now<end+C.DAY*7,'discovery period');
  const response=unpack(await list(options(limit)));
  const rows=response.threads;
  check(Array.isArray(rows),'list response');
  const seen=new Set(exclude), candidates=[];
  let future=0, skipped=0;
  for (const x of rows.slice(0,limit)) {
    if (!local(x)||seen.has(x.id)) {skipped++;continue;}
    const at=millis(x.updatedAt);
    if (!stamp(at)||at<start) {skipped++;continue;}
    if (at>now) {future++;continue;}
    const project=typeof x.cwd==='string' ? x.cwd.split(/[\\/]/).at(-1) : null;
    seen.add(x.id);
    candidates.push({thread:x.id,title:safe(x.title,80)?x.title:'（标题已隐藏）',
      project:safe(project,48)?project:'（项目已隐藏）',at});
  }
  candidates.forEach(Object.freeze);
  return {candidates:Object.freeze(candidates),future,skipped,more:!!response.nextCursor};
}

// Match explicit 1-based choices against the displayed snapshot, never a refreshed list.
// Selection only marks relevance. It does not approve access or change preferences.
function selectReferences(window,candidates,numbers=[]) {
  C.policy(window);
  check(Array.isArray(candidates)&&candidates.length<=MAX.threads&&
    candidates.every(c=>id(c?.thread))&&
    new Set(candidates.map(c=>c.thread)).size===candidates.length,'candidates');
  check(Array.isArray(numbers)&&new Set(numbers).size===numbers.length,'selection');
  const threads=Array.from(numbers,n=>{
    check(Number.isInteger(n)&&n>=1&&n<=candidates.length,'selection index');
    return candidates[n-1].thread;
  });
  return Object.freeze({issue:window.issue,run:window.run,threads:Object.freeze(threads)});
}

// Count serialized UTF-8 bytes as conservative budget units, NOT billed tokens.
function cost(value) {
  let n=0;
  for (const c of JSON.stringify(value)) {
    const v=c.codePointAt(0);
    n+=v<128?1:v<2048?2:v<65536?3:4;
  }
  return n;
}
function clean(text) {
  if(typeof text!=='string' || !text.trim() || text.length>32768) return null;
  const parts=[];
  let fence=false;
  for (const line of text.split(/\r?\n/)) {
    if (/^\s*(?:\x60{3,}|~{3,})/.test(line)) {fence=!fence; continue;}
    if (fence || !line.trim()) continue;
    if (/^\s*(?:PS [^>]*>|Traceback|File "|[>$#]|<[^>]+>|at \S+\s*\()/.test(line)) continue;
    if(!safe(line,1200)) return null;
    parts.push(line.trim());
  }
  return !fence && parts.length ? parts.join(' ') : null;
}
function parse(reply,count) {
  check(typeof reply==='string'&&reply.length<=120,'reply');
  const text=reply.trim().replace(/[０-９]/g,c=>String(c.charCodeAt(0)-65296));
  if(text==='取消')return {mode:'cancel'};
  if(text==='全部跳过')return {mode:'basic'};
  if(text==='仅公开周报')return {mode:'public'};
  // Slash is permitted only in a complete, numeric-only selection.
  // Reject focus clauses, mixed separators, free text and non-index components.
  const numericList=/^(?:10|[1-9])(?:\s*[/／]\s*(?:10|[1-9]))+$/.test(text);
  const parts=(numericList?text.replace(/[/／]/g,'、'):text).split(/\s*[,，;；]\s*重点(?:关注)?\s*[:：]?\s*/);
  check(parts.length<=2,'reply');
  const numbers=s=>{
    const a=s.split(/\s*[,，、和及]\s*/).map(v=>v.replace(/^第\s*(10|[1-9])\s*(?:号|项|个对话)$/,'$1'));
    check(a.every(v=>/^(?:[1-9]|10)$/.test(v)&&Number(v)<=count)&&new Set(a).size===a.length,'reply');
    return a.map(Number);
  };
  const picked=numbers(parts[0].replace(/^(?:仅|只)?(?:选择|选|关注|参考|看)\s*[:：]?\s*/,''));
  const focus=parts.length===2?numbers(parts[1]):[];
  check(focus.every(n=>picked.includes(n)),'reply');
  return {mode:'review',numbers:[...focus,...picked.filter(n=>!focus.includes(n))],focus};
}

// Remove only stand-alone data lines. Mixed lines and sensitive assignments
// still fail as a unit. Do not join text across a removed line into one claim.
function lineFilter(text) {
  if(typeof text!=='string'||text.length>32768||/[`]{3}|~~~|[\u0000-\u0008\u000b\u000c\u000e-\u001f\u202a-\u202e\u2066-\u2069]/.test(text))return null;
  const lines=text.split(/\r?\n/);
  const keep=[];
  let removed=false;
  for(const line of lines){
    if([...line].length>1200)return null;
    if(/(?:password|passwd|secret|token|api[_ -]?key|密码|密钥|令牌)\s*[:=：]|bearer\s+\S|(?:gh[pousr]_|sk-|github_pat_)|-----BEGIN /i.test(line))return null;
    if(/^(?:(?:https?:\/\/|[a-z]:[\\/]|\/(?:home|Users|root)\/)[a-z0-9._~%+@:/?&=\\#-]+|[\w.+-]+@[\w.-]+\.[a-z]{2,})$/i.test(line.trim())){
      removed=true;continue;
    }
    if(line.trim()){
      const safePart=clean(line);
      if(!safePart)return null;
      keep.push(safePart);
    }
  }
  if(!removed)return null;
  return keep.length?keep.join('\n'):null;
}
function createReview({window,selection,grants,read,now,elapsed,limits={},redact=false,olderFragments=false,widePage=false}) {
  C.policy(window);
  const p={...window};
  check(typeof now==='function'&&typeof elapsed==='function'&&typeof read==='function','host');
  // A full first page avoids depending on item fragments with incomplete identity.
  const caps={...MAX,items:widePage===true?100:MAX.items,turnsPerPage:4,perThread:4000};
  const cfg={...caps};
  for(const [key,n] of Object.entries(limits)){
    check(['threads','perThread','total','seconds','pages','requests'].includes(key)&&
      Number.isInteger(n)&&n>=1&&n<=caps[key],'limit');
    cfg[key]=n;
  }
  check(Array.isArray(grants)&&grants.length<=cfg.threads,'grants');
  const chosen=new Set();
  if(selection!==undefined) {
    C.exact(selection,'issue run threads');
    check(selection.issue===p.issue&&selection.run===p.run&&Array.isArray(selection.threads)
      &&selection.threads.length<=cfg.threads,'selection scope');
    for(const key of selection.threads) {
      check(id(key)&&!chosen.has(key),'selection thread');
      chosen.add(key);
    }
  }
  const approvals=new Map(),used=new Set();
  for(const g of grants) {
    C.grant(g,p);
    check(!approvals.has(g.thread),'duplicate grant');
    if(chosen.has(g.thread))approvals.set(g.thread,{...g});
  }
  // Deliberately serial: no speculative calls before checking the remaining budget.
  const t0=elapsed();
  check(Number.isFinite(t0),'clock');
  let total=0,busy=false,lastTick=t0,lastWall=0;
  let calls=0,stop=null;
  const metrics=()=>({threads:used.size,units:total,requests:calls,
    elapsedMs:Math.round(lastTick-t0),limits:{requests:cfg.requests,pages:cfg.pages,
      seconds:cfg.seconds,perThread:cfg.perThread,total:cfg.total},stop});
  function valid(key,reading=true) {
    const g=approvals.get(key),t=now(),tick=elapsed();
    if(!stamp(t)||t<lastWall||!Number.isFinite(tick)||tick<lastTick){
      approvals.clear();
      return 'clock';
    }
    lastWall=t; lastTick=tick;
    if(!g||t<g.approvedAt||t>=g.expiresAt)return 'denied';
    if(reading && tick-t0>=cfg.seconds*1000)return 'timeout';
    return null;
  }
  async function scan(thread) {
    if(busy)return {status:'busy'};
    const denied=valid(thread);
    if(denied)return {status:denied};
    if(used.has(thread))return {status:'already-used'};
    if(stop==='total'||total>=cfg.total){stop='total';return {status:'budget'};}
    if(calls>=cfg.requests){stop='requests';return {status:'request-limit'};}
    used.add(thread); busy=true;
    let cursor,seen=new Set(),cursors=new Set(),pages=0,lastAt=Infinity;
    const data=[];
    const gaps=new Set();
    let sourceBytes=0,skipped=0,revision=null,kept=0,outside=false;
    const stats=()=>({sourceBytes,skipped,gaps:[...gaps]});
    const fail=status=>({status,pages,...stats()}); // no partial text or raw exceptions
    function rejectScope(stage,reason){
      return {...fail('scope'),cause:stage+'-'+reason};
    }
    function gap(code){gaps.add(code);skipped++;}
    // Newest first. A gap in newer user intent could conceal a cancellation.
    // Never restore older needs across such a gap. File-only/image-only input has no intent.
    function addUsers(items){
      const users=items.filter(x=>x.type==='userMessage').reverse();
      if(!users.length){gap('no-user');return;}
      for(const it of users){
        if(!Array.isArray(it.content)||it.truncated||it.textTruncated){
          gap('incomplete');return 'incomplete';
        }
        const parts=it.content.filter(x=>x.type==='text');
        if(!parts.length){gap('no-text');continue;}
        if(parts.some(x=>x.truncated||x.textTruncated||typeof x.text!=='string')){
          gap('incomplete');return 'incomplete';
        }
        const values=parts.map(x=>{
          const original=clean(x.text);
          if(original||!redact)return original;
          const keptText=lineFilter(x.text);
          if(keptText)gap('redacted');
          return keptText;
        });
        if(values.some(v=>!v)){
          const oversized=parts.some(x=>x.text.length>32768||x.text.split(/\r?\n/).some(line=>[...line].length>1200));
          const code=oversized?'oversize':'filtered';
          gap(code);
          if(!oversized&&parts.every(x=>/^(?:[a-z]:[\\/]|https?:\/\/|\/(?:home|Users)\/)[^\s]+$/i.test(x.text.trim())))continue;
          return code;
        }
        const msg={role:'user',text:values.join(' ')};
        const next=(kept||1)+cost(msg)+1; // JSON array separators and brackets
        if(next>cfg.perThread||total+next>cfg.total){
          if(total+next>cfg.total)stop='total';
          gap('budget');return 'budget';
        }
        kept=next;
        data.push(msg);
      }
    }
    function bounded(code){
      gaps.add(code);
      return finish();
    }
    function finish() {
      const reason=valid(thread); if(reason)return fail(reason);
      if(!data.length){
        if(gaps.size)return fail([...gaps].at(-1));
        gaps.add(outside?'outside-window':'empty');
        return fail('unchanged');
      }
      total+=kept;
      return {status:'ready',pages,units:kept,...stats(),messages:data.reverse()};
    }
    try {
      while(pages<cfg.pages) {
        const reason=valid(thread); if(reason)return fail(reason);
        const req={threadId:thread,hostId:'local',includeTurns:true,includeOutputs:false,
          maxOutputCharsPerItem:0,turnLimit:cfg.turnsPerPage,itemLimit:cfg.items};
        if(cursor)req.cursor=cursor;
        if(calls>=cfg.requests){stop='requests';return bounded('request-limit');}
        calls++;pages++;
        const raw=await read(req);
        const after=valid(thread); if(after)return fail(after);
        const {thread:meta,turns,page}=unpack(raw);
        sourceBytes+=cost(raw);
        const issue=origin(meta,thread);
        if(issue)return rejectScope('page',issue);
        if(!page||typeof page.hasMore!=='boolean'||page.hasMore!==!!page.nextCursor||!Array.isArray(turns)||
           turns.length>cfg.turnsPerPage||!turns.length&&page.hasMore)return fail('shape');
        if(!stamp(millis(meta.updatedAt)) || millis(meta.updatedAt)>lastWall)return fail('clock');
        {
          if(page.hasMore&&typeof page.nextCursor!=='string')return fail('cursor');
          if(revision!==null&&millis(meta.updatedAt)!==revision)return rejectScope('page','revision');
          revision=millis(meta.updatedAt);
        }
        for(const turn of turns) {
          const at=millis(turn.startedAt);
          if(!id(turn.id)||!stamp(at)||at>lastWall||at>lastAt)return fail('order');
          lastAt=at;
          if(seen.has(turn.id))continue;
          seen.add(turn.id);
          if(at>=p.end){outside=true;continue;}
          if(at<p.start){outside=true;return finish();}
          if(turn.status!=='completed'||turn.error||!Array.isArray(turn.items)||
             !turn.items.length||turn.items.length>cfg.items)return bounded('incomplete');
          if(turn.completedAt!=null) {
            const done=millis(turn.completedAt);
            if(!stamp(done)||done<at||done>lastWall)return fail('clock');
            if(done>=p.end)return bounded('cross-boundary');
          }
          const items=turn.items.slice();
          let itemCursor=turn.nextItemCursor;
          // Acknowledgements alone are not a task. Continue only inside the same
          // grant and page budget. Never score the prefix of a split turn.
          if(itemCursor!=null&&typeof itemCursor!=='string')return fail('cursor');
          if(itemCursor&&data.length&&(olderFragments!==true||
            [...opportunities(data.slice().reverse()).values()].some(task=>!task.auxiliary)))
            return bounded('older-multipart');
          const visited=new Set();
          while(itemCursor) {
            if(typeof itemCursor!=='string'||visited.has(itemCursor))return fail('cursor');
            if(pages>=cfg.pages)return bounded('page-limit');
            const invalid=valid(thread); if(invalid)return fail(invalid);
            if(calls>=cfg.requests){stop='requests';return bounded('request-limit');}
            visited.add(itemCursor);calls++;pages++;
            const packet=await read({threadId:thread,hostId:'local',includeTurns:true,
              includeOutputs:false,maxOutputCharsPerItem:0,turnLimit:1,itemLimit:cfg.items,itemCursor});
            const late=valid(thread); if(late)return fail(late);
            const fragment=unpack(packet);
            sourceBytes+=cost(packet);
            const mismatch=origin(fragment.thread,thread);
            if(mismatch)return rejectScope('item',mismatch);
            if(millis(fragment.thread.updatedAt)!==millis(meta.updatedAt))return rejectScope('item','revision');
            const part=fragment.turns?.[0];
            {
              if(!Array.isArray(fragment.turns)||fragment.turns.length!==1)return rejectScope('item','turn-count');
              if(part?.id!==turn.id)return rejectScope('item','turn-id');
              if(millis(part.startedAt)!==at)return rejectScope('item','turn-start');
              if(part.completedAt!==turn.completedAt)return rejectScope('item','turn-end');
            }
            if(part.status!=='completed'||part.error||
               !Array.isArray(part.items)||!part.items.length||part.items.length>cfg.items)
              return fail('incomplete');
            items.push(...part.items);
            if(items.some(x=>!id(x.id))||new Set(items.map(x=>x.id)).size!==items.length)
              return fail('incomplete');
            itemCursor=part.nextItemCursor;
            if(itemCursor!=null&&typeof itemCursor!=='string')return fail('cursor');
          }
          if(addUsers(items))return finish();
        }
        if(!page.hasMore)return finish();
        cursor=page.nextCursor;
        if(typeof cursor!=='string'||!cursor||cursors.has(cursor))return fail('cursor');
        cursors.add(cursor);
        // Only cut off older pages after checking the entire returned page.
        if(pages<cfg.pages&&data.length>=2&&opportunities(data.slice().reverse()).size>=2)
          return bounded('sufficient');
      }
      return bounded('page-limit');
    }catch{return fail(valid(thread)||'source-error');}
    finally{busy=false;}
  }
  return {scan,metrics};
}
module.exports={discover,selectReferences,createReview,parse};
