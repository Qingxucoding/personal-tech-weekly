"""Offline, explicit two-skill lifecycle. All changes require --apply."""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import os
import shutil
import stat
import tempfile

ROOT = Path(__file__).resolve().parent
VERSION = '0.1.0-beta.8.1'
COMMON = ('SKILL.md', 'LICENSE', 'agents/openai.yaml')
FILES = {
    'personal-tech-weekly': COMMON + ('LICENSE.github-picks', 'LICENSE.DSkills', 'THIRD_PARTY_NOTICES.md') +
    tuple('references/'+name+'.md' for name in ('actions','editions','operations','practice')) +
    tuple('scripts/'+name for name in (
        'budget.py','desk.py','demand.py','edition_demo.py','edition_rank.py','edition_store.py','editions.py',
        'evidence.py','fetch_trending.py','illustrations.py','manual.py','practice_card.py','private-preview.cjs',
        'ranking.py','report.py','sample.py','search_public.py','weekly.py','public_sample.py')),
    'codex-progress-review': COMMON + ('scripts/weekly.cjs','scripts/manual.cjs','scripts/scan.cjs',
        'scripts/contracts.cjs','scripts/session.cjs','scripts/topics.cjs','references/desktop.md'),
}
MARK = '.ptw-managed.json'


def require(ok, message='目录不符合管理清单，已停止'):
    if not ok:
        raise ValueError(message)


def safe(path):
    # Do not follow junctions, including those on Windows before Python 3.12.
    for part in (*reversed(path.parents), path):
        require(part.name != '..', '请提供不含上级跳转的路径')
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        require(not stat.S_ISLNK(info.st_mode) and not
                getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                '路径包含链接或重定向，已停止')
        require(stat.S_ISDIR(info.st_mode) or
                (stat.S_ISREG(info.st_mode) and info.st_nlink == 1), '拒绝特殊文件或硬链接')
    return path


def digest(file):
    require(safe(file).is_file() and file.stat().st_size <= 2**20)
    return hashlib.sha256(file.read_bytes()).hexdigest()


def manifest(name):
    base = ROOT/'skills'/name
    return dict(product='personal-tech-weekly', version=VERSION, skill=name,
                files={rel:digest(base/rel) for rel in FILES[name]})


def check(base, name):
    marker = safe(base/MARK)
    require(marker.is_file(), '发现非本工具管理的同名 Skill，请先独立备份并移出目标目录')
    require(marker.stat().st_size <= 16384)
    doc = json.loads(marker.read_text('utf8'))
    require(isinstance(doc, dict) and doc.get('product') == 'personal-tech-weekly'
            and doc.get('skill') == name and isinstance(doc.get('version'), str)
            and isinstance(doc.get('files'), dict))
    files = doc['files']
    require(set(COMMON) <= files.keys() <= set(FILES[name]))
    expected = {MARK, *files, *(str(Path(f).parent) for f in files if '/' in f)}
    todo = [base]
    while todo:
        for child in todo.pop().iterdir():
            rel = child.relative_to(base).as_posix()
            require(rel in expected, '发现额外文件，已停止。请先检查并单独备份')
            expected.remove(rel)
            if safe(child).is_dir():
                require(rel not in files and rel != MARK)
                todo.append(child)
            elif rel != MARK:
                require(rel in files and digest(child) == files[rel], '本地文件已修改，保留现状')
    require(not expected, '安装文件有缺失，已停止')
    return doc


def preflight(target, action):
    require(safe(target).is_dir(), '请先创建独立的目标 skills 目录')
    actual = target.resolve()
    require(actual != ROOT and ROOT not in actual.parents and actual not in ROOT.parents,
            '目标与发行源码目录不能嵌套')
    old = {}
    for name in FILES:
        base = safe(target/name)
        require(not ROOT.is_relative_to(base.resolve()), '目标不能包含管理工具')
        if action == 'install':
            require(not base.exists(), '同名 Skill 已存在，不覆盖')
        else:
            old[name] = check(base, name)
    if action != 'uninstall':
        for name in FILES:
            manifest(name)
    return old


@contextmanager
def lock(target):
    path = target/'.ptw-lock'
    path.mkdir()
    try:
        yield
    finally:
        path.rmdir()


def manage(action, target, apply=False):
    require(action in ('install','upgrade','uninstall','verify'))
    target = Path(target).absolute()
    require('..' not in target.parts, '请提供不含上级跳转的路径')
    old = preflight(target, action)
    if action == 'verify':
        require(all(old[n] == manifest(n) for n in FILES), '目标与当前发行包不一致')
        return '两个入口与本发行包一致'
    if not apply:
        return '预检通过，未写入。加 --apply 才执行'
    with lock(target):
        old = preflight(target, action)
        work = Path(tempfile.mkdtemp(prefix='.ptw-', dir=target))
        moved, placed = [], []
        cleanup = True
        try:
            if action != 'uninstall':
                for name in FILES:
                    new = work/'new'/name
                    doc = manifest(name)
                    for rel in FILES[name]:
                        dest = new/rel
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(ROOT/'skills'/name/rel, dest)
                    (new/MARK).write_text(json.dumps(doc, sort_keys=True), encoding='utf8')
                    require(check(new, name) == doc)
            (work/'old').mkdir()
            try:
                for name in old:
                    require(check(target/name, name) == old[name])
                    (target/name).rename(work/'old'/name)
                    moved.append(name)
                if action != 'uninstall':
                    for name in FILES:
                        require(not safe(target/name).exists())
                        (work/'new'/name).rename(target/name)
                        placed.append(name)
                        require(check(target/name, name) == manifest(name))
                for name in moved:
                    require(check(work/'old'/name, name) == old[name])
            except BaseException:
                cleanup = False
                for name in reversed(placed):
                    (target/name).rename(work/'new'/name)
                for name in reversed(moved):
                    require(not safe(target/name).exists(), '回退遇阻，保留 .ptw- 暂存目录')
                    (work/'old'/name).rename(target/name)
                cleanup = True
                raise
        finally:
            if cleanup:
                require(safe(work).resolve().parent == target.resolve() and work.name.startswith('.ptw-'))
                shutil.rmtree(work)
    return '操作完成'


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=['install','upgrade','uninstall','verify'])
    cli.add_argument('--target', type=Path, required=True, help='已存在的独立 skills 父目录')
    cli.add_argument('--apply', action='store_true', help='执行安装、升级或卸载，默认只预检')
    args = cli.parse_args()
    try:
        print(manage(args.action, args.target, args.apply))
    except ValueError as error:
        cli.exit(1, str(error)+'\n')
    except OSError:
        cli.exit(1, '文件操作失败。检查权限、目录占用、锁及 .ptw- 暂存目录，先核对备份。\n')
