"""Offline dual-edition candidate screening and reviewed selection."""
from collections import Counter
import math,re
from ranking import (tags,day,merge,FEATURED,REGULAR,TRENDING,LOW_LIMIT,EMERGING,has)
import weekly as W
import budget as B
from edition_store import require,valid_repo,FAMILY,restrictions,recent,monday

TOPICS={
 'excel':'数据分析','spreadsheet':'数据分析','data-analysis':'数据分析','hpc':'基础设施',
 'slurm':'基础设施','docker':'基础设施','latex':'科研写作','ocr':'文档理解','pdf':'文档理解',
 'visualization':'图表与可视化','llm-inference':'推理与部署','mcp':'Skills 与 MCP',
 'ai-agent':'智能体','automation':'自动化','machine-learning':'机器学习','presentation':'演示文稿',
 'developer-tools':'开发工具','design':'设计与交互','audio':'音频与音乐','gis':'地理与空间','education':'学习资源'}
SYNONYMS={'excel':'excel|spreadsheet|xlsx|表格','hpc':'slurm|hpc|高性能计算',
          'spreadsheet':'excel|spreadsheet|xlsx|表格','data-analysis':'data-analysis|data analysis|数据分析|pandas|duckdb',
          'llm-inference':'llm-inference|inference|本地推理','ai-agent':'ai-agent|agents|agent|智能体',
          'machine-learning':'machine-learning|machine learning|机器学习','developer-tools':'developer-tools|developer tools|开发工具',
          'ocr':'ocr|文字识别','pdf':'pdf','latex':'latex|bibtex','mcp':'mcp|model context protocol'}
CLUSTERS={'desktop-agent':r'desktop[- ](?:control|automation|agent)|computer[- ]use|screen[- ]agent|桌面控制',
          'spreadsheets':r'\bexcel\b|spreadsheet|xlsx|表格整理',
          'cluster-scheduler':r'\bslurm\b|集群调度','pdf-ocr':r'\bocr\b|文字识别',
          'model-compression':r'quantization|模型量化','charting':r'plotting|matplotlib|图表绘制'}
EXTRA={'数据分析':'excel|spreadsheet|xlsx|表格|数据清洗','基础设施':'slurm|高性能计算',
       '科研写作':'论文写作','图表与可视化':'图表绘制','智能体':'computer-use'}
COLUMNS={'base':dict(heat=30,innovation=25,maturity=20,learning=15,breadth=10),
         'practice':dict(heat=5,innovation=10,maturity=20,learning=5,fit=35,compat=15,return_on_time=10)}
CHECKS=['maintenance','docs','usability']

def classify(r):
    text=' '.join([r['full_name'],r['description'],*r['topics']])
    domains=tags(text)
    if 'machine-learning' in r['topics'] or 'recommender' in operations(r['description']):
        domains.add('机器学习')
    domains.update(k for k,terms in EXTRA.items() if any(has(text,x) for x in terms.split('|')))
    family=next((key for key,pat in CLUSTERS.items() if re.search(pat,text,re.I)),None)
    if family=='desktop-agent':domains.add('智能体')
    return text,domains,family

def exclusions(date,seen,personal):
    blocked,_=restrictions(date,personal)
    families=set()
    same_week=set()
    history=W.load(W.DATA/'history.json',[])
    for prior in history:
        age=(day(date)-day(prior['date'])).days
        require(age>=0)
        if age<28:blocked.update(x.lower() for x in prior['repos'])
    for rec in recent(date):
        if monday(rec['date'])==monday(date):
            same_week.update(x['repo'].lower() for x in rec['rows'])
            families.update(x['family'] for x in rec['rows'])
        else:blocked.update(x['repo'].lower() for x in rec['rows'])
    require(len(seen)<=15)
    for ref in seen:
        name,sep,family=ref.partition(':')
        require(valid_repo(name) and sep and FAMILY.fullmatch(family),'同周清单格式有误')
        same_week.add(name.lower());families.add(family)
    return blocked,families,same_week

# Only public metadata is classified. Negative claims are not evidence of support.
CAPABILITIES={
    'sheet':r'\b(?:excel|xlsx|spreadsheets?|openpyxl|exceljs)\b|工作簿|工作表|电子表格|多表合并|表格整理',
    'network':r'\b(?:wi-?fi|wireless connectivity|network[- ](?:monitoring|manager|connectivity|quality)|latency monitor)\b|网络连接|网络管理|网络质量|无线网络',
    'merge':r'\b(?:merg(?:e[sd]?|ing)|combin(?:e[sd]?|ing)|concatenate|consolidate|concat)\b|合并|汇总|拼接',
    'formula':r'\bformulas?\b|公式',
    'docker':r'\bdocker\b','slurm':r'\bslurm\b','sql':r'\bsql\b',
    'ocr':r'\bocr\b|文字识别','learn':r'\b(?:tutorials?|courses?|exercises?|lessons?|practice|learn)\b|教程|练习|课程'}
FLAGS = re.I | re.ASCII
NEGATIVE = re.compile(
    r"\b(?:no|not|without|unsupported|cannot|can't|doesn't|loses?|drops?)\b|"
    r"不支持|无法|不能|丢失|不提供|不具备|不包含|不适用", FLAGS)
# Only remove a complete dependency waiver, never "without OCR" or "without cloud OCR".
WAIVER = re.compile(
    r'\b(?:without|no need for|no)\s+(?:(?:a|an|any)\s+)?cloud\s+(?:accounts?|services?)'
    r'(?:\s+(?:required|needed))?(?=$|[.,;!。，；])|'
    r'(?:无需|不需要)(?:注册|使用|依赖)?云(?:端)?(?:账号|账户|服务)(?=$|[.,;!。，；])',
    FLAGS)


def statements(description):
    # Keep contradictory claims out of positive evidence. Avoid splitting e.g. llama.cpp.
    return re.split(r'[。；;!?！？]|\.(?=\s|$)', WAIVER.sub(' ', description.strip()))


def capabilities(description, metadata=''):
    positive, blocked = set(), set()
    for part in statements(description):
        target = blocked if NEGATIVE.search(part) else positive
        target.update(k for k, pattern in CAPABILITIES.items() if re.search(pattern, part, FLAGS))
    # A name or topic cannot override a denial in the description.
    if not NEGATIVE.search(metadata) and not NEGATIVE.search(WAIVER.sub(' ', description)):
        positive.update(k for k, pattern in CAPABILITIES.items() if re.search(pattern, metadata, FLAGS))
    return [key for key in CAPABILITIES if key in positive and key not in blocked]


# These are public description hints for queue order only. A repository name,
# topic or README snippet alone must never establish a specific operation.
OPERATIONS = {
    'recommender': (r'\brecommender[- ]system\b|\brecommendation[- ]engine\b|推荐系统|推荐引擎|协同过滤',),
    'audio-events': (r'\b(?:audio|sound)\b|音频|声音', r'\bevent[- ](?:detection|classification|tagging)\b|事件检测|事件分类|事件标注'),
    'container-logs': (r'\bdocker\b|容器', r'\b(?:logs?|diagnos\w*|troubleshoot\w*)\b|日志|故障排查|诊断'),
    'image-ocr': (r'\bocr\b|文字识别', r'\b(?:invoices?|photos?|images?|documents?|scans?|scanned)\b|发票|图片|图像|扫描件'),
    'video-ocr': (r'\bocr\b|文字识别', r'\b(?:video|subtitles?|captions?)\b|视频|字幕'),
    'memory-saving': (r'\b(?:inference|vram|llms?|gpu memory)\b|推理|显存',
                      r'\b(?:quantiz\w*|quantis\w*|offload\w*)\b|量化|卸载|'
                      r'\b(?:lower|reduc\w*|sav\w*|less)\b.{0,24}\b(?:vram|gpu memory)\b|(?:降低|减少|节省).{0,8}显存'),
    'slide-charts': (r'\b(?:slides?|presentations?|pptx?|powerpoint)\b|演示文稿|幻灯片',
                     r'\b(?:charts?|graphs?)\b|图表',
                     r'\b(?:updat\w*|replac\w*|refresh\w*|edit\w*)\b|修改|替换|更新'),
    'skill-management': (r'\bskills?\b|技能', r'\b(?:manag\w*|organiz\w*|registr\w*|catalog\w*)\b|管理|整理|索引|检索'),
    'wireless-check': (r'\b(?:wi-?fi|wireless)\b|无线网络',
                       r'\b(?:diagnos\w*|monit\w*|troubleshoot\w*|signal|quality)\b|诊断|检测|监测|信号|质量')
}


def operations(description):
    """Never combine an action from one sentence with an object in another."""
    parts = statements(description)
    hints = []
    for key, patterns in OPERATIONS.items():
        if not all(re.search(p, description, FLAGS) for p in patterns[:-1]):
            continue
        supported = False
        for part in parts:
            if NEGATIVE.search(part):
                # Keep a negative scoped to the action, not an unrelated limitation.
                denied = NEGATIVE.split(part, maxsplit=1)[-1]
                if re.search(r'\bunsupported\b|\bnot supported\b|不支持$', part.strip(), FLAGS):
                    denied = part
                if (re.search(patterns[-1], denied, FLAGS) or
                        key == 'skill-management' and re.search(patterns[0], denied, FLAGS)):
                    hints.append('deny-'+key)
                    break
            elif all(re.search(p, part, FLAGS) for p in patterns):
                supported = True
        else:
            if supported:
                hints.append(key)
    return hints


def pool(packets,date,edition,needs,seen,personal,opts,limit=8,session=False,terms=(),snapshot=False,prior=None,documents=None):
    require(edition in COLUMNS and (edition=='practice' or not (needs or personal or session or terms)))
    require(type(limit)==int and 1<=limit<=10)
    require(not session or edition=='practice')
    require(not snapshot or (session and not needs and not terms))
    require(documents is None or (snapshot and isinstance(documents,dict)))
    current=day(date)
    blocked,families,same_week=exclusions(date,seen,personal)
    blocked.update(x.lower() for key in ('exclude_repos','known_repos') for x in opts.get(key,[]))
    if edition=='practice' and not needs and not snapshot:
        return empty(date,session,personal,'无明确需求，不重复生成探索版')
    public,warn,sources=merge(packets,current)
    if B.current() and B.current().sources:
        warn=[w for w in warn if 'Star' in w]+B.warnings()
        if B.current().sources.get('target',{}).get('status') in ('ok','partial'):
            warn.append('活跃检索含已授权公开专题，本次未采集周榜')
    B.count('merged',len(public))
    dropped=Counter(quality_rejected=0,repo_excluded=0,family_excluded=0,unmatched=0)
    options=[]
    for key,r in public.items():
        stars=r['stargazers_count']
        fresh=bool(r['created'] and 0<=(current-day(r['created'])).days<7)
        if not stars or stars<(EMERGING if fresh else REGULAR) or (r['weekly'] is None and not r['pushed']):
            dropped['quality_rejected']+=1
            continue
        if key in blocked:
            dropped['repo_excluded']+=1
            continue
        text,domains,cluster=classify(r)
        exact={TOPICS[t] for t in terms if any(has(text,w) for w in SYNONYMS.get(t,t).split('|'))}
        domains.update(exact)
        match=max((needs.get(d,0) for d in domains),default=0)
        if session:
            caps=capabilities(r['description'], ' '.join([r['full_name'], *r['topics']]))
            if snapshot:
                caps.extend(operations(r['description']))
                r['capabilities']=caps
            for flag,label,domain in (('sheet','表格处理','数据分析'),('network','网络连接','基础设施')):
                if flag in caps and (snapshot or label in needs):
                    match=max(match,needs.get(label,0))
                    domains.add(domain)
        if key in same_week or cluster in families:
            dropped['repo_excluded' if key in same_week else 'family_excluded']+=1
            # Only same-week exclusions, never older history or explicit blocks.
            # These anonymous features cannot be selected or added to the manifest.
            if snapshot and prior is not None:
                prior.append(dict(domains=sorted(domains),capabilities=caps))
            continue
        if edition=='practice' and not snapshot and (not match or (terms and not exact and not
                (domains & (needs.keys()-{TOPICS[t] for t in terms})))):
            dropped['unmatched']+=1
            continue
        heat=min(5,math.log10(1+stars)*.5+math.log10(1+(r['weekly'] or 0))*.75)
        # Only coarse public evidence goes to the editor. Do not expose the query or matched domain.
        r.update(fresh=fresh,domains=sorted(domains),cluster=cluster,heat=round(heat,2),
                 exception='新兴潜力' if stars<REGULAR else None)
        options.append((match*4+heat+bool(r['pushed'])+(2 if exact else 0),key,r))
    # Avoid letting a single trend fill the whole review queue before editorial scoring.
    options.sort(key=lambda x:(-x[0],x[1]))
    queue=[];count=Counter()
    if snapshot:
        # Freeze all eligible rows before any private ranking. Avoid a popularity cutoff.
        queue=[v[2] for v in options]
        options.clear()
    while options and len(queue)<(12 if edition=='practice' else 24):
        def priority(row):
            score,key,r=row
            family=r['cluster'] or next(iter(r['domains']),key)
            return (-score+count[family]*2,key)
        chosen=min(options,key=priority);options.remove(chosen)
        r=chosen[2];count[r['cluster'] or next(iter(r['domains']),chosen[1])]+=1
        queue.append(r)
    for key,n in dropped.items():B.count(key,n)
    B.count('queue_overflow',len(options))
    if not queue and not snapshot:return empty(date,session,personal,'没有满足需求或去重条件的新项目',edition,warn)
    plan=dict(date=date,issue=monday(date),edition=edition,personal=personal,session=session,
              limit=limit,sources=sources,warnings=warn,items=queue,avoid=sorted(families),
              edit=dict(lead='',reviews={},entries={},tasks=[]))
    # Normalize integral heat before hashing in both editions. JS turns 2.0 into 2.
    for row in queue:
        if int(row['heat'])==row['heat']:row['heat']=int(row['heat'])
    if snapshot:
        if documents is not None:
            plan['evidence_required']=True
            for row in queue:
                doc=documents.get(row['full_name'])
                if doc:row['document']=doc
        plan['manifest']=[W.digest(row) for row in queue]
    plan['source_id']=W.seal(plan)
    return plan

def empty(date,session,personal,reason,edition='practice',warnings=()):
    return dict(date=date,issue=monday(date),session=session,personal=personal,edition=edition,
                items=[],reason=reason,warnings=list(warnings))

def evaluate(plan):
    W.verify_draft(plan)
    kind=plan['edition'];reviews=plan['edit']['reviews']
    require(isinstance(reviews,dict) and reviews.keys()<={r['full_name'] for r in plan['items']})
    columns=COLUMNS[kind]
    result=[]
    missing=0
    for r in plan['items']:
        name=r['full_name']
        if name not in reviews:continue
        v=reviews[name]
        if not all(v.get(k) in ('ok','limited') for k in CHECKS) or v.get('verified') is not True:
            missing+=1
            continue
        if plan.get('evidence_required'):
            from evidence import decision
            outcome=decision(r,v,plan['date'])
            if outcome!='ok':
                missing+=int(outcome=='missing')
                continue
        if r['exception'] and (v['docs']!='ok' or v['usability']!='ok'):continue
        family=v['family']
        require(FAMILY.fullmatch(family) and (not r['cluster'] or family==r['cluster']),'功能族应合并')
        domains=set(r['domains'] or ['其他'])
        if kind=='practice' and 'recommender' in operations(r['description']):
            domains.add('机器学习')
        require(v['domain'] in domains,'分类与候选不符')
        if family in plan['avoid']:continue
        rates=v['rates']
        require(set(rates)==columns.keys()-{'heat'} and all(type(n)==int and 0<=n<=5 for n in rates.values()))
        if kind=='practice' and (rates['fit']<4 or rates['compat']<2):continue
        if rates['maturity']<2:continue
        score=round(sum(w*({**rates,'heat':r['heat']}[k])/5 for k,w in columns.items()),2)
        if score<60:continue
        result.append(dict(name=name,family=family,domain=v['domain'],score=score,
                           agent='智能体' in r['domains'],featured=r['stargazers_count']>=FEATURED,
                           low=bool(r['exception'])))
    B.count('pending',len(plan['items'])-len(reviews))
    B.count('evidence_missing',missing)
    B.count('review_rejected',len(reviews)-missing-len(result))
    B.count('review_passed',len(result))
    return result

def choose(plan):
    practice=plan['edition']=='practice'
    options=evaluate(plan)
    adjust=restrictions(plan['date'],True)[1] if plan['personal'] else {}
    def value(r):return r['score']+adjust.get(r['family'],0)
    options.sort(key=lambda r:(-value(r),r['name'].lower()))
    maximum=min(4 if practice else 10,plan['limit'])
    main=[];gems=[];watch=[];domains=Counter();families=set();agents=0
    # First reserve breadth, then allow exceptional evidence to override soft ceilings only.
    remaining=[]
    for r in options:
        if r['score']<70 or value(r)<70:
            watch.append(r);continue
        if r['family'] in families:continue
        families.add(r['family'])
        remaining.append(r)
    eligible=len(remaining)
    low=0
    while remaining:
        def priority(x):
            bonus=0 if practice else 10*(domains[x['domain']]==0)
            return (not practice and x['score']<90,-value(x)-bonus,x['name'].lower())
        r=min(remaining,key=priority);remaining.remove(r)
        if r['low'] and low>=LOW_LIMIT:continue
        reason=''
        if not practice:
            if domains[r['domain']]>=2:
                reason='正文已有两项未分类项目，已达常规上限' if r['domain']=='其他' else '同领域已有两项'
            if r['agent'] and agents>=max(1,int(min(8,maximum)*.4)):reason='智能体方向集中'
            if len(main)>=8:reason='超过常规篇幅'
        exception=bool(reason and r['score']>=90 and len(main)<maximum)
        if len(main)>=maximum or (reason and not exception):
            if not practice and len(gems)<min(5,plan.get('gems',5)) and r['score']>=75 and not r['low']:
                gems.append(dict(r,reason=reason or '正文篇幅限制'))
            else:watch.append(r)
            continue
        r['override']=reason if exception else ''
        main.append(r)
        low+=int(r['low']);domains[r['domain']]+=1;agents+=int(r['agent'])
    front=[] if practice else [r for r in main if r['featured']][:3]
    def group(rows,letter):return [dict(r,id=f'{letter}{i:02d}') for i,r in enumerate(rows,1)]
    rows=group(main,'P') if practice else group(front,'A')+group([r for r in main if r not in front],'B')+group(gems,'C')
    B.count('chosen',len(rows))
    checked=sum(n in plan['edit']['reviews'] for n in (r['full_name'] for r in plan['items']))
    reason='selected' if rows else 'no-candidates' if not plan['items'] else (
        'review-pending' if checked<len(plan['items']) else 'no-qualified')
    return dict(rows=rows,reason=reason,counts=dict(candidates=len(plan['items']),reviewed=checked,
                eligible=eligible,selected=len(rows)),
                watch=[r['name'] for r in watch if r['family'] not in {x['family'] for x in rows}][:20],domains=len(domains),
                concentration=bool(agents and agents>len(main)*.4))
