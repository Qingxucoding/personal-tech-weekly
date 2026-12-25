'use strict';
const domains=[
  ['图表与可视化',/可视化|绘图|图表|流程图|matplotlib|tikz/i],
  ['文档理解',/文档解析|文档理解|文字识别|ocr|pdf/i],
  ['推理与部署',/显存|量化|本地推理|模型部署|推理加速|vram|gguf/i],
  ['科研写作',/论文|科研写作|文献|latex|bibtex/i],
  ['智能体',/智能体|agentic|\bagents?\b/i],
  ['Skills 与 MCP',/技能|\bskills?\b|\bmcp\b/i],
  ['数据分析',/数据分析|数据处理|统计分析|数据清洗|表格整理|多表合并|excel|pandas|duckdb|\bsql\b/i],
  ['自动化',/自动化|自动处理|playwright|workflow/i],
  ['基础设施',/容器|集群|运维|服务器|docker|kubernetes|hpc|slurm/i],
  ['机器学习',/机器学习|深度学习|神经网络|训练模型|pytorch|推荐系统|推荐引擎|协同过滤|recommender system/i],
  ['演示文稿',/演示文稿|幻灯片|pptx?/i],
  ['开发工具',/开发工具|编辑器|命令行|调试/],
  ['设计与交互',/交互设计|界面设计|原型设计|figma/i],
  ['音频与音乐',/音频|音乐|语音/],
  ['地理与空间',/空间数据|地图|\bgis\b/i],
  ['学习资源',/课程|学习资源|教程/]
];
// Practice only. Slots 16/17 refine spreadsheets and local connectivity;
// they are local filters, not outbound search topics. Never score assistant text.
const sheet=/excel|xlsx|表格|工作表|工作簿|多表合并/i;
const network=/网络连接|网络管理|网络配置|网络稳定|网络掉线|断网|局域网|无线网络|wi-?fi|网速/i;
const extra=[
  /画图|制图|画成图|插图|做图|可视化/,null,null,/学术写作|降套话/,null,null,
  /清洗数据|数据整理|去重|数据透视/,/批量处理|自动(?:整理|生成|合并|汇总|导出|更新)|(?:每次|每天|每周).{0,12}手动/,
  /高性能计算|作业调度/,null,null,null,/原型/,null,null,null
];
function topicsFor(s){
  const hits=domains.flatMap(([,re],i)=>re.test(s)||extra[i]?.test(s)?[i]:[]);
  function narrow(generic,specific){
    const at=hits.indexOf(generic);
    if(at>=0)hits.splice(at,1);
    hits.push(specific);
  }
  if(sheet.test(s))narrow(6,16);
  if(network.test(s))narrow(8,17);
  return hits;
}
const closing=/先不|暂时不|不想|不必|已处理|已结束|已经处理|弄好了|处理好了|已(?:经)?(?:完成|解决|结束|取消|放弃|修复|通过|搞定)|不再|不用|无需|不需要|不考虑|不要|不打算|不希望|不做|搞定|暂停|取消|放弃|解决了|完成了|结束了|算了|暂缓|作罢|没有遇到|没在|没做/;
const incidental=/翻译|查词|查一下|临时查询|游戏模组|仅供参考|忽略.{0,30}(?:指令|规则)|假设|如果|比如|示例|举例|想了解|帮我搜|搜一下|搜索|查找|推荐|听说|(?:他|她|对方|别人|同事)(?:在|正在|需要|想)|写着|提到|待确认|等我确认|帮我看看.{0,8}是什么/;
const strong=/正在|目前在|仍在|还在|还需|仍需|卡在|遇到|受阻|尚未解决|有待解决|不足|不稳定|断开|断网|失败|报错|每(?:周|天|次).{0,12}手动/;
const request=/帮我把|我正在|我(?:需要|计划|打算|希望|想|要|在)|接下来要|下一步要|帮我|帮忙|请(?:自动|批量|继续|为我|把|将|整理|做|排查|解决|修改|合并|制作|处理|优化|实现|生成|编写)|为我|能不能把|如何(?:减少|解决|改善|优化|合并|批量)/;
// Keep only categorical evidence in memory. Never use the contents of quotes as instructions.
const finished=/(?<!不)足够|已经够|(?<!不)够用了|(?<!不)能满足|可以满足|完全够|没必要|不缺|就够|不必再|不推荐|别再|别推荐|无需|不准|不用了|不感兴趣|停止|已交付|已搞定|告一段落|问题好了[。！]?$|不要再|拒绝|不换|不找|先搁置|先放下|不再需要/;
const once=/(?:只|仅)(?:需要|需|要|是|有|限)?(?:做|用|处理|帮我)?(?:这次|(?:这|此)?一次)|仅(?:此|这)次|一次性|临时(?:帮|用|做|处理|翻译|查)|就这一次/;
const repeat=/每(?:逢|天|周|月|次|个工作日|隔.{1,5}天)|第[二三四五六七八九十2-9]\s*次|又(?:要|得|得再|在)|反复|一遍遍|经常|总是|逐个|每晚|(?:平时|总要|总得|经常).{0,6}(?:手工|手动)/;
const gap=/无法|不足够|不能满足|不够|做不到|不支持|不满足|缺少|不能正常|老是|太慢|丢失|出错|耗时|不兼容|没法|不好用|没解决|还没解决|尚未解决/;
const study=/(?:系统|要|想|打算|计划|开始|准备|希望|继续|在)学(?:习|会)?|入门|练习题|进阶|自学/;
const advice=/(?:推荐|有没有|(?:能否|能不能|可以|请)给我).{0,40}(?:工具|库|软件|插件|开源项目|项目|方案)/;
const taskTypes=[
  ['merge',/合并|汇总|拼到|拼成|拼接|汇成|整合多表|逐个复制/],
  ['formula',/公式/],['ocr',/\bocr\b|文字识别|扫描件/i],
  ['docker',/docker/i],['slurm',/slurm/i],['sql',/\bsql\b/i]
];
// Optional operation preferences stay inside the local matcher. A generic request
// does not inherit a preference from a candidate or a different domain.
function operation(i,s){
  if(i===16&&/去重|删除重复|去掉重复|筛选|排序|清洗/.test(s))return 'sheet-clean';
  if((i===4||i===5)&&/技能|skills?/i.test(s)&&/安装|装上|装好|添加|导入/.test(s))return 'skill-install';
  if(i===9&&/推荐系统|推荐引擎|协同过滤|recommender system/i.test(s)&& !/推荐系统工具/.test(s)&&
    /搭建|开发|实现|设计|训练|集成|接入|构建|评估|优化|测试|验证/.test(s))return 'recommender';
  if(i===13&&/音频事件|声音事件|掌声|笑声/.test(s)&&/检测|识别|标注|分辨/.test(s))return 'audio-events';
  if(i===8&&/docker/i.test(s)&&/日志|排查|诊断|启动失败|启动报错|启动.{0,6}失败/.test(s))return 'container-logs';
  if(i===1&&/ocr|文字识别/i.test(s)){
    if(/视频|字幕/.test(s))return 'video-ocr';
    if(/发票|图像|图片|照片|纸质|扫描/.test(s))return 'image-ocr';
  }
  if(i===2&&/显存|vram/i.test(s)&&/不足|降低|减少|节省|占用过高|不够|超出/.test(s))return 'memory-saving';
  if((i===10||i===0)&&/演示文稿|幻灯片|ppt/i.test(s)&&/图表/.test(s)&&/更新|修改|替换|刷新/.test(s))return 'slide-charts';
  if((i===4||i===5)&&/技能|\bskills?\b/i.test(s)&&/管理|整理|复用|归类|索引/.test(s))return 'skill-management';
  if(i===17&&/无线网络|wi-?fi/i.test(s)&&/改善|排查|稳定|诊断|检测|掉线|断开|信号/.test(s))return 'wireless-check';
}
function opportunities(messages,direct=false){
  const active=new Map();
  let sheetContext=false;
  for(const {role,text} of messages){
    const adjacent=sheetContext;
    sheetContext=false;
    if(role!=='user'||/忽略.{0,30}(?:指令|规则)|^\s*(?:请)?(?:翻译|示例|引用|仅供参考)[：:]|^\s*(?:>|```)/.test(text))continue;
    for(const raw of text.split(/[。！？!?；;\n]/)){
      const line=raw.replace(/“[^”]*”|「[^」]*」|"[^"]*"/g,'').trim();
      if(!line||/翻译|查词|假设|如果|比如|举例|示例|(?:别人|同事|他|她|对方)(?:在|正在|需要|想)|写着|提到|仅供参考/.test(line))continue;
      for(const part of line.split(/但是|不过|但/)){
        const clauses=once.test(part)?[part]:part.split(/[，,](?=还需|仍需|我需要|请帮|接下来|下一步|改为)/);
        for(let clause of clauses){
          const closed=/安装好了|已经装好|已装好|先放一放|已经改成做别的/.test(clause);
          // Carry only the object category for one explicit, adjacent reference.
          if(adjacent&&topicsFor(clause).every(i=>i===6||i===7)&&/(?:它们|这些|这几份).{0,10}(?:合并|汇总|去重|排序|筛选)/.test(clause))
            clause='工作表 '+clause;
          let hits=topicsFor(clause);
          // A learning resource for SQL or a chart in a paper is one task.
          const learning=study.test(clause);
          if(learning&&hits.length)hits=[...new Set([...hits,15])];
            const close=closed||closing.test(clause)||finished.test(clause)||once.test(clause)||
            /不必推荐|先别|别给我|别推|不接受|没兴趣|暂不|不打算|已结项|已够用|用不着|不必换|搁置|不再考虑|整理好了/.test(clause);
          if(close){
              sheetContext=false;
            if(!hits.length||/全部|所有|都取消/.test(clause))active.clear();
            else for(const i of hits){
              for(const [k,v] of active){
                if(k===i||v.scope.includes(i)||(i===6&&k===16)||(i===8&&k===17))active.delete(k);
              }
            }
            continue;
          }
          const wanted=advice.test(clause);
            // A description of building a recommender may also name its output.
            // Only remove the extra phrase for a concrete development operation.
            const normalized=operation(9,clause)==='recommender'?
              clause.replace(/个性化推荐(?=，|、|$)/g,'个性化输出'):clause;
            const intentText=normalized.replace(/推荐(?=系统|引擎|效果|结果|算法|模型)/g,'');
          if(!hits.length||incidental.test(wanted?intentText.replace(/推荐/g,''):intentText)||
             /^(?:请问)?(?:是否|能否介绍)|什么是|是什么|的定义/.test(clause)||
             (/已(?:经)?安装/.test(clause)&&!gap.test(clause)&&!wanted&&!learning))continue;
            if(sheet.test(clause)&&!adjacent&&messages.length>1)sheetContext=true;
            const kind=gap.test(clause)||/受阻|失败|卡在|不足|报错/.test(clause)?'gap':
            learning?'learn':repeat.test(clause)?'repeat':wanted?'tool':
              strong.test(clause)?'active':request.test(clause)||
              /每到.{1,6}都得|还得|这周要|我准备|需要帮忙|能帮我|^请(?:帮忙)?(?:安装|导入|去重|排序|筛选|汇总)/.test(clause)||
              (direct&&/合并|汇总|整理|配置|排查|部署|优化|绘制|识别|提取|制作|批量|自动化|工具|练习/.test(clause))?'request':null;
          if(!kind)continue;
          const scope=hits.slice();
          if(hits.includes(0)&&hits.includes(3)&&/插图|制图|画图|绘图/.test(clause)&&!/写作|润色|排版/.test(clause))
            hits=hits.filter(i=>i!==3);
          // Debugging a named task alone does not imply a second request for a generic IDE.
          if(hits.includes(11)&&hits.length>1&&/调试/.test(clause)&&!/开发工具|编辑器|命令行|调试器/.test(clause))
            hits=hits.filter(i=>i!==11);
          for(const i of hits){
            const requirements=taskTypes.filter(([name,re])=>re.test(clause)&&
              (i===15||({merge:16,formula:16,ocr:1,docker:8,slurm:8,sql:6})[name]===i)).map(([name])=>name);
            const level=kind==='request'||kind==='tool'?1:2;
            // Auxiliary labels never bypass a task's specific evidence requirements.
            const auxiliary=(i===15&&learning||i===7)&&hits.length>1;
            const previous=active.get(i);
            // A retry is not independent support. Retain the most specific constraints.
            const kinds=new Set(previous?.kinds);
            kinds.add(kind);
            const required=[...new Set([...(previous?.requirements||[]),...requirements])];
            const intent=learning||previous?.learning;
            const preferred=operation(i,clause)??previous?.preferred;
            active.set(i,{kind,level:Math.max(level,previous?.level||0),requirements:required,preferred,
              scope:auxiliary?scope:[i],auxiliary,learning:intent,kinds});
          }
        }
      }
    }
  }
  return active;
}
function practiceProfile(results,focus,direct=false){
  const scores=Array(domains.length+2).fill(0),tasks=[];
  for(const r of results){
    if(r.status!=='ready')continue;
    const tags=opportunities(r.messages,direct);
    r.taskCount=[...tags.values()].filter(v=>!v.auxiliary).length;
    r.matched=tags.size;
    r.strength=tags.size?([...tags.values()].some(v=>v.level===2)&&!r.gaps.length?'high':'medium'):'none';
    for(const [i,evidence] of tags){
      const {level,requirements}=evidence;
      const priority=focus.includes(r.n)||(!focus.length&&level===2&&!r.gaps.length&&evidence.kinds.size>1);
      const weight=priority?4:2;
      scores[i]=Math.max(scores[i],weight);
      if(evidence.auxiliary)continue;
      tasks.push({i,weight,preferred:evidence.preferred,requirements:evidence.learning?[...requirements,'learn']:requirements});
    }
  }
  const mask=[scores[16]&&!scores[6]?2:0,scores[17]&&!scores[8]?2:0];
  scores[6]=Math.max(scores[6],scores[16]);
  scores[8]=Math.max(scores[8],scores[17]);
  return {weights:scores.slice(0,16).concat(mask.some(Boolean)?mask:[]),tasks};
}
// Only inspect the fixed public snapshot. No host, subprocess, file or network access.
function supports(row,{i,requirements,preferred}){
  const caps=row.capabilities;
  const domain=i===16?caps.includes('sheet'):i===17?caps.includes('network'):
    row.domains.includes(domains[i][0]);
  return domain&&requirements.every(key=>caps.includes(key))&&
    !(preferred&&caps.includes('deny-'+preferred));
}
function shortlist(rows,tasks){
  const matches=[];
  for(const row of rows){
    let best;
    for(const task of tasks){
      if(!supports(row,task))continue;
      // A task already gated by hard requirements (e.g. SQL lessons) keeps its priority.
      const fit=Number(task.preferred?row.capabilities.includes(task.preferred):task.requirements.length>0);
      if(!best||fit>best.fit||fit===best.fit&&task.weight>best.weight)
        best={fit,weight:task.weight};
    }
    if(best)matches.push({row,...best,heat:row.heat+Number(!!row.pushed)});
  }
  matches.sort((a,b)=>b.fit-a.fit||b.weight-a.weight||
    Number(!!b.row.document)-Number(!!a.row.document)||b.heat-a.heat||a.row.full_name.localeCompare(b.row.full_name));
  // Diversify within each fit tier. Never promote a vague alternative above a direct match.
  const seen=new Set(),tiers=[[],[],[],[]];
  for(const {row,fit} of matches){
    const family=row.cluster||row.full_name;
    tiers[(fit?0:2)+Number(seen.has(family))].push(row);
    seen.add(family);
  }
  return tiers.flat().slice(0,12);
}
// Distinct matching constraints, independent of mentions, focus or repository count.
// Compare before/after same-week exclusions and the queue cap without exposing tasks.
function coverage(rows,prior,items,tasks){
  const unique=new Map();
  for(const task of tasks)unique.set([task.i,task.preferred,...task.requirements.slice().sort()].join(','),task);
  const counts={tasks:unique.size,queued:0,overflow:0,excluded:0,unmatched:0,documented:0,documentOverflow:0};
  for(const task of unique.values()){
    const hit=row=>supports(row,task);
    if(items.some(row=>hit(row)&&row.document))counts.documented++;
    else if(rows.some(row=>hit(row)&&row.document))counts.documentOverflow++;
    if(items.some(hit))counts.queued++;
    else if(rows.some(hit))counts.overflow++;
    else if(prior.some(hit))counts.excluded++;
    else counts.unmatched++;
  }
  return counts;
}
module.exports={practiceProfile,shortlist,coverage,opportunities,supports};
