"""Explore and Practice. No archive, feedback, chat access or installation implied by rendering."""
import argparse,json,sys,subprocess
from datetime import datetime
import budget as B
import weekly as W
from ranking import CN,TRENDING
from report import annotate,plain,SOURCES
from edition_rank import COLUMNS,choose,pool,CHECKS
import edition_store as S
from illustrations import block

def payload():
    raw=sys.stdin.buffer.read(W.MAX_DRAFT+1)
    B.count('input_bytes',len(raw))
    if len(raw)>W.MAX_DRAFT:raise B.Exhausted('预览输入过大')
    def unique(pairs):
        S.require(len(pairs)==len(dict(pairs)))
        return dict(pairs)
    return json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique)

def prepare(a):
    date=a.date;W.today(date)
    practice=a.edition=='practice'
    S.require(a.pool == practice,'实践版只支持冻结公开池')
    S.require(not a.evidence or a.pool,'仅实践池可启用公开证据')
    with B.phase('local'):
        S.require(not W.local(W.PENDING).exists(),'旧版发布待恢复')
        S.require(not S.location(S.monday(date),a.edition).exists(),'本周同版已归档，请查阅原稿')
        S.require(len(a.seen)<=15)
        public_seen=[]
        if getattr(a,'public_seen',False):
            S.require(a.evidence and a.seen,'需要已公开的本期清单与预取许可')
            for ref in a.seen:
                name,sep,family=ref.partition(':')
                S.require(S.valid_repo(name) and sep and S.FAMILY.fullmatch(family),'公开清单格式有误')
                public_seen.append(name)
    with B.phase('collect'):
        packets=W.fetch(date)
    docs=None
    if a.evidence:
        import evidence
        with B.phase('evidence'):
            docs=evidence.collect(packets,date,public_seen=public_seen)
    with B.phase('rank'):
        prior=[]
        plan=pool(packets,date,a.edition,{},a.seen,False,{},a.items,a.pool,
                  snapshot=a.pool,prior=prior,documents=docs)
        if plan['items'] or a.pool:
            plan['gems']=a.gems if not practice else 0
            plan['source_id']=W.seal(plan)
        B.count('selected',len(plan['items']))
        # An unfiltered pool must never pass select/preview by itself. Only a
        # filtered subset in items can be verified against this manifest.
        if a.pool:plan['catalog']=plan.pop('items')
        if prior:plan['prior']=prior  # Sidecar for in-memory comparison only, outside the sealed draft.
        return plan

def render(plan):
    result=choose(plan);rows=result['rows']
    S.require(rows,'没有通过审核的项目，不凑数')
    edit=plan['edit'];kind=plan['edition']
    S.require(plan['issue']==S.monday(plan['date']))
    lines=['# GitHub 科技周报 · '+S.LABEL[kind]+'｜'+plan['issue'],'',
           '采集日期：'+plan['date']+'（北京时间）','',plain(edit['lead'],200),'']
    if plan['warnings']:lines+=['> 数据限制：'+'；'.join(plain(x) for x in plan['warnings']),'']
    if result['concentration'] and kind=='base':lines+=['> 本期智能体方向超过四成，留意选题集中。','']
    by_name={r['full_name']:r for r in plan['items']}
    if kind=='base':
        main=[item for item in rows if item['id'][0] in 'AB']
        known=sum(by_name[item['name']]['weekly'] is not None for item in main)
        lines += [f"本期正文 {len(main)} 项，覆盖 {result['domains']} 个方向，另有 {len(rows)-len(main)} 项遗珠。"
                  f"正文中 {known} 项有周榜增量。",'']
        if len(main)<6:lines+=['> 通过审核并入选的正文少于六项，本期按实际数量交付。','']
        if result['domains']<4:lines+=['> 本期覆盖方向较少，请留意选题集中。','']
    index=[];previous=None
    for item in rows:
        code=item['id'];group=code[0];name=item['name'];row=by_name[name]
        review=edit['reviews'][name];note=edit['entries'][name]
        if previous!=group:
            lines+=['## '+dict(A='重点推荐',B='常规推荐',C='本周遗珠',P='实践增补')[group],'']
            previous=group
        label='常规'
        if row['fresh']:label='新兴'
        elif row['weekly'] and row['stargazers_count']>=TRENDING:label='周榜热门'
        inc='—' if row['weekly'] is None else format(row['weekly'],',')
        link=f'[{name}](https://github.com/{name})'
        lang=plain(row['language'],40) if row['language'] else '—'
        lines+=['### '+code+'｜'+plain(note['title'],36),'',
                f"{link} · {label} · {lang} · 累计 ⭐ {row['stargazers_count']:,} · 周新增 ⭐ {inc}",'']
        figure=block(name,note.get('image'))
        if group=='C':
            S.require(50<=len(''.join(note['brief'].split()))<=150)
            lines+=[plain(note['brief'],150),'',*figure,'**未入正文**：'+item['reason'],'']
            if 'limited' in (review[key] for key in CHECKS):
                lines+=['**局限**：'+plain(note['caveat']),'']
        else:
            full={**note,'review':{key:review[key] for key in CHECKS}}
            article=annotate(dict(row,featured=group=='A'),full,code,practice=group=='P')
            lines+=article[:2]+figure+article[2:]
            if group=='P':
                S.require(note['priority'] in ('可试用','先观察','暂缓安装'))
                lines+=['**环境与成本**：'+plain(note['cost']), '',
                        '**小实践**：'+plain(note['try']),'','**安装建议**：'+note['priority'],'']
                if plan.get('evidence_required'):
                    doc=row['document']
                    if doc.get('excerpt'):
                        span=doc['excerpt']
                        lines+=[f"**摘录范围**：正文开头及原文第 {span['source_start']}–{span['source_end']} 行，中间内容已省略。",'']
                    lines+=['**核查依据**：同日 GitHub 检索与仓库 README（文档版本 '+doc['blob'][:12]+
                            '），最近推送 '+row['pushed']+'。仅核对文档，未安装运行。','']
            if item['override']:
                S.require(len(note['override'].strip())>=12)
                lines+=['**弹性增选**：'+item['override']+'。'+plain(note['override']),'']
        index.append(dict(id=code,repo=name,family=item['family']))
    tasks=edit['tasks']
    S.require(isinstance(tasks,list) and len(tasks)<=2)
    if tasks:lines+=['## 可选实践','']+['- '+plain(x) for x in tasks]+['']
    sources='、'.join(SOURCES[x] for x in plan['sources'])
    code=index[0]['id']
    lines+=['---','来源：'+sources+'。周增只取自周榜；— 表示未取得。','',
            f'可以回复“展开 {code}”“评估 {code} 的安装条件”或“{code} 试用卡住了”。']
    if kind=='base':
        lines+=['也可要求同类对比、收藏、暂时跳过或不再推荐。试用反馈不会自动保存为偏好。']
    else:
        lines+=['本次实践增补只读，不归档，也不保存试用结果。']
    if kind=='base':lines+=['','需要实践增补时，可主动选择本地自述，或在支持的桌面环境中按编号选择会话。']
    md='\n'.join(lines)+'\n'
    B.count('entries',len(rows));B.count('markdown_bytes',len(md.encode()))
    S.bundle(md,plan['date'],kind,index)
    return md,index

def resolve_project(issue,code,repo,source,ref=None):
    """Resolve only the original edition. Never re-fetch or use today's ranking."""
    S.require(isinstance(code,str) and S.ID.fullmatch(code) and S.valid_repo(repo))
    edition='practice' if code.startswith('P') else 'base'
    S.require(S.monday(issue)==issue and source in ('archive','visible','preview'))
    md=None
    if source=='visible':
        S.require(isinstance(ref,dict) and set(ref)=={'date','rows'} and S.monday(ref['date'])==issue)
        S.valid_rows(ref['rows'],edition)
        index=dict(**ref,edition=edition,checksum=W.digest(ref))
        stored=S.read(issue,edition)
        if stored:
            S.require(stored['rows']==ref['rows'] and stored['date']==ref['date'],'请核对原归档与可见清单')
            index=stored
    elif source=='preview':
        S.require(ref['issue']==issue and ref['edition']==edition)
        md,rows=render(ref)
        index=dict(date=ref['date'],edition=edition,rows=rows,checksum=W.digest(md))
    else:
        S.require(ref is None)
        stored=S.read(issue,edition,with_text=True)
        S.require(stored,'没有对应归档')
        index,md=stored
    S.require(any(r['repo']==repo and r['id']==code for r in index['rows']),'请核对编号和仓库')
    return index,md


def perform(a):
    if a.command=='demo':
        from edition_demo import demo
        with B.phase('format'):
            text=demo(render)
            B.count('markdown_bytes',len(text.encode()))
            B.count('entries',8)
            print(text,end='')
        return
    if a.command=='plan':return prepare(a)
    if a.command=='list':
        today=str(datetime.now(CN).date())
        return sorted(k for k,v in S.active(S.feedback(),today).items() if a.flag in v)
    if a.command=='track':
        if a.remove:
            today=str(datetime.now(CN).date())
            family=S.active(S.feedback(),today)[a.repo.lower()]['watch']['family']
            return S.track(a.repo,family,today,a.confirm,remove=True)
        p=payload();W.today(p['date']);S.require(p['edition']=='base' and not p['session'])
        S.require(a.repo in choose(p)['watch'],'请核对观察候选')
        return S.track(a.repo,p['edit']['reviews'][a.repo]['family'],p['date'],a.confirm)
    if a.command=='act':
        source='visible' if a.visible else 'preview' if a.preview else 'archive'
        index,_=resolve_project(a.issue,a.id,a.repo,source,payload() if source!='archive' else None)
        return S.handle(index,str(datetime.now(CN).date()),a.id,a.action,a.confirm)
    if a.command=='card':
        from practice_card import build
        with B.phase('format'):
            return build(payload(),str(datetime.now(CN).date()),resolve_project)
    plan=payload()
    W.today(plan['date'])
    if plan['edition']=='practice':
        S.require(plan.get('evidence_required') is True and 'manifest' in plan,
                  '仅支持有预取证据的临时实践审核')
    if a.command=='select':
        with B.phase('rank'):return choose(plan)
    with B.phase('format'):
        md,rows=render(plan)
    if a.command=='preview':
        if not plan['session']:
            token=W.digest(S.bundle(md,plan['date'],plan['edition'],rows))
            print('preview-id: '+token,file=sys.stderr)
        print(md,end='');return
    with B.phase('archive'):return S.publish(md,plan,rows,a.confirm)

def main():
    parser=argparse.ArgumentParser()
    subs=parser.add_subparsers(dest='command',required=True)
    for command in ('plan','select','preview','publish','act','list','track','demo','card'):
        p=subs.add_parser(command)
        p.add_argument('--metrics',action='store_true')
        p.add_argument('--seconds',type=int,default=90)
        if command=='plan':
            p.add_argument('--date',required=True)
            p.add_argument('--edition',choices=COLUMNS,required=True)
            p.add_argument('--pool',action='store_true',help='冻结公开候选，供临时实践版离线筛选')
            p.add_argument('--evidence',action='store_true',help='匹配前按固定公开规则预取最多 3 份 README')
            p.add_argument('--seen',action='append',default=[])
            p.add_argument('--public-seen',action='store_true',help='仅已公开的本期 --seen 清单可提前排除，须与 --evidence 一起使用')
            p.add_argument('--gems',type=int,choices=range(6),default=5)
            for k in ('items','kib','sources'):
                p.add_argument('--'+k,type=int,default=B.LIMITS[k])
        if command in ('act','track'):p.add_argument('--repo',required=True)
        if command=='track':p.add_argument('--remove',action='store_true')
        if command=='act':
            p.add_argument('--id',required=True)
            p.add_argument('--issue',required=True)
            p.add_argument('--action',choices=sorted(S.ACTIONS),required=True)
            view=p.add_mutually_exclusive_group()
            view.add_argument('--preview',action='store_true')
            view.add_argument('--visible',action='store_true')
        if command=='list':p.add_argument('--flag',required=True,choices=sorted(S.BETA_FLAGS))
        if command in ('publish','act','track'):p.add_argument('--confirm',required=command=='publish')
    a=parser.parse_args()
    with B.session(B.Meter(**{k:getattr(a,k) for k in B.LIMITS if hasattr(a,k)}),a.metrics):
        out=perform(a)
        if out is not None:
            raw=json.dumps(out,ensure_ascii=False)
            if len(raw.encode())>W.MAX_DRAFT:raise B.Exhausted('输出超限')
            if a.command=='plan':B.count('plan_bytes',len(raw.encode()))
            B.check();print(raw)

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8')
    try:main()
    except (ValueError,KeyError,TypeError,AttributeError,OSError,subprocess.SubprocessError,OverflowError,RecursionError) as err:
        msg=str(err) if type(err) in (ValueError,B.Exhausted) and str(err).startswith(
            ('本','输','无','没有','未','已','归档','反馈','预览','对话','旧版','请','观察','重复','功能','同期','探索','仅','参数','分类','低星','介绍','同周','只读')) else '检查格式、日期、来源与本地状态'
        sys.exit('双版周报已停止：'+msg)
