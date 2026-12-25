"""Read-only, one project at a time. No collectors, preference store or install commands."""
import re

from edition_store import require, handle
from ranking import day
from report import plain

TITLES = {'expand':'项目展开', 'assess':'安装评估', 'install':'安装前评估',
          'test':'最小实践', 'result':'实践反馈'}
TRIAL = {'task':'应用场景', 'dependencies':'环境与依赖', 'cost':'成本', 'step':'最小步骤',
         'expected':'预期结果', 'limit':'限制', 'stop':'停止与恢复'}
INSTALL = {'version':'目标版本', 'package':'来源与发布包核验', 'platform':'目标平台与兼容性',
           'existing':'已有工具与冲突', 'permissions':'权限', 'writes':'写入位置与空间',
           'network':'网络与数据去向', 'risks':'主要风险', 'rollback':'卸载与回退'}
SOURCES = {'readme':'仓库 README', 'release':'官方发布说明', 'provided':'本轮提供的材料'}
RESULTS = {
    'worked':('达到预期','换一份合成输入复核，再决定是否继续使用。'),
    'partial':('部分有效','只保留一项未达标的输出，用原样例和一个边界样例对照。'),
    'blocked':('遇到阻碍','暂停本次尝试，先定位第一个无法完成的步骤。'),
    'unsuitable':('不适用','停止试用，按原回退方案恢复。可在本轮明确缺少的能力。'),
    'stopped':('已停止','结束本次实践，不再继续测试或推荐后续操作。')
}
REASONS = {
    'compatibility':'对照目标平台、运行时和版本要求，保留现有环境。',
    'setup':'核对缺失依赖与版本，先在隔离环境中设计复现步骤。',
    'permission':'停止授权或提权，核对最低权限和替代路径。',
    'network':'先核对联网要求和数据去向，不要提交密钥或原始日志。',
    'cost':'暂停付费或资源扩容，先比较本机小样例所需的时间和空间。',
    'output':'固定输入，逐项比较预期值与实际值，每次只改变一个条件。'
}


def original(md, code, repo):
    """Use only the original entry's short summary and trial notes. Never echo the full report."""
    if not md:
        return {}
    sections = re.split(r'(?m)^(?=## |### |---$)', md)
    matches = [s for s in sections if s.startswith('### '+code+'｜')]
    if len(matches)!=1:
        return {}
    lines = matches[0].splitlines()
    if len(lines)<5 or not lines[2].startswith(f'[{repo}](https://github.com/{repo}) · '):
        return {}
    fields = {'task':lines[4]}
    for line in lines[5:]:
        for marker,key in (('**环境与成本**：','cost'), ('**小实践**：','step'), ('**最小实践**：','step'),
                           ('**使用前注意**：','limit'), ('**局限**：','limit'),
                           ('**安装建议**：','priority')):
            if line.startswith(marker):
                fields[key] = line[len(marker):]
    return fields


def reviewed(facts,repo,date):
    """Editorial notes are claims, not verification by this script."""
    if facts is None:
        return {},None
    fields = TRIAL.keys() | INSTALL.keys()
    meta = {'repo','source','checked','reference'}
    require(isinstance(facts,dict) and meta <= facts.keys() <= meta | fields | {'blocker'})
    require(facts['repo']==repo and facts['source'] in SOURCES and day(facts['checked'])<=day(date),
            '请核对材料对应的仓库、来源及日期')
    basis = SOURCES[facts['source']]+' · '+plain(facts['reference'],80)+' · '+facts['checked']
    values = {k:plain(v,180) for k,v in facts.items() if k not in meta}
    return values,basis


def prior_review(ref,repo):
    """Use only an already selected, reviewed practice item. Never print raw README text."""
    if ref.get('edition')!='practice' or ref.get('evidence_required') is not True:
        return {},None
    review = ref['edit']['reviews'][repo]
    note = ref['edit']['entries'][repo]
    audit = review['audit']
    values = dict(task=note['scene'],dependencies=audit['dependencies'],cost=note['cost'],
                  step=note['try'],limit=audit['limitation'])
    basis = '原期审核的 README · '+plain(audit['blob'][:12])+' · '+ref['date']
    return {k:plain(v,180) for k,v in values.items()},basis


def build(data,date,resolve):
    require(isinstance(data,dict))
    action = data.get('action')
    require(action in TITLES,'请核对实践操作')
    required = {'issue','id','repo','source','action'}
    extra = {'outcome','reason'} if action=='result' else {'facts'}
    require(required <= data.keys() <= required | extra | {'ref'})
    code,repo,source = data['id'],data['repo'],data['source']
    ref = data.get('ref')
    require((source=='archive') == ('ref' not in data))
    # Re-rendering a personal draft could consult preferences. Use the visible receipt instead.
    if source=='preview':
        require(isinstance(ref,dict) and ref.get('personal') is False,'请改用可见编号清单')
    index,md = resolve(data['issue'],code,repo,source,ref)
    bound = handle(index,date,code,'expand' if action=='result' else action)
    lines = [f"## {code} · {TITLES[action]}",
             f"原期 {bound['issue']} · [{repo}](https://github.com/{repo})"]
    output = dict(issue=bound['issue'],id=code,repo=repo,action=action,executed=False,written=False)
    if action=='result':
        outcome, reason = data.get('outcome'), data.get('reason')
        require(outcome in RESULTS and ('reason' not in data or
                (outcome in ('blocked','partial') and reason in REASONS)),'请核对试用结果及原因')
        label,follow = RESULTS[outcome]
        lines += ['**你反馈的结果**　'+label, REASONS.get(reason,follow),
                  '仅回应本轮反馈，未保存试用结果，未改变收藏、排除或推荐权重。']
        return dict(**output,status='acknowledged',markdown='\n\n'.join(lines))

    notes,basis = reviewed(data.get('facts'),repo,date)
    installing = action in ('assess','install')
    fields = {**TRIAL,**INSTALL} if installing else TRIAL
    inherited,original_basis = prior_review(ref,repo) if source=='preview' else ({},None)
    if original_basis:
        lines.append('**原稿依据**　'+original_basis)
        notes = {**inherited,**notes}
    prior = original(md,code,repo)
    priority = prior.get('priority')
    if priority and (priority.startswith('暂缓安装') or (priority.startswith('先观察') and installing)):
        notes.setdefault('blocker','原稿建议“'+priority+'”，先重新核实适用条件。')
    missing = [key for key in fields if notes.get(key) in (None,'未知','未核实','不明','待核查','待确认','—','?','？')]
    if prior and not original_basis:
        if 'task' in missing:
            lines += [f"**原周报摘要**　{prior['task']}"]
        for key in ('cost','step','limit'):
            if key in prior and key in missing:
                lines += ['**原稿'+TRIAL[key]+'**　'+prior[key]]
    if basis:
        lines += ['**编辑核对依据**　'+basis]
    elif not original_basis:
        lines += ['尚无补充核查材料，原周报和编号仅供定位。']
    for key,label in fields.items():
        if key not in missing:
            lines.append('**'+label+'**　'+notes[key])
    if missing:
        lines.append('**待核查**　'+'、'.join(fields[k] for k in missing))
    if 'blocker' in notes:
        status,advice = 'blocked','暂缓实践。'+notes['blocker']
    elif missing:
        status,advice = 'incomplete','材料不足，补齐核查项后再决定是否试用。'
    elif installing:
        status,advice = 'reviewable','可提交安装范围供确认。版本、权限或写入范围变化时重新评估。'
    else:
        status,advice = 'planned','可按上面的预期结果核对小样例。需要安装或代为执行时另行确认。'
    lines += ['**建议**　'+advice,'仅整理已有材料，未检查本机、联网、安装或执行测试。']
    if status in ('planned','reviewable'):
        lines.append(f'试过后可回复“{code} 达到预期 / 部分有效 / 遇到阻碍 / 不适用 / 已停止”。')
    return dict(**output,status=status,missing=missing,markdown='\n\n'.join(lines))
