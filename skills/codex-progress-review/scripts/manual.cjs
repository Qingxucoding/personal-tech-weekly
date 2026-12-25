'use strict';
const {practiceProfile,shortlist,coverage}=require('./weekly.cjs');

// Only the trusted in-process caller gets a draft. No I/O in match().
function match(pool,text) {
  if (!pool || pool.edition!=='practice' || pool.personal!==false || pool.session!==true ||
      !Array.isArray(pool.catalog) || !Array.isArray(pool.manifest) ||
      pool.manifest.length!==pool.catalog.length || 'items' in pool ||
      typeof text!=='string' || Buffer.byteLength(text)>4096) throw Error('invalid');
  const {catalog,prior=[],...draft}=pool;
  const {tasks}=practiceProfile([{status:'ready',gaps:[],n:1,messages:[{role:'user',text}]}],[],true);
  draft.items=shortlist(catalog,tasks);
  const counts=coverage(catalog,prior,draft.items,tasks);
  const status=!text.trim()?'no-material':!counts.tasks?'no-intent':
    draft.items.length?'review-pending':'no-candidates';
  return {status,counts,candidates:draft.items.length,draft};
}
module.exports={match};

async function summary() {
  if(process.argv.length!==2 || process.stdin.isTTY) throw Error('pipe');
  let bytes=0;
  const chunks=[];
  for await(const chunk of process.stdin) {
    if((bytes+=chunk.length)>640*1024) throw Error('size');
    chunks.push(chunk);
  }
  const {pool,text}=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks)));
  const {status,counts,candidates}=match(pool,text);
  process.stdout.write(JSON.stringify({status,counts,candidates}));
}
if(require.main===module) summary().catch(()=>{process.exitCode=1;process.stderr.write('输入无效\n');});
