"""Local ranking only. Public results enter here. No network, file or chat access."""
import math
import re
from datetime import date, datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit, parse_qs

CN = timezone(timedelta(hours=8))
FEATURED, REGULAR, TRENDING, EMERGING, LOW_LIMIT = 3000, 1000, 5000, 300, 2
REPO = re.compile(r'[a-zA-Z0-9][\w-]*/[a-zA-Z0-9_.-]+', re.ASCII)
BUCKETS = dict(项目实践=3, 长期兴趣=2, 周榜热门=2, 技能与协议=1, 新兴项目=1, 跨领域探索=1)
DOMAINS = {
    '图表与可视化':'可视化|绘图|图表|流程图|visualization|plotting|matplotlib|charts|diagram|dataviz|tikz',
    '文档理解':'文档理解|文档解析|多模态|文字识别|ocr|pdf|document-ai|multimodal',
    '推理与部署':'本地模型|模型部署|本地推理|量化|显存|推理加速|inference|quantization|vram|llama.cpp|gguf',
    '科研写作':'论文|学术|文献|科研写作|latex|bibliography|arxiv|bibtex|citation',
    '智能体':'智能体|agent|agents|agentic|codex',
    'Skills 与 MCP':'技能|skill|skills|mcp|model context protocol',
    '数据分析':'数据分析|数据处理|统计分析|analytics|pandas|polars|duckdb|sql|data analysis',
    '自动化':'自动化|自动处理|workflow|automation|automate|playwright',
    '基础设施':'集群|运维|容器|服务器|部署服务|docker|kubernetes|server|devops|monitoring|hpc',
    '机器学习':'机器学习|深度学习|神经网络|训练模型|pytorch|deep learning|machine learning|tensorflow',
    '演示文稿':'幻灯片|演示文稿|ppt|pptx|slides|presentation',
    '开发工具':'开发工具|命令行|调试|编辑器|debugger|cli|terminal|editor|developer tools',
    '设计与交互':'交互设计|界面|原型设计|design|frontend|ui|ux|figma',
    '音频与音乐':'音频|音乐|语音|audio|music|speech',
    '地理与空间':'地理|空间数据|地图|mapping|gis|geospatial',
    '学习资源':'教程|课程|学习资源|tutorial|education|course',
}

def has(text,word):
    if not word.strip(): return False
    term=re.escape(word.casefold().strip())
    return (word.casefold().strip() in text.casefold() if not word.isascii() else
            re.search(r'(?<![a-z0-9])'+term+r'(?![a-z0-9])',text.casefold()) is not None)

def tags(text):
    return {k for k,v in DOMAINS.items() if k in text or any(has(text,w) for w in v.split('|'))}

def number(n):
    return n if type(n) is int and n>=0 else None

def day(s):
    if not isinstance(s,str) or date.fromisoformat(s).isoformat()!=s: raise ValueError('日期格式应为 YYYY-MM-DD')
    return date.fromisoformat(s)

def at(s):
    value=datetime.fromisoformat(s.replace('Z','+00:00'))
    if not value.tzinfo: raise ValueError('时间缺少时区')
    return value.astimezone(CN).date()

def server_day(s):
    value=parsedate_to_datetime(s)
    if not value.tzinfo: raise ValueError('服务器时间不明确')
    return value.astimezone(CN).date()

def source_ok(kind, packet, issue):
    if not isinstance(packet,dict): return False
    try:
        if server_day(packet['server_date'])!=issue: return False
        u=urlsplit(packet['source'])
        if u.scheme!='https' or u.fragment: return False
        if kind=='weekly':
            return (u.netloc=='github.com' and u.path=='/trending' and
                    u.query=='since=weekly' and packet.get('since')=='weekly' and
                    at(packet['fetched_at'])==issue and isinstance(packet.get('repos'),list))
        field,days=('created',6) if kind=='new' else ('pushed',29)
        term=f'{field}:{issue-timedelta(days=days)}..{issue}'
        return (u.netloc=='api.github.com' and u.path=='/search/repositories' and
                term in parse_qs(u.query)['q'][0].split() and isinstance(packet.get('items'),list))
    except (ValueError,TypeError,OverflowError,AttributeError,KeyError,IndexError):
        return False

def merge(inputs,issue):
    pool={}; veto=set(); warnings=[]; sources=[]
    conflicting_growth=set()
    for kind in ('weekly','new','active'):
        p=inputs.get(kind)
        if not source_ok(kind,p,issue):
            warnings.append({'weekly':'周榜','new':'新建检索','active':'活跃检索'}[kind]+'未取得同日有效数据')
            continue
        weekly=kind=='weekly'
        rows=p['repos' if weekly else 'items']
        if not rows:
            warnings.append({'weekly':'周榜','new':'新建检索','active':'活跃检索'}[kind]+'返回空列表')
            continue
        sources.append(kind)
        if p.get('incomplete'): warnings.append('GitHub 检索只返回部分结果')
        for item in rows:
            if not isinstance(item,dict): continue
            name=item.get('name' if weekly else 'full_name','')
            if not isinstance(name,str) or not REPO.fullmatch(name) or name.split('/')[-1] in ('.','..'): continue
            key=name.casefold()
            if item.get('url' if weekly else 'html_url')!='https://github.com/'+name: continue
            if item.get('archived') or item.get('fork'):
                veto.add(key); continue
            if not weekly:
                try:
                    pushed=at(item['pushed_at']);created=at(item['created_at'])
                    if pushed>issue or created>issue or created>pushed or (issue-pushed).days>90:
                        veto.add(key);continue
                    if (kind=='active' and (issue-pushed).days>=30) or (kind=='new' and (issue-created).days>=7):continue
                except (KeyError,ValueError,TypeError,AttributeError,OverflowError): continue
            desc=item.get('desc' if weekly else 'description')
            if not isinstance(desc,str) or not desc.strip(): continue
            r=pool.setdefault(key,dict(full_name=name,language='',topics=[],stargazers_count=None,
                weekly=None,created=None,pushed=None,sources=[],description=''))
            if kind not in r['sources']: r['sources'].append(kind)
            r['description']=' '.join(desc.split())[:420]
            lang=item.get('lang' if weekly else 'language')
            if isinstance(lang,str) and lang: r['language']=lang[:40]
            stars=number(item.get('stars' if weekly else 'stargazers_count'))
            if stars is not None:r['stargazers_count']=stars
            if weekly:
                growth=number(item.get('today_stars'))
                if (growth is not None and r['weekly'] is not None and growth!=r['weekly']
                        or growth is not None and stars is not None and growth>stars):
                    conflicting_growth.add(key)
                if growth is not None:r['weekly']=growth
            else:
                r['created']=str(created)
                r['pushed']=str(pushed)
                topics=item.get('topics')
                if isinstance(topics,list):
                    r['topics']=sorted({t for t in topics if isinstance(t,str) and re.fullmatch('[a-z0-9-]{1,50}',t)})[:25]
    for key in veto:pool.pop(key,None)
    for key,r in pool.items():
        if key in conflicting_growth or (r['weekly'] is not None and r['stargazers_count'] is not None and r['weekly']>r['stargazers_count']):
            r['weekly']=None
            warnings.append('个别仓库的 Star 数据冲突，未展示其增量')
    if not pool:raise ValueError('无可核实的候选项目：检查日期或来源，不生成周报。')
    return pool,list(dict.fromkeys(warnings)),sources

def signals(archive,issue):
    demand={};interests=[]
    def age(x):
        d=(issue-datetime.fromtimestamp(x['confirmedAt']/1000,CN).date()).days
        if d<0:raise ValueError('发现未来确认记录，请核准时间')
        return d
    for card in archive.get('projects',[]):
        # A historical accomplishment is not a current problem.
        status=card['status']
        if status not in ('blocked','active','planned','exploring'):continue
        if card['evidence'] in ('reported','conflict'):continue
        n=age(card)
        if n>=56:continue
        weight={'blocked':5,'active':4,'planned':2,'exploring':1}[status]*(0.5**(n/14))
        focus=tags(' '.join(card['pending']))
        other=tags(card['name']+' '+card['summary'])
        for domain in focus|other:
            v=weight*(1 if domain in focus or not focus else .35)
            demand[domain]=max(demand.get(domain,0),v)
    for entry in archive.get('interests',[]):
        if age(entry)>=0:interests.append((entry['topic'],entry['weight']))
    return demand,interests

def rank(inputs,issue,archive=None,history=(),settings=None,*,personal=True,temporary=None):
    issue=day(issue);settings=(settings or {}) if personal else {}
    pool,warnings,sources=merge(inputs,issue)
    demand,interests=signals(archive or {},issue) if personal else ({},[])
    confirmed=demand.copy()
    for domain,weight in (temporary or {}).items():
        if domain not in DOMAINS or type(weight)!=int or weight not in (2,4):
            raise ValueError('本期信号无效')
        demand[domain]=max(demand.get(domain,0),weight)
    if personal:
        interests=list({**dict(interests),**settings.get('interests',{})}.items())
    installed={k.lower() for k in settings.get('known_repos',[])}
    excluded={k.lower() for k in settings.get('exclude_repos',[])}
    updates={k.lower() for k in settings.get('verified_updates',{}).get(str(issue),[])}
    recent=set();votes={}
    for rec in history:
        diff=(issue-day(rec['date'])).days
        if diff<0: raise ValueError('推荐历史晚于期次，停止回填')
        if diff<28: recent.update(n.casefold() for n in rec['repos'])
        if not personal or not diff:continue
        for kind,sign in [('liked',1),('disliked',-1)]:
            for name in rec.get('feedback',{}).get(kind,[]):
                meta=rec.get('meta',{}).get(name,{})
                for k in [*('topic:'+x for x in meta.get('topics',[])),'lang:'+str(meta.get('language') or '')]:
                    if k!='lang:':votes[k]=votes.get(k,0)+sign*(.5**(diff/84))
    candidates=[]
    for key,r in pool.items():
        if key in excluded or (key in recent|installed and key not in updates):continue
        text=' '.join([key,r['description'],r['language'],*r['topics']])
        domains=tags(text)
        overlap=sorted(domains&demand.keys(),key=lambda d:(-demand[d],d))
        cur=demand[overlap[0]] if overlap else 0
        explicit=sum(w for word,w in interests if has(text,word) or domains.intersection(tags(word)))
        feedback=sum(votes.get('topic:'+v,0) for v in r['topics'])
        language_bias=min(1,max(-1,votes.get('lang:'+r['language'],0)*.35))
        affinity=explicit+min(3,max(-3,feedback))
        fresh=bool(r['created'] and 0<=(issue-day(r['created'])).days<7)
        stars=r['stargazers_count']
        if not stars:continue
        # Only a recent, confirmed active/blocking need can qualify an older niche tool.
        eligible=[d for d in overlap if confirmed.get(d,0)>=3]
        niche=not fresh and bool(eligible) and affinity>=0 and bool(r['pushed'])
        if stars<REGULAR and not (fresh and stars>=EMERGING or niche):continue
        activity=.5**((issue-day(r['pushed'])).days/14) if r['pushed'] else 0
        heat=math.log10(1+(r['weekly'] or 0))+.25*math.log10(1+stars)+activity
        lane={'项目实践':cur>=.5,'长期兴趣':affinity>0,'周榜热门':stars>=TRENDING and r['weekly'] is not None,
              '技能与协议':'Skills 与 MCP' in domains,
              '新兴项目':fresh and stars>=EMERGING,
              '跨领域探索':not overlap and not affinity and bool(domains)}
        if stars<REGULAR:
            only='新兴项目' if fresh else '项目实践'
            lane={k:k==only for k in lane}
            if not fresh:
                overlap=sorted(eligible,key=lambda d:(-confirmed[d],d))
                cur=confirmed[overlap[0]]
        r.update(domains=sorted(domains),focus=overlap[0] if overlap else None,
                 major=key in updates and key in recent|installed,
                 exception=('新兴潜力' if fresh else '需求特例') if stars<REGULAR else None)
        candidates.append((r,lane,cur,affinity,heat+language_bias+(1 if fresh else 0)))
    picks=[];seen_domains=set();owner_counts={}
    def choose(bucket):
        def score(row):
            r,lane,cur,aff,heat=row
            variety=len(set(r['domains'])-seen_domains)>0
            penalty=owner_counts.get(r['full_name'].split('/')[0].lower(),0)*3
            val=cur*4+aff*3+heat+variety-penalty
            if bucket=='周榜热门':val=r['weekly']*(.25 if aff<0 else 1)
            elif bucket=='跨领域探索':val=heat+variety*10-penalty
            elif bucket=='项目实践':val+=cur*4
            elif bucket=='长期兴趣':val+=aff*4
            return (-val,r['full_name'].lower())
        low=sum(bool(r['exception']) for r in picks)
        available=[x for x in candidates if x[1][bucket]
                   and (not x[0]['exception'] or low<LOW_LIMIT)
                   and (bucket!='跨领域探索' or set(x[0]['domains'])-seen_domains)]
        if not available:return False
        row=min(available,key=score);candidates.remove(row)
        r=row[0];owner=r['full_name'].split('/')[0].lower()
        owner_counts[owner]=owner_counts.get(owner,0)+1
        seen_domains.update(r['domains'])
        r['bucket']=bucket
        picks.append(r);return True
    for lane,n in BUCKETS.items():
        for _ in range(n):
            if not choose(lane):break
    if not picks:raise ValueError('没有通过筛选的新项目，不强行凑数。')
    # Editorial priority is separate from topical quotas. Never promote by position alone.
    front=[r for r in picks if r['stargazers_count']>=FEATURED][:3]
    for r in picks:r['featured']=r in front
    picks=front+[r for r in picks if not r['featured']]
    return dict(date=str(issue),sources=sources,warnings=warnings,items=picks)
