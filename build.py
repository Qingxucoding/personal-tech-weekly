"""Build a deterministic source ZIP from explicit distribution paths only."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo
from manage import ROOT, FILES, VERSION, require, safe, digest

NAME = 'personal-tech-weekly-' + VERSION
EXTRA = ('.gitignore', '.gitattributes', 'README.md', 'LICENSE', 'PRIVACY.md', 'RELEASE.md',
         'manage.py', 'build.py', 'tests/test_beta.py', 'tests/manual.test.cjs','tests/session.test.cjs','tests/test_desk.py',
         'tests/test_demand.py','tests/topics.test.cjs')


def archive():
    paths = list(EXTRA) + ['skills/'+n+'/'+f for n, files in FILES.items() for f in files]
    output = BytesIO()
    with ZipFile(output, 'w') as z:
        for rel in sorted(paths):
            src = ROOT/rel
            digest(src)
            data = src.read_bytes().replace(b'\r\n', b'\n')
            data.decode('utf8')
            info = ZipInfo(NAME+'/'+rel, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    return output.getvalue()


def build(folder):
    folder = safe(Path(folder).absolute())
    folder.mkdir(exist_ok=True, parents=True)
    data = archive()
    dest = folder/(NAME+'.zip')
    checksum = sha256(data).hexdigest()
    for path, body in [(dest, data), (dest.with_suffix('.zip.sha256'),
                                     (checksum+'  '+dest.name+'\n').encode())]:
        if safe(path).exists():
            require(path.is_file() and path.read_bytes()==body, '输出内容不同，请用空目录或新版本')
        else:
            with path.open('xb') as out:
                out.write(body)
    return checksum


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', default=ROOT/'dist', type=Path)
    print(build(parser.parse_args().out))
