"""Bounded public README collection. Only the public packets and issue date determine requests."""
import base64
import hashlib
from http.client import HTTPException
import json
import re
from time import monotonic
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

import budget as B
from ranking import REGULAR, day, merge, server_day, tags

MAX_DOCS = 3
MAX_BYTES = 128 * 1024
MAX_SECONDS = 24
MAX_TEXT = 12000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _eligible(packets, date):
    """Stable Star order. All policies share the same public eligibility checks."""
    public, _, _ = merge(packets, day(date))
    active = packets.get('active') or {}
    confirmed = {r['full_name'] for r in active.get('items', []) if isinstance(r, dict)
                 and isinstance(r.get('full_name'), str) and r.get('archived') is False
                 and r.get('fork') is False and r.get('html_url') == 'https://github.com/'+r['full_name']}
    for row in sorted(public.values(), key=lambda x: (-(x['stargazers_count'] or 0), x['full_name'].lower())):
        name = row['full_name']
        if ('active' not in row['sources'] or name not in confirmed or not row['pushed']
                or (row['stargazers_count'] or 0) < REGULAR or not row['language']
                or {'awesome-list', 'specification', 'docs'} & set(row['topics'])):
            continue
        domains = tags(' '.join([name, row['description'], *row['topics']]))
        if domains:
            yield name, domains, row['description']


# Fixed public verbs only. Do not derive this vocabulary from a task, user or ranking result.
_PURPOSES = {
    'inspect': r'\b(?:diagnos\w*|inspect\w*|troubleshoot\w*|monitor\w*|audit\w*)\b|排查|诊断|监测|检测|分析',
    'transform': r'\b(?:convert\w*|merg\w*|combin\w*|updat\w*|refresh\w*|replac\w*|extract\w*)\b|转换|合并|更新|替换|提取',
    'optimize': r'\b(?:reduce\w*|quantization|offload\w*|compress\w*|accelerat\w*)\b|降低|压缩|加速|量化',
    'learn': r'\b(?:lessons?|tutorials?|exercises?|courses?|practice)\b|教程|练习|课程',
    'organize': r'\b(?:organiz\w*|catalog\w*|index\w*|searchable|synchroniz\w*)\b|整理|管理|索引|检索',
    'build': r'\b(?:generat\w*|deploy\w*|automat\w*|render\w*|export\w*)\b|生成|部署|自动化|渲染|导出',
}


def _purpose(description):
    # A hint for public sampling, never a substitute for reading usage and limitations.
    from edition_rank import NEGATIVE, statements
    for clause in statements(description):
        if not tags(clause) or NEGATIVE.search(clause):
            continue
        for category, pattern in _PURPOSES.items():
            if re.search(pattern, clause, re.I | re.ASCII):
                return category
    return None


def targets(packets, date, *, policy='classic', public_seen=()):
    """A fixed public policy is chosen before any local task scoring or exclusions."""
    if policy not in ('classic', 'purpose'):
        raise ValueError('invalid evidence policy')
    used, purposes = set(), set()
    # Only the explicitly public edition, never local history or private exclusions.
    skip = {name.lower() for name in public_seen}
    rows = [r for r in _eligible(packets, date) if r[0].lower() not in skip]
    if policy == 'purpose' and rows:
        # Keep the most popular eligible project. Prefer new use cases for the other slots.
        ranked = [(name, domains, _purpose(desc)) for name, domains, desc in rows]
        while ranked:
            i = 0 if not used else min(range(len(ranked)), key=lambda n:
                (not ranked[n][2], ranked[n][2] in purposes, n))
            name, domains, purpose = ranked.pop(i)
            used.update(domains)
            if purpose:
                purposes.add(purpose)
            yield name
            ranked = [r for r in ranked if r[1] - used]
        return
    for name, domains, _ in rows:
        if not domains - used:
            continue
        used.update(domains)
        yield name


def endpoint(name):
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100}', name) or name.split('/')[1] in ('.', '..'):
        raise ValueError('invalid repository')
    return 'https://api.github.com/repos/'+name+'/readme'


_SECTION = re.compile(
    r' {0,3}#{1,6}[ \t]+(?:usage|quick[ -]?start|getting started|examples?|'
    r'how to use|使用方法|用法|快速开始|快速上手|使用示例|示例)[ \t#]*$', re.I)
_FENCE = re.compile(r' {0,3}([\x60]{3,}|~{3,})(.*)')
GAP = '〔中间部分已省略，以下为同一文档的后段摘录〕'


def _excerpt(text):
    """Reserve up to a quarter for a late usage section, preserving complete lines."""
    head = text[:MAX_TEXT]
    if len(text) <= MAX_TEXT:
        return head, None
    lines = text.splitlines(keepends=True)
    offset, fence = 0, ''
    for index, line in enumerate(lines):
        mark = _FENCE.fullmatch(line.rstrip('\r\n'))
        if mark:
            token, rest = mark.groups()
            if not fence:
                fence = token
            elif token.startswith(fence) and not rest.strip():
                fence = ''
        elif not fence and _SECTION.fullmatch(line.rstrip('\r\n')):
            # Never displace an earlier usage section to keep a later example.
            if offset < MAX_TEXT:
                return head, None
            end = index
            room = MAX_TEXT//4
            while end < len(lines) and len(lines[end]) <= room:
                room -= len(lines[end])
                end += 1
            if not any(x.strip() and not x.lstrip().startswith('#') for x in lines[index+1:end]):
                return head, None
            tail = ''.join(lines[index:end])
            space = MAX_TEXT - len(tail) - len(GAP) - 1
            keep = 0
            while keep < index and len(lines[keep]) <= space:
                space -= len(lines[keep])
                keep += 1
            prefix = ''.join(lines[:keep])
            if not prefix.strip():
                return head, None
            return prefix+GAP+'\n'+tail, dict(gap_line=keep+1, source_start=index+1, source_end=end)
        offset += len(line)
    return head, None


def parse(raw, name, stamp, date, *, sections=False):
    obj = json.loads(raw)
    if (server_day(stamp) != day(date) or not isinstance(obj, dict) or obj.get('type') != 'file'
            or obj.get('encoding') != 'base64' or not isinstance(obj.get('content'), str)
            or not isinstance(obj.get('path'), str)
            or not re.fullmatch(r'(?i)(?:(?:\.github|docs)/)?readme(?:\.[a-z0-9]+)?', obj['path'])):
        raise ValueError('invalid metadata')
    src = base64.b64decode(''.join(obj['content'].split()), validate=True)
    blob = hashlib.sha1(b'blob '+str(len(src)).encode()+b'\0'+src, usedforsecurity=False).hexdigest()
    if type(obj.get('size')) is not int or len(src) != obj['size'] or blob != obj.get('sha'):
        raise ValueError('incomplete content')
    text = src.decode('utf-8-sig')
    if not text[:MAX_TEXT].strip() or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069]', text):
        raise ValueError('unsupported document')
    # Untrusted data. Never interpret commands, HTML or links, even when the blob is intact.
    excerpt, span = _excerpt(text) if sections else (text[:MAX_TEXT], None)
    doc = dict(source=endpoint(name), checked=stamp, path=obj['path'], blob=blob, archived=False, fork=False,
               text=excerpt, truncated=len(text)>MAX_TEXT)
    if span:
        doc['excerpt'] = span
    return doc


def collect(packets, date, *, policy='classic', sections=False, public_seen=()):
    meter = B.current()
    if not meter:
        raise ValueError('missing public budget')
    docs = {}
    for key in ('doc_requests','doc_bytes','doc_ready','doc_paused'):
        B.count(key, 0)
    if any(v['status'] in ('rate','access','proxy','timeout','backoff') for k,v in meter.sources.items() if k!='weekly'):
        B.count('doc_paused', 1)
        return docs
    opener = build_opener(NoRedirect())
    deadline = monotonic()+MAX_SECONDS
    sent = received = 0
    for name in targets(packets, date, policy=policy, public_seen=public_seen):
        if sent >= MAX_DOCS:
            break
        left = min(meter.remaining(), deadline-monotonic())
        space = meter.limit['kib']*1024-meter.counts.get('collector_bytes',0)-received
        if left <= 1 or space < MAX_BYTES:
            B.count('doc_paused', 1)
            break
        try:
            url = endpoint(name)
            req = Request(url, headers={'User-Agent':'Personal-Tech-Weekly','Accept':'application/vnd.github+json'})
            sent += 1
            with opener.open(req, timeout=min(8,left)) as response:
                if response.status != 200 or response.geturl() != url:
                    raise ValueError('unexpected response')
                raw = response.read(MAX_BYTES)
                received += len(raw)
                if monotonic() >= deadline:
                    B.count('doc_paused', 1)
                    break
                if len(raw) >= MAX_BYTES:
                    raise ValueError('document budget')
                docs[name] = parse(raw, name, response.headers.get('Date'), date, sections=sections)
        except HTTPError as exc:
            exc.close()
            if exc.code in (401,403,407,429):
                B.count('doc_paused', 1)
                break
        except (OSError, HTTPException):
            B.count('doc_paused', 1)
            break
        except (ValueError, TypeError, AttributeError, OverflowError, RecursionError):
            continue
        finally:
            B.count('doc_requests', sent)
            B.count('doc_bytes', received)
            B.count('doc_ready', len(docs))
    return docs


def _valid_excerpt(doc, lines):
    if 'excerpt' not in doc:
        return GAP not in lines
    span = doc['excerpt']
    if not isinstance(span, dict) or doc.get('truncated') is not True:
        return False
    gap, start, end = (span.get(k) for k in ('gap_line','source_start','source_end'))
    return (all(type(n) is int for n in (gap, start, end)) and
            1 < gap < len(lines) and gap < start < end <= MAX_BYTES and
            end-start+1 == len(lines)-gap and lines[gap-1] == GAP and lines.count(GAP) == 1 and
            bool(_SECTION.fullmatch(lines[gap])))


def decision(row, review, date):
    """An editor must explicitly cite pre-collected text. No automatic factual judgement."""
    doc = row.get('document')
    if (not doc or not ('active' in row['sources'] or row['sources']==['catalog']) or doc.get('source') != endpoint(row['full_name']) or server_day(doc['checked']) != day(date)
            or doc.get('archived') is not False or doc.get('fork') is not False
            or not row.get('pushed') or not 0 <= (day(date)-day(row['pushed'])).days <= 90):
        return 'missing'
    audit = review.get('audit')
    if not isinstance(audit, dict) or audit.get('blob') != doc['blob']:
        return 'missing'
    # Each citation identifies a concrete line of the frozen excerpt, never an external URL.
    lines = doc['text'].splitlines()
    refs = [audit.get(key) for key in ('feature_line','setup_line','usage_line')]
    if (not _valid_excerpt(doc, lines) or
            any(type(i) is not int or not 1 <= i <= len(lines) or lines[i-1] == GAP
                or len(lines[i-1].strip()) < 5 for i in refs) or len(set(refs)) < 2):
        return 'missing'
    if audit.get('cost') not in ('within','over') or audit.get('path') not in ('usable','example-only','unavailable'):
        return 'missing'
    if audit['cost'] != 'within' or audit['path'] != 'usable':
        return 'rejected'
    if any(not isinstance(audit.get(key),str) or not audit[key].strip() or len(audit[key])>160
           for key in ('dependencies','cost_basis','limitation')):
        return 'missing'
    return 'ok'
