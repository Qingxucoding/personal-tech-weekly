"""Personal weekly: public collectors -> local selection -> reviewed Markdown."""
from contextlib import contextmanager
import budget as B
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from ranking import CN, day, source_ok

HERE=Path(__file__).resolve().parent
DATA=Path('data/github-picks')
PY=[sys.executable,'-B']
MAX_DRAFT=512*1024
MAX_STATE=16*1024*1024
PENDING=DATA/'weekly-pending.json'

def local(p):
    p=Path(p)
    if p.is_absolute() or '..' in p.parts:raise ValueError('仅限当前工作区相对路径')
    for x in (p,*p.parents):
        if x.is_symlink() or getattr(x,'is_junction',lambda:False)():raise ValueError('不允许目录重定向')
    if p.is_file() and p.stat().st_nlink!=1:raise ValueError('不允许文件硬链接')
    return p

def load(p,default=None):
    path=local(p)
    if not path.exists() and default is not None:return default
    size=path.stat().st_size
    if size>(MAX_DRAFT if '.weekly-work' in path.parts else MAX_STATE):
        raise B.Exhausted('本地文件超出读取上限')
    if path==DATA/'history.json':B.count('history_bytes',size)
    if '.weekly-work' in path.parts:B.count('input_bytes',size)
    return json.loads(path.read_text(encoding='utf-8-sig'))

def run(cmd):
    meter=B.current()
    timeout=min(55,meter.remaining()) if meter else 55
    try:
        return subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,encoding='utf8',
            env={**os.environ,'PYTHONUTF8':'1'},check=True,timeout=timeout).stdout
    except subprocess.TimeoutExpired:
        B.check()
        raise

def fetch(issue):
    calls={'weekly':[*PY,HERE/'fetch_trending.py','--since','weekly']}
    for k in ('new','active'):
        calls[k]=[*PY,HERE/'search_public.py','--date',issue,'--mode',k]
    return B.collect(calls,run,lambda k,p:source_ok(k,p,day(issue)))

def digest(plan):
    return hashlib.sha256(json.dumps(plan,sort_keys=True).encode()).hexdigest()

def seal(plan):
    # A frozen manifest allows local selection without resending private signals.
    # Like the ordinary draft checksum, this guards edits, not malicious forgery.
    if 'manifest' in plan:plan=dict(plan,items=[])
    return digest({k:v for k,v in plan.items() if k not in ('edit','source_id')})

def verify_draft(plan):
    if plan.get('personal') is not False or (plan.get('edition')=='practice' and not plan.get('session')):
        raise ValueError('仅支持公开探索或临时自述')
    if 'manifest' in plan:
        if 'catalog' in plan:raise ValueError('请先完成离线需求匹配')
        items=plan['items']
        hashes=set(plan['manifest'])
        if (plan.get('session') is not True or plan.get('edition')!='practice'
                or not isinstance(items,list) or len(items)>12
                or len({r['full_name'].lower() for r in items})!=len(items)
                or any(digest(r) not in hashes for r in items)):
            raise ValueError('本次临时候选不属于公开快照或已改变')
    if plan.get('source_id')!=seal(plan):
        raise ValueError('草稿的数据或来源已改变，请重新采集')

def atomic(path,text,*,replace=False):
    """Same-directory replacement; a new archive must never overwrite another file."""
    path=local(path)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',encoding='utf8',delete=False,newline='\n') as f:
            tmp=Path(f.name)
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        B.check()
        if replace:os.replace(tmp,path)
        else:os.link(tmp,path)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)

@contextmanager
def single_writer():
    # Advisory OS lock released on process exit. Never remove or reuse a legacy lock.
    local(DATA).mkdir(parents=True,exist_ok=True)
    if local(DATA/'weekly.lock').exists():raise ValueError('已有旧版写锁，请人工核实')
    with local(DATA/'weekly.guard').open('a+b') as handle:
        handle.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:raise ValueError('已有写入任务，稍后再检查') from None
        yield

def report_text(path):
    if local(path).stat().st_size>MAX_DRAFT:raise B.Exhausted('周报超出核对上限')
    return path.read_text(encoding='utf8')

def today(issue):
    if day(issue)!=datetime.now(CN).date():raise ValueError('期次必须与上海当天一致')

