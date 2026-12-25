'use strict';
// For a trusted local Node host only. No CLI entry, shell, terminal, files or external tools.
const {spawn}=require('node:child_process');
const path=require('node:path');
const {performance}=require('node:perf_hooks');
const MAX=512*1024;

function reviewCounts(raw){
  const lines=raw.split(/\r?\n/).filter(x=>x.startsWith('weekly-metrics: '));
  if(lines.length!==1)return {};
  try{
    const {counts}=JSON.parse(lines[0].slice('weekly-metrics: '.length));
    const keys=['pending','evidence_missing','review_rejected','review_passed','chosen'];
    return Object.fromEntries(keys.filter(k=>Number.isSafeInteger(counts?.[k])&&counts[k]>=0)
      .map(k=>[k,counts[k]]));
  }catch{return {};}
}

function step(python,op,bytes,deadline,signal){
  return new Promise(resolve=>{
    if(signal?.aborted)return resolve({status:'cancelled'});
    if(performance.now()>=deadline)return resolve({status:'timeout'});
    const proc=spawn(python,['-E','-s','-S','-B','-X','utf8',path.join(__dirname,'editions.py'),op,'--metrics'],
      {shell:false,windowsHide:true,stdio:['pipe','pipe','pipe']});
    let failure=null,size=0,metrics='';
    const chunks=[];
    function stop(reason){
      if(!failure)failure=reason;
      if(proc.pid&&!proc.killed)proc.kill();
    }
    const abort=()=>stop('cancelled');
    const timer=setTimeout(()=>stop('timeout'),Math.max(1,deadline-performance.now()));
    signal?.addEventListener('abort',abort,{once:true});
    proc.on('error',()=>{failure??='failed';});
    proc.stderr.setEncoding('utf8').on('error',()=>stop('failed')).on('data',part=>{
      if(metrics.length+part.length>8192)return stop('failed');
      metrics+=part;
    });
    proc.stdout.on('error',()=>stop('failed')).on('data',chunk=>{
      size+=chunk.length;
      if(size>MAX)return stop('oversize');
      if(!failure)chunks.push(chunk);
    });
    proc.once('close',code=>{
      clearTimeout(timer);
      signal?.removeEventListener('abort',abort);
      if(signal?.aborted)failure='cancelled';
      else if(performance.now()>=deadline)failure='timeout';
      if(failure||code!==0)return resolve({status:failure||'failed'});
      resolve({status:'ok',text:Buffer.concat(chunks).toString('utf8'),audit:reviewCounts(metrics)});
    });
    proc.stdin.on('error',()=>stop('failed')).end(bytes);
  });
}

async function dispatch(operation,draft,{python,signal,timeoutMs=15000}={}){
  let bytes;
  try{
    if(typeof python!=='string'||!path.isAbsolute(python)||!Number.isInteger(timeoutMs)||timeoutMs<1||timeoutMs>90000||
       (signal!==undefined&&!(signal instanceof AbortSignal))||!draft||typeof draft!=='object')
      return {status:'invalid'};
    if(signal?.aborted)return {status:'cancelled'};
    const deadline=performance.now()+timeoutMs;
    bytes=Buffer.from(JSON.stringify(draft),'utf8');
    if(bytes.length>MAX)return {status:'oversize'};
    const packet=JSON.parse(bytes.toString('utf8'));
    if(operation==='card'){
      // All project identifiers and outcome codes stay inside the anonymous pipe.
      if(!['visible','preview','archive'].includes(packet.source))return {status:'invalid'};
      const response=await step(python,'card',bytes,deadline,signal);
      if(response.status!=='ok')return response;
      const card=JSON.parse(response.text);
      if(card.executed!==false||card.written!==false||card.id!==packet.id||card.issue!==packet.issue||
         card.repo!==packet.repo||card.action!==packet.action||typeof card.markdown!=='string'||
         !['acknowledged','blocked','incomplete','reviewable','planned'].includes(card.status))
        return {status:'failed'};
      return card;
    }
    if(packet?.personal!==false||packet.session!==true||packet.edition!=='practice'||
       packet.evidence_required!==true||!Array.isArray(packet.manifest)||!Array.isArray(packet.items)||
       'catalog' in packet||'prior' in packet)return {status:'invalid'};
    const first=await step(python,'select',bytes,deadline,signal);
    if(first.status!=='ok')return first;
    const {rows,reason,counts}=JSON.parse(first.text);
    if(!rows.length)return {status:reason,counts,audit:first.audit};
    const final=await step(python,'preview',bytes,deadline,signal);
    if(final.status!=='ok')return final;
    if(!final.text.startsWith('# GitHub 科技周报'))return {status:'failed'};
    return {status:'preview',counts,audit:first.audit,markdown:final.text};
  }catch{return {status:'failed'};}
  finally{bytes?.fill(0);}
}
const preview=(draft,options)=>dispatch('preview',draft,options);
const card=(request,options)=>dispatch('card',request,options);
module.exports={preview,card};
