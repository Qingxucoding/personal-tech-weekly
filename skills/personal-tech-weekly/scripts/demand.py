"""Opt-in public search. Only finite topic codes cross the local boundary."""
import json
import re
from datetime import date
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from urllib.error import HTTPError
from http.client import HTTPException
from urllib.error import URLError
from ssl import SSLError
from socket import gaierror
from evidence import NoRedirect
import practice_card
from math import log10
from edition_rank import COLUMNS
from edition_store import FAMILY, require, monday, valid_repo, valid_rows
from report import annotate, plain, CHECKS
from illustrations import block

QUERIES = {
    'sheet': ('excel', 'spreadsheet data cleaning', 'xlsx automation'),
    'clean': ('data cleaning', 'spreadsheet clean'),
    'merge': ('excel merge', 'xlsx merge'),
    'formula': ('excel formula',),
    'install': ('agent skills installer', 'skills cli codex', 'agent skills manager'),
    'manage': ('agent skills sync', 'skills manager codex'),
    'skills': ('agent skills manager', 'agent skills validator'),
    'memory': ('llm quantization',), 'audio': ('audio event detection',),
    'ocr': ('image ocr',), 'logs': ('docker logs viewer',),
    'ranking': ('recommender system',), 'slides': ('pptx charts',), 'sql': ('sql tutorial',),
}


def codes(topics):
    if not isinstance(topics, (list, tuple)) or not 1 <= len(topics) <= 4 or not all(
            type(k) is str and k in QUERIES for k in topics):
        raise ValueError('unsupported topic')
    return list(dict.fromkeys(topics))


def resolve(*, direct=(), history=None):
    """Accept only host-supplied codes. Never substitute topic titles for missing evidence."""
    explicit=codes(direct) if direct else []
    matched=[]
    if history is not None:
        require(history.get('status') in ('no-signal','matched'))
        for signal in history['signals']:
            require(set(signal)=={'coverage','codes'} and signal['coverage'] in ('complete','partial','none'))
            if signal['codes']:
                require(signal['coverage']!='none')
                matched.extend(codes(signal['codes']))
        require(bool(matched)==(history['status']=='matched'))
    if not matched and not explicit:
        return {'status':'no-signal'}
    keys=codes(list(dict.fromkeys(explicit+matched)))
    origin='mixed' if matched and explicit else 'history' if matched else 'direct'
    return {'status':'ready','topics':keys,'origin':origin,
            'direct':explicit,'history':list(dict.fromkeys(matched)),
            'partial':bool(matched and any(s['coverage']!='complete' for s in history['signals']))}


def fetch(url):
    req = Request(url, headers={'User-Agent':'Personal-Tech-Weekly','Accept':'application/vnd.github+json'})
    with build_opener(NoRedirect()).open(req, timeout=12) as r:
        raw = r.read(1048577)
        if len(raw)>1048576 or r.geturl()!=url or r.status!=200:
            raise ValueError('response')
        return json.loads(raw)


def search(topics, *, consent=False, get=fetch):
    if consent is not True:
        raise PermissionError('search disabled')
    keys=codes(topics)
    pool,errors={},[]
    count=0
    for index in range(3):
        for key in keys:
            if index>=len(QUERIES[key]) or count>=8:
                continue
            query=QUERIES[key][index]+' stars:>=300 archived:false fork:false'
            url='https://api.github.com/search/repositories?'+urlencode(
                dict(q=query,sort='stars',order='desc',per_page=30))
            count+=1
            try:
                page=get(url)
                if not isinstance(page,dict) or not isinstance(page.get('items'),list):
                    raise ValueError('response')
                if page.get('incomplete_results'):
                    errors.append('incomplete')
                for x in page['items'][:30]:
                    if not isinstance(x,dict):
                        continue
                    name=x.get('full_name')
                    if not usable(x):
                        continue
                    item=pool.setdefault(name.lower(),dict(repo=name,stars=x['stargazers_count'],
                        description=str(x.get('description') or '')[:300],topics=[]))
                    if key not in item['topics']:
                        item['topics'].append(key)
            except HTTPError as e:
                errors.append(str(e.code))
                if e.code in (401,403,407,429):
                    return dict(items=list(pool.values()),requests=count,errors=errors)
            except (ValueError,OSError,HTTPException) as err:
                reason=err.reason if isinstance(err,URLError) else err
                status=('tls' if isinstance(reason,SSLError) else 'dns' if isinstance(reason,gaierror)
                        else 'timeout' if isinstance(reason,TimeoutError)
                        else 'proxy' if 'tunnel connection failed' in str(reason).lower()
                        else 'invalid' if isinstance(reason,ValueError) else 'unavailable')
                errors.append(status)
                if status!='invalid':
                    return dict(items=list(pool.values()),requests=count,errors=errors)
    return dict(items=list(pool.values()),requests=count,errors=errors)


def usable(x):
    n=x.get('full_name')
    return (isinstance(n,str) and valid_repo(n) and x.get('html_url')=='https://github.com/'+n
            and x.get('archived') is False and x.get('fork') is False and x.get('private') is False
            and type(x.get('stargazers_count')) is int and x['stargazers_count']>=300)

def shortlist(pool, *, seen):
    """Reduce work before editorial review. Explicitly supplied public additions are allowed."""
    excluded={name.lower() for name,_ in seen}
    return [x for x in pool['items'] if x['repo'].lower() not in excluded and x['stars']>=1000]


def preview(*, plan, pool, reviews, seen, checked, issue, lead, additions=()):
    """Reviewed supplemental repositories must be explicit, public and independently checked."""
    require(plan['status']=='ready' and plan['origin'] in ('direct','mixed','history'))
    if not pool['items'] and pool['errors']:
        return dict(status='collection-failed',count=0)
    if not pool['items'] and not additions:
        return dict(status='no-candidates',count=0)
    allowed={x['repo'].lower():x['stars'] for x in shortlist(pool,seen=seen)}
    for x in additions:
        require(usable(x))
        allowed.setdefault(x['full_name'].lower(),x['stargazers_count'])
    for r in reviews:
        require(allowed.get(r['full_name'].lower())==r['stargazers_count'])
    return render(plan['topics'],reviews,seen=seen,checked=checked,issue=issue,lead=lead,
                  origin=plan['origin'],incomplete=bool(pool['errors']),plan=plan)


def select(topics, reviews, *, seen, checked):
    """Rank only editorial decisions tied to verified public repositories and capabilities.
    seen is the published issue plus all applicable local exclusions, including gems.
    """
    keys=codes(topics)
    today=date.fromisoformat(checked)
    names=set()
    families=set()
    require(isinstance(seen,list) and len(seen)<=500)
    for n,f in seen:
        require(valid_repo(n) and FAMILY.fullmatch(f))
        names.add(n.lower())
        families.add(f)
    candidates={k:[] for k in keys}
    weights=COLUMNS['practice']
    for x in reviews:
        if not usable(x) or x['stargazers_count']<1000 or x.get('verified') is not True:
            continue
        k=x['topic']
        if k not in candidates or x['full_name'].lower() in names or x['family'] in families:
            continue
        require(FAMILY.fullmatch(x['family']) and re.fullmatch('[a-f0-9]{40}',x['commit']))
        require(x['checked']==checked and date.fromisoformat(x['pushed_at'][:10])<=today)
        require(isinstance(x['lines'],list) and len(x['lines'])==2 and
                all(type(i) is int and i>0 for i in x['lines']) and x['lines'][1]>=x['lines'][0])
        verified=x.get('verified_topics')
        if not isinstance(verified,list) or k not in verified or not all(x.get('review',{}).get(key)=='ok' for key in CHECKS):
            continue
        require(x['license_path'] in ('LICENSE','LICENSE.txt','LICENSE.md'))
        ratings=x['rates']
        require(ratings.keys()==weights.keys()-{'heat'} and
                all(type(v) is int and 0<=v<=5 for v in ratings.values()))
        if ratings['fit']<4 or min(ratings['compat'],ratings['maturity'])<2:
            continue
        values=dict(ratings,heat=min(5,log10(1+x['stargazers_count'])*.5))
        score=round(sum(w*values[key]/5 for key,w in weights.items()),2)
        if score>=70:
            candidates[k].append(dict(x,score=score))
    for queue in candidates.values():
        queue.sort(key=lambda r:(-r['score'],r['full_name'].lower()))
    chosen=[]
    while len(chosen)<8:
        before=len(chosen)
        for queue in candidates.values():
            while queue and len(chosen)<8:
                item=queue.pop(0)
                name=item['full_name'].lower()
                family=item['family']
                if name not in names and family not in families:
                    chosen.append(item)
                    names.add(name)
                    families.add(family)
                    break
        if len(chosen)==before:
            break
    return chosen


def render(topics,reviews,*,seen,checked,lead,issue,origin,incomplete=False,plan=None):
    require(monday(issue)==issue and monday(checked)==issue)
    sources={'direct':'本期选题来自读者明确指定的方向。','history':'根据授权会话中识别出的任务选题。',
             'mixed':'结合授权会话和读者补充的方向选题。','demo':'合成任务演示，不能用于验收真实会话。'}
    require(origin in sources)
    rows=select(topics,reviews,seen=seen,checked=checked)
    if not rows:
        return {'status':'no-qualified','count':0}
    if plan is not None:
        # A matching topic supplied explicitly needs no attribution to private history.
        used={r['topic'] for r in rows}
        direct=used.intersection(plan['direct'])
        history=used.intersection(plan['history'])-direct
        require(used==direct|history)
        origin='mixed' if direct and history else 'history' if history else 'direct'
    lines=['# GitHub 科技周报 · 实践版｜'+issue,'',sources[origin],'',plain(lead,240),'',
           f'核查于 {checked} · 入选 {len(rows)} 项 · 星数为累计值，未取得周增。依据项目文档，未安装实测。','']
    if incomplete:
        lines+=['> 部分检索未完成。以下只列已核查的项目，可能遗漏其他合适工具。','']
    if plan and plan['partial'] and origin in ('history','mixed'):
        lines+=['> 会话材料不完整，推荐只覆盖本次能确认的需求。','']
    index=[]
    for i,r in enumerate(rows,1):
        n=r['full_name']
        pos=f'P{i:02}'
        index.append(dict(id=pos,repo=n,family=r['family']))
        a,b=r['lines']
        ref=r['html_url']+'/blob/'+r['commit']+'/README.md'
        lines+=[f"### {pos}｜{plain(r['title'],60)}",'',
                f"[{n}]({r['html_url']}) · ⭐ {r['stargazers_count']:,} · {plain(r['license'],40)} · 最近推送 {r['pushed_at'][:10]}",'']
        article=annotate({'exception':False},r,pos,practice=True)
        image=r.get('image')
        figure=block(n,image) if isinstance(image,dict) and image.get('commit')==r['commit'] else []
        lines+=article[:2]+figure+article[2:]
        lines+=['**环境与成本**：'+plain(r['cost']),'','**最小实践**：'+plain(r['try']),'',
                '**安装建议**：'+plain(r['priority']),'',
                f"[项目文档]({ref}#L{a}-L{b}) · [许可原文]({r['html_url']}/blob/{r['commit']}/{r['license_path']})",'']
    valid_rows(index,'practice')
    return dict(status='preview',count=len(rows),markdown='\n'.join(lines),
                origin=origin,ref=dict(date=checked,rows=index))


def card(packet, *, issue, code, repo, action, today, facts=None):
    """Bind an in-memory preview to its original, visible article. Never read an archive."""
    require(packet.get('status')=='preview' and action in ('expand','assess','test'))
    ref=packet['ref']
    require(monday(ref['date'])==issue and packet['markdown'].splitlines()[0].endswith('｜'+issue))
    valid_rows(ref['rows'],'practice')
    require(any(x['id']==code and x['repo']==repo for x in ref['rows']))
    require(practice_card.original(packet['markdown'],code,repo))
    def resolve(*_):
        return dict(**ref,edition='practice'),packet['markdown']
    return practice_card.build(dict(issue=issue,id=code,repo=repo,action=action,
        source='visible',ref=ref,facts=facts),today,resolve)

