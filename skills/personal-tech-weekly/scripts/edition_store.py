"""One immutable Markdown file per ISO week and edition, with its own public index."""
import json
from datetime import timedelta
from pathlib import Path
import re
import weekly as W
from ranking import REPO, day

ROOT=Path('周报归档')/'双版'
PREF=W.DATA/'edition-feedback.json'
ID=re.compile(r'[ABCP](?:0[1-9]|10)')
FAMILY=re.compile(r'[a-z0-9][a-z0-9-]{0,47}')
READ_ONLY={'expand','compare','assess','install','test'}
FLAGS={'star','watch','like','dislike','later','known','exclude','less','mute'}
BETA_FLAGS=FLAGS-{'like','less','mute'}
ACTIONS=READ_ONLY|BETA_FLAGS|{'undo-'+x for x in BETA_FLAGS}
ROUTES={'expand':'核查官方文档并拓展介绍','compare':'对比同类、替代方案与迁移成本',
        'assess':'只读评估兼容性、权限、依赖与回退路径',
        'install':'仅提交安装评估；另行明确确认安装范围后才能执行',
        'test':'确认隔离范围后再测试，未执行任何代码'}
DURATION={'watch':28,'less':28,'later':14,'dislike':56}
LABEL={'base':'探索版','practice':'实践增补版'}

def require(ok,detail='参数或数据不符'):
    if not ok:raise ValueError(detail)

def monday(date):
    d=day(date)
    return str(d-timedelta(days=d.weekday()))

def valid_repo(name):
    return isinstance(name,str) and bool(REPO.fullmatch(name)) and name.split('/')[-1] not in {'.','..'}

def location(issue,edition):
    require(monday(issue)==issue and edition in LABEL)
    return W.local(ROOT/(issue+'-'+edition+'.md'))

def valid_rows(rows,edition):
    require(isinstance(rows,list) and 1<=len(rows)<=(8 if edition=='practice' else 15))
    seen=set();ids=set()
    for row in rows:
        require(set(row)=={'id','repo','family'} and ID.fullmatch(row['id']) and
                (row['id'][0]=='P')==(edition=='practice') and valid_repo(row['repo'])
                and FAMILY.fullmatch(row['family']) and row['id'] not in ids and row['repo'].lower() not in seen)
        ids.add(row['id']);seen.add(row['repo'].lower())

def bundle(md,date,edition,rows):
    valid_rows(rows,edition)
    header={'date':date,'edition':edition,'rows':rows,'checksum':W.digest(md)}
    raw=md+'<!-- weekly26 '+json.dumps(header,separators=(',',':')).replace('--','\\u002d\\u002d')+' -->\n'
    require(len(raw.encode())<=W.MAX_DRAFT)
    return raw

def read(issue,edition,*,with_text=False):
    path=location(issue,edition)
    if not path.exists():return None
    md,marker,tail=W.report_text(path).rpartition('<!-- weekly26 ')
    require(marker and tail.endswith(' -->\n'),'归档索引不完整')
    header=json.loads(tail[:-5])
    require(monday(header['date'])==issue and header['edition']==edition and
            bundle(md,header['date'],edition,header['rows'])==md+marker+tail,'归档内容已变更')
    return (header,md) if with_text else header

def recent(date):
    result=[]
    for offset in range(5):
        issue=str(day(monday(date))-timedelta(weeks=offset))
        for edition in LABEL:
            entry=read(issue,edition)
            if entry:
                age=(day(date)-day(entry['date'])).days
                require(age>=0,'归档日期异常')
                if age<28:result.append(entry)
    return result

def feedback():
    data=W.load(PREF,{'revision':0,'flags':{}})
    require(set(data)=={'revision','flags'} and type(data['revision'])==int and data['revision']>=0)
    require(isinstance(data['flags'],dict) and len(data['flags'])<=5000)
    for key,record in data['flags'].items():
        require(valid_repo(key) and key==key.lower() and isinstance(record,dict) and record.keys()<=FLAGS)
        for fact in record.values():
            require(set(fact)=={'date','family'} and FAMILY.fullmatch(fact['family']))
            day(fact['date'])
    return data

def active(data,date):
    flags={}
    for name,record in data['flags'].items():
        for flag,info in record.items():
            age=(day(date)-day(info['date'])).days
            require(age>=0,'反馈日期异常')
            if flag not in DURATION or age<DURATION[flag]:
                flags.setdefault(name,{})[flag]=info
    return flags

def restrictions(date,practice):
    # Global explicit exclusions, already-known tools and project-specific cooldowns
    # are not topic preferences. Topic signals only modify opted-in practice ranking.
    flags=active(feedback(),date)
    blocked={k for k,v in flags.items() if v.keys()&{'known','exclude','later','dislike'}}
    adjust={}
    if practice:
        for record in flags.values():
            for kind,points in [('like',4),('less',-10),('mute',-25)]:
                if kind in record:
                    key=record[kind]['family']
                    adjust[key]=min(adjust.get(key,points),points)
    return blocked,adjust

def track(name,family,date,confirm,*,remove=False):
    require(valid_repo(name) and FAMILY.fullmatch(family))
    result=dict(repo=name,family=family,action='undo-watch' if remove else 'watch',issue=monday(date))
    return flag_change(result,date,W.digest([name,family,date]),confirm)

def handle(index,date,code,action,confirm=None):
    require(index and ID.fullmatch(code) and action in ACTIONS,'请核对期次、编号及操作')
    require(not code.startswith('P') or action in READ_ONLY,'本版临时增补只读')
    valid_rows(index['rows'],index['edition'])
    row=next((r for r in index['rows'] if r['id']==code),None)
    require(row and day(date)>=day(index['date']),'没有匹配的项目')
    result=dict(issue=monday(index['date']),id=code,repo=row['repo'],family=row['family'],action=action)
    if action in READ_ONLY:
        require(not confirm,'只读操作不接受写入')
        return dict(**result,route=ROUTES[action],executed=False)
    return flag_change(result,date,index['checksum'],confirm)

def flag_change(result,date,checksum,confirm):
    action=result['action']
    def change(save):
        data=feedback()
        token=W.digest([result,date,checksum,data])
        if not save:return dict(**result,confirm=token,written=False)
        require(confirm==token,'反馈预览失效')
        flags=active(data,date)
        key=result['repo'].lower()
        record=flags.setdefault(key,{})
        if action.startswith('undo-'):
            flag=action[5:]
            require(flag in record,'未找到可撤销的标记')
            del record[flag]
            if not record:del flags[key]
        else:
            if action in ('like','dislike'):
                record.pop('like' if action=='dislike' else 'dislike',None)
            record[action]={'family':result['family'],'date':date}
        require(sum('watch' in r for r in flags.values())<=20 and len(flags)<=5000,'观察池或反馈已达上限')
        W.atomic(PREF,json.dumps(dict(revision=data['revision']+1,flags=flags),sort_keys=True),replace=True)
        return dict(**result,written=True)
    if not confirm:return change(False)
    require(change(False)['confirm']==confirm,'反馈预览失效')
    with W.single_writer():return change(True)

def publish(md,plan,rows,approval):
    require(plan['edition']=='base' and not plan['personal'] and not plan['session'],'对话临时增补版不可归档')
    date,kind=plan['date'],plan['edition']
    raw=bundle(md,date,kind,rows)
    require(approval==W.digest(raw),'预览已变化，请重新审阅')
    issue=monday(date);path=location(issue,kind)
    with W.single_writer():
        require(not W.local(W.PENDING).exists(),'旧版仍在发布中')
        if path.exists():
            require(W.report_text(path)==raw,'已存在同版归档，不覆盖')
            return '已核对同一版'
        names={row['repo'].lower() for row in rows}
        families={row['family'] for row in rows}
        avoid,_=restrictions(date,False)
        for rec in W.load(W.DATA/'history.json',[]):
            age=(day(date)-day(rec['date'])).days
            require(age>=0)
            if age<28:avoid.update(x.lower() for x in rec['repos'])
        for rec in recent(date):
            avoid.update(x['repo'].lower() for x in rec['rows'])
            if monday(rec['date'])==issue:
                require(not families.intersection(x['family'] for x in rec['rows']),'同期功能重复')
        require(not names.intersection(avoid),'重复或排除项')
        path.parent.mkdir(parents=True,exist_ok=True)
        W.atomic(path,raw)
        require(read(issue,kind)['rows']==rows,'归档核对失败')
        return '已归档 '+str(path)
