"""Render reviewed annotations, not raw repository descriptions or project notes."""
import re
from ranking import (day, REPO, BUCKETS, number, DOMAINS, FEATURED, REGULAR,
                     TRENDING, EMERGING, LOW_LIMIT)

SOURCES={'weekly':'GitHub Trending 周榜','new':'GitHub 新建检索','active':'GitHub 活跃检索',
         'catalog':'GitHub 固定分类样本（仓库元数据与 README）'}

FIELDS=('use','features','difference','scene','why','caveat')
CHECKS=('maintenance','docs','usability')

def template(r):
    return {'title':'',**dict.fromkeys(FIELDS,''),'review':dict.fromkeys(CHECKS,''),
            **({'exception_reason':''} if r['exception'] else {})}

def plain(s,limit=120):
    if not isinstance(s,str) or not 1<=len(s.strip())<=limit or re.search(
        r'[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069<>]|https?://|[A-Za-z]:[\\/]',s,re.I):
        raise ValueError('编注须为简短纯文本')
    return re.sub(r'([\\\[\]!*\x60|_#])',r'\\\1',s.strip())

def selected(plan):
    day(plan['date'])
    if not 1<=len(plan['items'])<=10:raise ValueError('清单长度无效')
    rows={}
    for r in plan['items']:
        name=r['full_name']
        if (not REPO.fullmatch(name) or name.split('/')[1] in ('.','..')
                or name.lower() in rows or r['bucket'] not in BUCKETS
                or not r['sources'] or not set(r['sources'])<=set(plan['sources'])<=SOURCES.keys()):
            raise ValueError('请核对仓库名称和来源')
        for k in ('weekly','stargazers_count'):
            if r[k] is not None and number(r[k]) is None:raise ValueError('Star 数值有误')
        if r['weekly'] is not None and 'weekly' not in r['sources']:raise ValueError('周增需源自周榜')
        if r['focus'] is not None and r['focus'] not in DOMAINS:raise ValueError('领域无效')
        if r['created'] and day(r['created'])>day(plan['date']):raise ValueError('创建日期异常')
        rows[name.lower()]=r
    ids=plan['edit']['order']
    if not ids or len(set(n.lower() for n in ids))!=len(ids):raise ValueError('交付顺序无效')
    items=[rows[n.lower()] for n in ids]
    regular=False;low=0
    for i,r in enumerate(items,1):
        stars=r['stargazers_count']
        if not stars or type(r.get('featured')) is not bool:
            raise ValueError('请使用新版候选和有效的累计 Star 数')
        if r['featured']:
            if regular or i>3 or stars<FEATURED:raise ValueError('重点推荐必须排在前面且满足星数门槛')
        else:regular=True
        fresh=r['created'] and 0<=(day(plan['date'])-day(r['created'])).days<7
        if r['bucket']=='周榜热门' and (stars<TRENDING or r['weekly'] is None):
            raise ValueError('周榜热门必须达到 5000 Star 且有周增数据')
        if r['bucket']=='新兴项目' and (not fresh or stars<EMERGING):
            raise ValueError('新兴项目必须为近期创建且达到 300 Star')
        if stars<REGULAR:
            low+=1
            if low>LOW_LIMIT:raise ValueError('每期最多两个低星例外')
            new=r['bucket']=='新兴项目' and r['exception']=='新兴潜力'
            niche=(plan.get('personal') is True and r['focus'] and not fresh and r.get('pushed')
                   and r['bucket']=='项目实践' and r['exception']=='需求特例')
            if not (new or niche):raise ValueError('低星项目缺少适用的例外资格')
        elif r.get('exception'):raise ValueError('常规项目误标例外')
    return items

def annotate(r,note,index,*,practice=False):
    def fail(message):
        raise ValueError(f'请检查第 {index} 项：{message}')
    review=note.get('review',{})
    if any(review.get(k) not in ('ok','limited') for k in CHECKS):
        fail('请先核对维护、文档和可用性，无法核实则移除')
    if r['exception'] and any(review[k]!='ok' for k in ('docs','usability')):
        fail('低星项目需要可核实的文档和可用示例')
    flags=[label for k,label in zip(CHECKS,('维护','文档','可用性')) if review[k]=='limited']
    if any(not isinstance(note.get(k),str) or not note[k].strip() for k in FIELDS):
        fail('缺少用途、功能、特色、场景、理由或限制')
    count=sum(len(''.join(note[k].split())) for k in FIELDS)
    lo,hi=(350,500) if practice else ((250,600) if r['featured'] else (120,320))
    if not lo<=count<=hi:fail(f'介绍共 {count} 字，要求 {lo}–{hi} 字')
    use,features,difference,scene,why,caveat=(plain(note[k],160) for k in FIELDS)
    lines=[use+features,'','**有何不同**：'+difference,'',
           '**应用场景**：'+scene+why,'','**使用前注意**：'+caveat,'']
    if flags:lines+=['**核查提示**：'+'、'.join(flags)+'有局限，见上方使用说明。','']
    if r['exception']:
        reason=note.get('exception_reason','')
        if not isinstance(reason,str) or len(''.join(reason.split()))<12:fail('需单独解释低星入选原因')
        lines+=['**低星入选理由**：'+plain(reason),'']
    return lines

def render(plan, demo=False):
    edit=plan['edit']; items=selected(plan)
    out=['# 技术周报｜'+plan['date'],'']
    if demo:out+=['> 离线演示：以下仓库、数字和场景均为虚构，不代表实际项目或本周趋势。','']
    out += [plain(edit['lead'],180),'', '**本期选题**：'+plain(edit['direction'],150),'']
    if plan['warnings']:out += ['> 数据限制：'+'；'.join(plain(s) for s in plan['warnings']),'']
    if demo:out+=['正式版中每个仓库名均可点击进入 GitHub；本页不链接虚构仓库。','']
    def count(n):return '—' if n is None else f'{n:,}'
    for i,r in enumerate(items,1):
        name=r['full_name']; note=edit['entries'][name]
        title=f'\x60{name}\x60' if demo else f'[\x60{name}\x60](https://github.com/{name})'
        total,delta=count(r['stargazers_count']),count(r['weekly'])
        kind=r['bucket']
        if r['exception']:kind+=' · '+r['exception']
        if r['major']:kind+=' · 重大更新'
        if i==1 or items[i-2]['featured']!=r['featured']:
            out+=['## 重点推荐' if r['featured'] else '## 更多项目','']
        created=' · 创建于 '+r['created'] if r['created'] else ''
        lang=plain(r['language'],40) if r['language'] else '—'
        out+=[f"### {i}. {plain(note['title'],36)}",'',
              f'{title} · {kind} · 主要语言：{lang} · 累计 ⭐ {total} · 周新增 ⭐ {delta}{created}','']
        out+=annotate(r,note,i)
    tasks=edit.get('tasks',[])
    if not isinstance(tasks,list) or len(tasks)>2:raise ValueError('最多两项可选实践')
    if tasks:out+=['','## 有空可以试试','']+['- '+plain(t) for t in tasks]
    out+=['','---','', '来源口径：'+'、'.join(SOURCES[s] for s in plan['sources'])+
        '。周新增仅取自周榜；“—”表示缺少数据，不是零。创建日期按北京时间显示。',
        '', '反馈时注明期次和编号，告诉我哪一项有用、哪项不适合。跳过不影响下次推荐。']
    return '\n'.join(out)+'\n'
