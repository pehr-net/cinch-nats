"""Fetch Go and nats-server's modules into SOURCES; run neither (steps/fetch.sh).

    fetch-go.py SOURCES

Go is the release nats-server's go.mod names, BSD-3-Clause, from go.dev, held against the SHA-256 that
https://go.dev/dl/?mode=json gives. It goes to SOURCES/go. The modules come from proxy.golang.org as files,
laid out in SOURCES/go-modules as a Go proxy, which GOPROXY=file://... reads. Go checks each against
nats-server's go.sum when it builds.
"""
import hashlib
import re
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

VERSION = '1.27.5'
SHA256 = '174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91'


def get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def size(top):
    return sum(p.stat().st_size for p in top.rglob('*') if p.is_file() and not p.is_symlink())


def go(sources):
    top, done = sources / 'go', sources / 'go' / '.sha256'
    if not done.is_file() or done.read_text() != SHA256:
        blob = get(f'https://go.dev/dl/go{VERSION}.linux-amd64.tar.gz')
        if (found := hashlib.sha256(blob).hexdigest()) != SHA256:
            sys.exit(f'go{VERSION}: SHA-256 {found}, not {SHA256}')
        shutil.rmtree(top, ignore_errors=True)
        part = sources / 'go.tar.gz'
        part.write_bytes(blob)
        with tarfile.open(part) as tar:
            tar.extractall(sources, filter='data')
        part.unlink()
        done.write_text(SHA256)
    print(f'go {VERSION} sha256 {SHA256} {size(top) / 1e6:.0f} MB unpacked')


def modules(sources):
    top = sources / 'go-modules'
    lines = (sources / 'nats-server/go.sum').read_text().split('\n')
    for name, version, _ in (ln.split() for ln in lines if ln):
        version, only_mod = version.removesuffix('/go.mod'), version.endswith('/go.mod')
        # The proxy spells a capital letter as ! and its small one.
        path = re.sub('[A-Z]', lambda m: '!' + m[0].lower(), f'{name}/@v/{version}')
        for kind in ('.mod', '.info') if only_mod else ('.zip',):
            out = top / (path + kind)
            if not out.is_file():
                out.parent.mkdir(parents=True, exist_ok=True)
                blob = get('https://proxy.golang.org/' + path + kind)
                out.write_bytes(blob)
        if not only_mod:
            print(f'module {name} {version} {(top / (path + ".zip")).stat().st_size} bytes')
    print(f'modules: {size(top) / 1e6:.1f} MB')


if __name__ == '__main__':
    at = Path(sys.argv[1]).resolve()
    go(at)
    modules(at)
