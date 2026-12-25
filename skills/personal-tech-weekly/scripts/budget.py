"""Ephemeral, allowlisted measurements. Never record raw text, IDs, errors or paths."""
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic
import json
import re
import sys
import subprocess

_CURRENT=ContextVar('weekly_metrics',default=None)
LIMITS={'seconds':90,'sources':3,'items':10,'kib':1024}
PHASES=('local','collect','evidence','rank','format','draft','archive','record','latest','inspect')
SOURCES=('weekly','new','active')
REASONS={'timeout':'采集超时','rate':'限流','access':'访问受限或限流','invalid':'格式异常',
         'dns':'域名解析失败','connection':'连接失败','tls':'TLS 连接失败',
         'proxy':'代理或隧道连接失败','http':'HTTP 请求失败','collector':'采集脚本不可用',
         'failed':'采集失败','skip':'按预算跳过','backoff':'同接口暂停','stale':'日期或来源不符',
         'empty':'空结果','partial':'结果不完整','oversize':'超过字节预算'}
LABELS={'weekly':'周榜','new':'新建检索','active':'活跃检索','target':'公开专题'}

class Exhausted(ValueError):
    pass

def current():
    return _CURRENT.get()

class Meter:
    def __init__(self,**limits):
        self.limit={**LIMITS,**limits}
        for name,n in self.limit.items():
            if name not in LIMITS or type(n)!=int or not 1<=n<=LIMITS[name]:
                raise ValueError('预算参数超出上限')
        self.start=monotonic()
        self.times={}
        self.sources={}
        self.counts={}
        self.stop=None
        self.stage=None
    def remaining(self):
        left=self.limit['seconds']-(monotonic()-self.start)
        if left<=0:
            self.stop='seconds'
            raise Exhausted('已达到本次执行时间上限')
        return left
    def receive(self,size):
        total=self.counts.get('collector_bytes',0)+size
        self.counts['collector_bytes']=total
        if total>self.limit['kib']*1024:
            self.stop='kib'
            raise Exhausted('已达到采集输出字节上限')
    def snapshot(self,failed=False):
        partial=any(v['status']!='ok' for v in self.sources.values())
        return dict(status='stopped' if failed else 'partial' if partial else 'ok',
            elapsed_ms=round((monotonic()-self.start)*1000),limits=self.limit,
            stages_ms=self.times,sources=self.sources,counts=self.counts,
            stop=self.stop,failed_stage=self.stage if failed else None)

@contextmanager
def session(meter,emit=False):
    token=_CURRENT.set(meter)
    failed=True
    try:
        yield meter
        failed=False
    finally:
        _CURRENT.reset(token)
        if emit:
            print('weekly-metrics: '+json.dumps(meter.snapshot(failed),separators=(',',':')),file=sys.stderr)

def check():
    m=current()
    if m:m.remaining()

@contextmanager
def phase(key):
    if key not in PHASES:raise ValueError('未知阶段')
    m=current()
    if not m:
        yield
        return
    start=monotonic()
    try:
        m.remaining()
        yield
    except BaseException:
        m.stage=key
        raise
    finally:
        m.times[key]=m.times.get(key,0)+round((monotonic()-start)*1000)

def count(key,n):
    meter=current()
    if not meter:return
    if key in ('pending','evidence_missing','review_rejected','review_passed','chosen'):
        # The offline demo reviews two distinct editions in one command.
        meter.counts[key]=meter.counts.get(key,0)+int(n)
    elif key in ('selected','entries','markdown_bytes','input_bytes','plan_bytes',
                 'collector_runs','state_bytes','history_bytes','source_rows',
                 'merged','quality_rejected','repo_excluded','family_excluded',
                 'unmatched','queue_overflow','doc_requests','doc_bytes','doc_ready','doc_paused'):
        meter.counts[key]=int(n)

def category(err):
    if isinstance(err,(subprocess.TimeoutExpired,TimeoutError)):return 'timeout'
    if isinstance(err,ConnectionError):return 'connection'
    if isinstance(err,FileNotFoundError):return 'collector'
    if isinstance(err,subprocess.CalledProcessError):
        # Extract only known signals, not messages supplied by a remote service.
        s=str(err.stderr or '').lower()
        code=re.search(r'\bhttp(?: error)? (\d{3})\b',s)
        if code:
            return {'429':'rate','403':'access','401':'access','407':'proxy'}.get(code[1],'http')
        if 'tunnel connection failed' in s or 'proxyerror' in s:return 'proxy'
        if 'timed out' in s or 'timeout' in s:return 'timeout'
        if any(x in s for x in ('getaddrinfo','name resolution','name or service not known','11001')):return 'dns'
        if any(x in s for x in ('certificate_verify_failed','ssl:','sslerror','tlsv1')):return 'tls'
        if any(x in s for x in ('connection reset','connection refused','10054','10061',
                                'network is unreachable','remote end closed')):return 'connection'
        if '10060' in s:return 'timeout'
        if "can't open file" in s:return 'collector'
        if any(x in s for x in ('unexpected repository heading','no matching period data',
                                'no github search result','expecting value: line')):return 'invalid'
    if isinstance(err,ValueError):return 'invalid'
    return 'failed'

def collect(calls,runner,validate):
    """Serial API calls: a throttled search must not trigger another search."""
    m=current() or Meter()
    result=dict.fromkeys(calls)
    backoff=False
    for index,k in enumerate(calls):
        m.remaining()
        info=m.sources[k]=dict(status='skip',elapsed_ms=0,bytes=0)
        if index>=m.limit['sources']:continue
        if backoff and k!='weekly':
            info['status']='backoff'
            continue
        started=monotonic()
        m.counts['collector_runs']=m.counts.get('collector_runs',0)+1
        try:
            raw=runner(calls[k])
            info['bytes']=len(raw.encode('utf8'))
            m.receive(info['bytes'])
            packet=json.loads(raw)
            field='repos' if k=='weekly' else 'items'
            if not isinstance(packet,dict) or not isinstance(packet.get(field),list):info['status']='invalid'
            elif not validate(k,packet):info['status']='stale'
            else:
                rows=packet[field]
                info['rows']=len(rows)
                info['status']='empty' if not rows else 'partial' if packet.get('incomplete') else 'ok'
                m.counts['source_rows']=m.counts.get('source_rows',0)+len(rows)
                result[k]=packet
        except Exhausted:
            info['status']='timeout' if m.stop=='seconds' else 'oversize'
            raise
        except (OSError,subprocess.SubprocessError,ValueError) as err:
            info['status']=category(err)
            if k!='weekly' and info['status'] in ('rate','access','timeout','proxy'):backoff=True
        finally:
            info['elapsed_ms']=round((monotonic()-started)*1000)
        m.remaining()
    return result

def warnings():
    m=current()
    if not m:return []
    # The public report may be shared. Keep machine/network details in metrics only.
    local={'dns','connection','tls','proxy','http','collector'}
    return [LABELS[k]+'：'+REASONS['failed' if info['status'] in local else info['status']]
            for k,info in m.sources.items() if info['status'] in REASONS]
