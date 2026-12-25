'use strict';
// This module has no I/O except for the local metadata + turn readers supplied by the host.
const {check,DAY,id,stamp}=require('./contracts.cjs');
const {discover,selectReferences,createReview}=require('./scan.cjs');
const {practiceProfile}=require('./weekly.cjs');
const aliases=new Map([
  ['sheet-clean','clean'],['skill-install','install'],['skill-management','manage'],
  ['memory-saving','memory'],['audio-events','audio'],['image-ocr','ocr'],
  ['container-logs','logs'],['recommender','ranking'],['slide-charts','slides']
]);
function topics(messages,direct=false){
  const {tasks}=practiceProfile([{status:'ready',n:1,gaps:[],messages}],[],direct);
  const found=new Set();
  for(const {i,preferred,requirements} of tasks){
    if(aliases.has(preferred))found.add(aliases.get(preferred));
    if(i===16){
      for(const k of ['merge','formula'])if(requirements.includes(k))found.add(k);
      if(!preferred&&!requirements.length)found.add('sheet');
    }
    if(i===5&&!preferred)found.add('skills');
    if(i===6&&requirements.includes('sql'))found.add('sql');
  }
  return [...found];
}

// Independent from the legacy frozen report pack. Exact names come only from a
// present, explicit user selection. No fuzzy matching, saved indices or fallback.
function once({self,run,now=Date.now,list,read}){
  let consumed=false;
  return async function review({allowed,selection}){
    if(consumed)return {status:'spent'};
    consumed=true;
    const t=now();
    check(allowed===true&&id(self)&&id(run)&&stamp(t)&&Array.isArray(selection)&&
      selection.length>0&&selection.length<=10,'consent');
    const scope=selection.map(({title,project})=>{
      check(typeof title==='string'&&title.length>0&&!title.includes('隐藏')&&
        typeof project==='string'&&project.length>0&&!project.includes('隐藏'),'selection');
      return {title,project};
    });
    const end=Math.floor((t+8*3600000)/DAY)*DAY-8*3600000;
    const window={start:end-7*DAY,end,run,issue:new Date(end+8*3600000).toISOString().slice(0,10)};
    try{
      const {candidates}=await discover(list,{allowed,window,now:t,exclude:[self]});
      const numbers=[];
      for(const {title,project} of scope){
        const matches=candidates.flatMap((c,i)=>c.title===title&&c.project===project?[i+1]:[]);
        if(matches.length!==1||numbers.includes(matches[0]))return {status:'ambiguous'};
        numbers.push(matches[0]);
      }
      const picked=selectReferences(window,candidates,numbers);
      const grants=picked.threads.map(thread=>({thread,run,issue:window.issue,source:'local-codex',
        scope:'progress-only',approvedAt:t,expiresAt:Math.min(t+180000,end+DAY)}));
      const scanner=createReview({window,selection:picked,grants,now,elapsed:now,widePage:true,read});
      const signals=[];
      for(const thread of picked.threads){
        const r=await scanner.scan(thread);
        if(!['ready','unchanged','filtered','oversize','incomplete','cross-boundary','no-user','no-text'].includes(r.status))
          return {status:'stopped'};
        const codes=r.status==='ready'?topics(r.messages):[];
        signals.push({coverage:r.status!=='ready'?'none':r.gaps.length?'partial':'complete',codes});
      }
      return {status:signals.some(x=>x.codes.length)?'matched':'no-signal',signals};
    }catch{return {status:'stopped'};}
  };
}
module.exports={topics,once};
