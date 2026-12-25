"""Read-only public GitHub Trending collector. Output a snapshot on stdout."""
import argparse
import html
import json
import re
import sys
import time
from http.client import IncompleteRead
from datetime import datetime, timezone, timedelta
from urllib.parse import quote
from urllib.request import Request, urlopen

def clean(s):
    return ' '.join(html.unescape(re.sub(r'<[^>]*>', ' ', s)).split())

def parse(page, since):
    periods = {'weekly': 'this week', 'daily': 'today', 'monthly': 'this month'}
    results = {}
    def field(pattern, row):
        m = re.search(pattern, row, re.I | re.S)
        return clean(m[1]) if m else ''
    for row in re.findall(r'<article\b[^>]*>(.*?)</article>', page, re.S|re.I):
        header = field(r'(<h2\b.*?</h2>)', row)
        if not header:
            continue
        name = field(r'<h2\b[^>]*>.*?<a\b[^>]*\bhref="/([a-z0-9_.-]+/[a-z0-9_.-]+)"', row)
        if not name:
            raise ValueError('Unexpected repository heading; check GitHub layout')
        total = field(r'<a\b[^>]*href="/'+re.escape(name)+r'/stargazers"[^>]*>(.*?)</a>', row)
        delta = field(r'\b([\d,]+)\s+stars?\s+'+periods[since]+r'\b',clean(row))
        results[name.casefold()] = dict(name=name, url='https://github.com/'+name,
            desc=field(r'<p\b[^>]*>(.*?)</p>', row),
            lang=field(r'<span\b[^>]*itemprop="programmingLanguage"[^>]*>(.*?)</span>', row),
            stars=int(total.replace(',','')) if total else None,
            today_stars=int(delta.replace(',','')) if delta else None)
    if not results or all(r['today_stars'] is None for r in results.values()):
        raise ValueError('No matching period data; do not write a snapshot')
    return list(results.values())

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--since', choices=['weekly','monthly','daily'], default='weekly')
    p.add_argument('--lang',default='')
    p.add_argument('--stdin',action='store_true',help='Parse UTF-8 HTML from the same URL via stdin')
    a=p.parse_args()
    if a.lang and not re.fullmatch(r'[a-zA-Z0-9+#_.-]+', a.lang):
        p.error('Invalid language')
    url='https://github.com/trending'+('/'+quote(a.lang) if a.lang else '')+'?since='+a.since
    if a.stdin:
        data=parse(sys.stdin.buffer.read().decode('utf-8-sig'),a.since)
        server_date=None
    for attempt in range(0 if a.stdin else 2):
        try:
            with urlopen(Request(url,headers={'User-Agent':'GitHub-Weekly-Review/1.0'}),timeout=20) as resp:
                data=parse(resp.read().decode('utf8'),a.since)
                server_date=resp.headers.get('Date')
            break
        except (OSError, IncompleteRead, ValueError) as exc:
            if attempt:
                sys.exit(f'Trending failed: {exc}; no snapshot written.')
            time.sleep(5)
    sys.stdout.reconfigure(encoding='utf8')
    print(json.dumps(dict(source=url,since=a.since,lang=a.lang,server_date=server_date,
        fetched_at=datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds'),
        repos=data),ensure_ascii=False,indent=2))

if __name__ == '__main__':
    main()
