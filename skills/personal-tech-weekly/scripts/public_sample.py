"""Optional fixed public practice sample. No inputs from users, tasks, preferences or history."""
import json
import math
from time import monotonic
from urllib.request import Request, build_opener
from urllib.error import HTTPError
from http.client import HTTPException

import evidence
import weekly as W
from edition_rank import capabilities, classify, operations
from edition_store import FAMILY, monday, require, valid_repo
from ranking import REGULAR, at, day, server_day

# Two entries per broad area. Frozen before accepting any task or opening a list.
PUBLIC = (
    'qsv/qsv', 'duckdb/duckdb',
    'amir20/dozzle', 'jesseduffield/lazydocker',
    'PaddlePaddle/PaddleOCR', 'docling-project/docling',
    'vercel-labs/skills', 'modelcontextprotocol/inspector',
    'ggml-org/llama.cpp', 'gorse-io/gorse',
    'slidevjs/slidev', 'QwenAudio/SenseVoice',
)


def collect(date, *, consent=False):
    require(consent is True, '本次固定分类采集需要单独同意')
    W.today(date)
    opener = build_opener(evidence.NoRedirect())
    end = monotonic()+90
    rows, status = [], []
    def get(url, cap):
        left = end-monotonic()
        if left < 1:
            raise TimeoutError()
        request = Request(url, headers={'User-Agent':'Personal-Tech-Weekly',
                                       'Accept':'application/vnd.github+json'})
        with opener.open(request, timeout=min(8,left)) as response:
            require(response.status == 200 and response.geturl() == url)
            raw = response.read(cap)
            stamp = response.headers.get('Date')
            require(len(raw) < cap and server_day(stamp) == day(date))
            return raw,stamp
    for name in PUBLIC:
        try:
            url = evidence.endpoint(name)
            raw,_ = get(url.removesuffix('/readme'), 65536)
            item = json.loads(raw)
            require(item['full_name'].casefold() == name.casefold() and
                    item['html_url']=='https://github.com/'+item['full_name'] and
                    item['archived'] is False and item['fork'] is False and item['private'] is False)
            require(type(item['stargazers_count']) is int and item['stargazers_count'] >= REGULAR)
            require(0 <= (day(date)-at(item['pushed_at'])).days <= 90)
            raw,stamp = get(url,evidence.MAX_BYTES)
            doc = evidence.parse(raw,name,stamp,date,sections=True)
            rows.append((item,doc))
            status.append('ready')
        except HTTPError as exc:
            exc.close()
            status.append('http-'+str(exc.code))
            if exc.code in (401,403,407,429):
                break
        except (OSError,HTTPException) as exc:
            status.append('tls' if 'ssl' in str(exc).lower() or 'certificate' in str(exc).lower() else 'network')
            break
        except (KeyError,ValueError,TypeError,AttributeError,OverflowError,RecursionError):
            status.append('invalid')
    return rows,status


def prepare(date, pairs, seen):
    """Build a separate, explicitly labelled and sealed pool. Never load local history."""
    W.today(date)
    require(0 < len(pairs) <= len(PUBLIC) and 0 < len(seen) <= 15)
    avoid, names = set(), set()
    for ref in seen:
        repo, sep, family = ref.partition(':')
        require(valid_repo(repo) and sep and FAMILY.fullmatch(family))
        names.add(repo.casefold())
        avoid.add(family)
    catalog, used = [], set()
    for item, doc in pairs:
        name = item['full_name']
        require(name in PUBLIC and name not in used and item['html_url']=='https://github.com/'+name)
        used.add(name)
        require(item['archived'] is False and item['fork'] is False and item['private'] is False)
        stars = item['stargazers_count']
        require(type(stars) is int and stars >= REGULAR)
        pushed, created = at(item['pushed_at']), at(item['created_at'])
        require(created<=pushed and 0 <= (day(date)-pushed).days <= 90)
        require(doc['source']==evidence.endpoint(name) and server_day(doc['checked'])==day(date))
        desc = ' '.join((item.get('description') or '').split())[:420]
        row = dict(full_name=name,language=(item.get('language') or '')[:40],topics=item.get('topics',[])[:25],
                   stargazers_count=stars,weekly=None,created=str(created),pushed=str(pushed),
                   sources=['catalog'],description=desc,document=doc)
        _,domains,family = classify(row)
        if name.casefold() in names or family in avoid:
            continue
        caps = capabilities(desc, ' '.join([name,*row['topics']]))+operations(desc)
        if 'sheet' in caps:
            domains.add('数据分析')
        row.update(fresh=False,domains=sorted(domains),cluster=family,exception=None,
                   capabilities=caps,heat=round(min(5,math.log10(1+stars)*.5),2))
        catalog.append(row)
    require(catalog,'没有合格的公开候选')
    plan=dict(date=date,issue=monday(date),edition='practice',personal=False,session=True,
              limit=3,sources=['catalog'],warnings=[],items=catalog,avoid=sorted(avoid),
              edit=dict(lead='',reviews={},entries={},tasks=[]),evidence_required=True,gems=0,
              manifest=[W.digest(r) for r in catalog])
    plan['source_id']=W.seal(plan)
    plan['catalog']=plan.pop('items')
    return plan
