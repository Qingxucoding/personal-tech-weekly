"""Query only public GitHub search metadata. No tokens, gh or local profile access."""
import argparse
import datetime as dt
import json
import re
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date', required=True, type=dt.date.fromisoformat)
    p.add_argument('--mode',choices=['new','active'],default='new')
    p.add_argument('--topic',default='')
    g=p.add_mutually_exclusive_group()
    g.add_argument('--url-only',action='store_true')
    g.add_argument('--stdin',action='store_true')
    args=p.parse_args()
    if args.topic and not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,49}',args.topic):
        p.error('Use one public GitHub topic')
    new=args.mode=='new'
    start=args.date-dt.timedelta(days=6 if new else 29)
    term='created' if new else 'pushed'
    stars='>50' if new else '200..10000'
    query=f'{term}:{start}..{args.date} stars:{stars} archived:false fork:false'
    if args.topic:
        query+=' topic:'+args.topic
    url='https://api.github.com/search/repositories?'+urlencode(dict(q=query,sort='stars',order='desc',per_page=30))
    if args.url_only:
        print(url)
        return
    try:
        if args.stdin:
            data=json.loads(sys.stdin.buffer.read().decode('utf-8-sig'))
            server_date=None
        else:
            with urlopen(Request(url,headers={'User-Agent':'Codex-GitHub-Picks/1.0'}),timeout=20) as r:
                data=json.load(r)
                server_date=r.headers.get('Date')
        if not isinstance(data,dict) or not isinstance(data.get('items'),list):
            sys.exit('No GitHub search result; no data saved.')
    except HTTPError as e:
        sys.exit(f'GitHub Search HTTP {e.code}: no data saved; retry later or use verified Trending data.')
    except (OSError,ValueError) as e:
        sys.exit(f'Search failed: {e}; no data saved.')
    keys='full_name description language topics stargazers_count pushed_at created_at archived fork html_url'.split()
    items=[{k:r.get(k) for k in keys} for r in data['items'] if not r.get('archived') and not r.get('fork') and r.get('description')]
    sys.stdout.reconfigure(encoding='utf8')
    print(json.dumps(dict(source=url,server_date=server_date,incomplete=data.get('incomplete_results'),items=items),ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
