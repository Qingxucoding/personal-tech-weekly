"""Offline discovery and rendering of editor-reviewed, same-repository image links."""
import argparse
import json
import re
import sys
from edition_store import valid_repo
from report import plain

# Deliberately narrow syntax. This is a candidate list, not a Markdown renderer.
REF = re.compile(r"""!\[[^\]\n]{0,240}\]\(\s*([^\s)]+)|<img\b[^>]{0,512}?\ssrc\s*=\s*["']([^"']+)["']""", re.I)
DECORATION = re.compile(r'(?:^|[/_.-])(?:logos?|icons?|favicons?|badges?|sponsors?|avatars?|'
                        r'banners?|shields?|contributors?|starchart|star[-_]?history)(?:$|[/_.-])',re.I)
EXT = re.compile(r'\.(?:png|jpe?g|webp|gif)$',re.I)


def safe_path(path):
    return (isinstance(path,str) and 0<len(path)<=240 and
            all(re.fullmatch(r'\.?[A-Za-z0-9_-][A-Za-z0-9_.@-]*',s) and not s.endswith('.')
                for s in path.split('/')))


def display_path(path):
    return safe_path(path) and EXT.search(path) and not DECORATION.search(path)


def candidates(repo,doc):
    """Root README only. Never follow an image, redirect or page link."""
    if not valid_repo(repo):
        return []
    paths=[]
    for m in REF.finditer(doc):
        path=m[1] or m[2]
        for prefix in ('https://raw.githubusercontent.com/'+repo+'/',
                       'https://github.com/'+repo+'/blob/','https://github.com/'+repo+'/raw/'):
            if path.startswith(prefix):
                ref,_,relative=path[len(prefix):].partition('/')
                path=relative if safe_path(ref) else ''
                break
        path=path.removeprefix('./')
        if display_path(path) and path not in paths:
            paths.append(path)
            if len(paths)>=24:
                break
    return paths


def block(repo,image):
    """A malformed optional illustration never changes text selection or aborts the issue."""
    if not isinstance(image,dict) or not valid_repo(repo) or image.get('repo')!=repo:
        return []
    path,commit,mode=(image.get(k) for k in ('path','commit','mode'))
    score,size,license_path=(image.get(k) for k in ('score','bytes','license'))
    if not (display_path(path) and isinstance(commit,str) and re.fullmatch('[a-f0-9]{40}',commit)
            and mode in ('link','embed') and type(score) is int and 70<=score<=100
            and type(size) is int and size>0 and safe_path(license_path)):
        return []
    try:
        caption=plain(image.get('caption'),40)
    except ValueError:
        return []
    ref=repo+'/blob/'+commit+'/'
    source=f'[{repo} 原图](https://github.com/{ref}{path})'
    license_link=f'[许可说明](https://github.com/{ref}{license_path})'
    gif=path.lower().endswith('.gif')
    if mode=='link' or size>(3 if gif else 1)*1024**2:
        return [f'{caption} · {source} · {license_link}','']
    url=f'https://raw.githubusercontent.com/{repo}/{commit}/{path}'
    return [f'![{caption}]({url})','',f'*{caption}* · {source} · {license_link}','']


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo')
    args=parser.parse_args()
    raw=sys.stdin.buffer.read(524289)
    if len(raw)>524288 or not valid_repo(args.repo):
        parser.error('请提供仓库名和不超过 512 KiB 的根 README')
    print(json.dumps(candidates(args.repo,raw.decode('utf-8-sig'))))
