"""Read one manual request only after a public pool is available. Counts only."""
import argparse
from datetime import datetime
import getpass
import json
import os
import shutil
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path
from ranking import CN
import weekly as W

MATCHER = W.HERE.parents[1] / 'codex-progress-review' / 'scripts' / 'manual.cjs'


class ManualParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '参数无效，请查看 --help。不要把自述放入命令参数。\n')


def synthetic():
    from sample import packets, DATE
    from edition_rank import pool
    # The ranking code reads relative public history, even for fixed samples.
    with tempfile.TemporaryDirectory() as tmp:
        previous = Path.cwd()
        try:
            os.chdir(tmp)
            plan = pool(packets(), DATE, 'practice', {}, [], False, {}, session=True, snapshot=True)
        finally:
            os.chdir(previous)
    plan['catalog'] = plan.pop('items')
    return plan


def collect(seen):
    cmd = [*W.PY, W.HERE/'editions.py', 'plan', '--edition', 'practice', '--pool',
           '--date', str(datetime.now(CN).date())]
    for public in seen:
        cmd.extend(['--seen', public])
    result = subprocess.run(cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=100)
    return json.loads(result.stdout)


def read_request():
    if sys.stdin.isatty():
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            text = getpass.getpass('本地自述（不回显，回车结束） ')
    else:
        raw = sys.stdin.buffer.read(4097)
        if len(raw) > 4096:
            raise ValueError()
        text = raw.decode('utf-8-sig')
    if len(text.encode()) > 4096:
        raise ValueError()
    return text


def main():
    parser = ManualParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--demo', action='store_true', help='离线合成池与合成需求')
    source.add_argument('--offline', action='store_true', help='合成池与一次手动自述')
    source.add_argument('--public', action='store_true', help='先采集公开数据，再接收一次自述')
    parser.add_argument('--seen', action='append', default=[], help='同周已公开的仓库与功能族')
    args = parser.parse_args()
    node = shutil.which('node')
    if not node or not MATCHER.is_file():
        sys.exit('需要 Node.js 和同级的 codex-progress-review。')
    if args.seen and not args.public:
        sys.exit('仅公开池接受同周清单。')
    try:
        pool = collect(args.seen) if args.public else synthetic()
    except (ValueError, OSError, subprocess.SubprocessError):
        sys.exit('候选池不可用，已在读取自述前停止。请检查公开来源、网络或同周归档。')
    if not pool['catalog']:
        sys.exit('候选池为空，未读取自述。')
    text = '我需要给论文绘制图表，请推荐工具。' if args.demo else read_request()
    packet = json.dumps(dict(pool=pool, text=text), ensure_ascii=False).encode()
    result = subprocess.run([node, MATCHER], input=packet, capture_output=True, check=True, timeout=15)
    summary = json.loads(result.stdout)
    summary.update(synthetic_pool=not args.public, sources=pool['sources'], warnings=pool['warnings'])
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    try:
        main()
    except (OSError, ValueError, EOFError, KeyboardInterrupt, getpass.GetPassWarning, subprocess.SubprocessError):
        sys.exit('输入或本地匹配中止。')
