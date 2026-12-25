"""Prepare public reports before private interaction. Never accept a private draft."""
import argparse
from datetime import datetime, timezone
from email.utils import format_datetime
from hashlib import sha256
from itertools import combinations
import json
import re
import sys

import edition_demo
import editions
import evidence
from edition_rank import OPERATIONS, operations
import practice_card
import weekly as W
from edition_store import monday, require
from ranking import CN


def bundle(entry='session'):
    # Only local, audited package files. This entry never consumes stdin or a plan.
    root = W.HERE.parents[1] / 'codex-progress-review' / 'scripts'
    chunks = ["'use strict';const modules=Object.create(null);"]
    require(entry in ('session','topics'))
    for name in ('contracts', 'weekly', 'scan', entry):
        source = (root/(name+'.cjs')).read_text('utf8')
        chunks.append("modules['./"+name+".cjs']=((module,require)=>{\n"+source+
                      "\nreturn module.exports;})({exports:{}},key=>modules[key]);")
    return '\n'.join(chunks+["return modules['./"+entry+".cjs'];"])


def prepare(pool, edit, *, synthetic=False):
    """Validate and render <= 7 subsets for <= 3 public documents, never a user query."""
    W.today(pool['date'])
    require(type(synthetic) is bool)
    require(pool.get('evidence_required') is True and pool['edition']=='practice'
            and pool['personal'] is False and pool['session'] is True
            and 'items' not in pool and not edit.get('tasks'))
    rows = pool['catalog']
    require([W.digest(r) for r in rows] == pool['manifest'])
    base = {k:v for k,v in pool.items() if k not in ('prior','catalog')}
    W.verify_draft(dict(base, items=[]))
    indices = [i for i,r in enumerate(rows) if r.get('document')]
    if pool.get('sources')==['catalog']:
        from public_sample import PUBLIC
        require(len(rows)<=len(PUBLIC) and all(r['full_name'] in PUBLIC and r['sources']==['catalog'] for r in rows))
        require(len(set(r['full_name'] for r in rows))==len(rows))
    else:
        require(len(indices)<=evidence.MAX_DOCS)
    names = {rows[i]['full_name'] for i in indices}
    # Do not request real access for reports which can never satisfy pick().
    supported = set(OPERATIONS) | {'merge','formula','docker','slurm','sql','ocr'}
    # Recompute description-only hints in memory for older same-day manifests.
    # Never mutate or reseal the collected rows, which are verified again by choose.
    cues = [sorted(set(r['capabilities']) | set(operations(r['description']))) for r in rows]
    if pool.get('sources')==['catalog']:
        # Editorial declarations require the same frozen document and line audit.
        # Do not infer functionality by executing instructions or scanning headings.
        allowed={'skill-install','skill-management','sheet-clean','merge','container-logs','sql',
                 'image-ocr','recommender','audio-events','memory-saving','slide-charts'}
        for i in indices:
            review=edit['reviews'].get(rows[i]['full_name'],{})
            verified=review.get('operations',[])
            require(isinstance(verified,list) and set(verified)<=allowed)
            if verified:
                require(evidence.decision(rows[i],review,pool['date'])=='ok' and review.get('verified') is True)
                # Only explicit reviewed actions may cause delivery from the fixed sample.
                cues[i]=sorted((set(cues[i]) & {'sheet','network','ocr','docker','slurm','learn'})|set(verified))
            elif rows[i]['full_name'] in edit['entries']:
                raise ValueError('固定分类项目需列出核查过的具体操作')
        supported.update(allowed)
        indices=[i for i in indices if rows[i]['full_name'] in edit['entries']]
        require(len(indices)<=evidence.MAX_DOCS)
    indices = [i for i in indices if supported.intersection(cues[i])]
    require(edit['reviews'].keys() <= names and edit['entries'].keys() <= names)
    reports, cards = {}, {}
    eligible = []
    for n in range(1,len(indices)+1):
        for group in combinations(indices if n==1 else eligible,n):
            items = [rows[i] for i in group]
            fields = {key:{r['full_name']:edit[key][r['full_name']] for r in items
                           if r['full_name'] in edit[key]} for key in ('entries','reviews')}
            # No task-specific or cross-project lead before selection.
            fields.update(tasks=[],lead='以下为虚构项目，仅演示本地交互。' if synthetic else
                          '根据本次选择匹配，项目资料已在交互前核查。未安装运行。')
            draft = dict(base,items=items,edit=fields)
            if len(editions.choose(draft)['rows'])!=len(group):
                continue
            md,index = editions.render(draft)
            key=','.join(map(str,group))
            cards[key]={}
            for entry in index:
                code=entry['id']
                cards[key][code]={}
                for action in ('expand','assess'):
                    card=practice_card.build(dict(issue=pool['issue'],id=code,repo=entry['repo'],
                        source='preview',ref=draft,action=action),pool['date'],editions.resolve_project)
                    require(not card['written'] and not card['executed'])
                    text=card['markdown']
                    if synthetic:
                        text='虚构项目演示，不能用于实际安装。\n\n'+re.sub(
                            r'\[([\w/-]+)\]\(https://github\.com/[^)]+\)',r'\1',text)
                    cards[key][code][action]=text
            if synthetic:
                md = re.sub(r'\[([\w/-]+)\]\(https://github\.com/[^)]+\)',r'\1',md)
                md = re.sub(r'(?m)^\*\*核查依据\*\*.*$', '**合成演示**　项目、数据和文档均为虚构。',md)
            reports[key] = md
            if n==1:
                eligible.extend(group)
    features = []
    for i,r in enumerate(rows):
        f = {k:r.get(k) for k in ('full_name','cluster','heat','domains','capabilities','pushed')}
        f.update(document=bool(r.get('document')),approved=i in eligible,capabilities=cues[i])
        if 'recommender' in cues[i]:
            f['domains']=sorted(set(f['domains']) | {'机器学习'})
        if pool.get('sources')==['catalog'] and i in eligible:
            f['reviewed']=edit['reviews'][r['full_name']]['operations']
        features.append(f)
    data = dict(date=pool['date'],issue=pool['issue'],synthetic=synthetic,rows=features,
                prior=pool.get('prior',[]),reports=reports,cards=cards)
    data['key'] = W.digest(data)
    return data


def demo():
    now = datetime.now(CN)
    day = str(now.date())
    checked = format_datetime(now.astimezone(timezone.utc), usegmt=True)
    pool = edition_demo.fixture(True,[])
    pool.update(date=day,issue=monday(day),evidence_required=True)
    edit = pool.pop('edit')
    entry = edit['entries']['edge/compact']
    entry['why'] = entry['why'].replace('P02 的曲线','显存占用曲线')
    pool['edit'] = dict(lead='',reviews={},entries={},tasks=[])
    for row in pool['items']:
        name = row['full_name']
        row.update(pushed=day,capabilities=['memory-saving'],domains=['推理与部署'],sources=['active'])
        row['document'] = dict(source=evidence.endpoint(name),blob='a'*40,checked=checked,
            archived=False,fork=False,text='合成示例显存分析与量化\n准备本地运行环境\n对照两次推理结果')
        edit['reviews'][name].update(domain='推理与部署',audit=dict(blob='a'*40,
            feature_line=1,setup_line=2,usage_line=3,cost='within',path='usable',
            dependencies='合成环境',cost_basis='使用已有硬件',limitation='仅合成演示'))
    pool['manifest'] = [W.digest(r) for r in pool['items']]
    pool['source_id'] = W.seal(pool)
    pool['catalog'] = pool.pop('items')
    return pool,edit


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['bundle','digest','demo','prepare','topics','topics-digest'])
    mode=parser.parse_args().mode
    try:
        if mode in ('bundle','digest','topics','topics-digest'):
            src=bundle('topics' if mode.startswith('topics') else 'session').encode()
            sys.stdout.buffer.write(sha256(src).hexdigest().encode() if mode.endswith('digest') else src)
        elif mode=='demo':
            print(json.dumps(prepare(*demo(),synthetic=True),ensure_ascii=False))
        else:
            packet=editions.payload()
            require(set(packet)=={'pool','edit'})
            print(json.dumps(prepare(packet['pool'],packet['edit']),ensure_ascii=False))
    except Exception:
        sys.exit('公开材料或审核不完整，已停止。')
