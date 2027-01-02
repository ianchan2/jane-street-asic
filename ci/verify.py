"""Check a clean Atlas release. Python 3.10+, standard library only."""
import argparse
import hashlib
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import posixpath
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
TOP = 'tt_um_ianchan2_proto'
REPLAYS = ('replay.py', 'check_io.py', 'check_cold.py', 'check_catalogue.py')
FROZEN = {
    'guide/gds_render.png': '3aa87403abe2b0fb4c9b62e0b6f536644d4aa348daabef16717f3eb355675c55',
    'evidence/layout.json': '54d8ed6683aa55b8cb6a5a4a053d9c8dfa99832dbb6f2f40692f60c47f5286d1',
    'evidence/checks.json': '03c8707444017324f4a895fae10b759543a16649f32cc795a83eb75f8eb96126',
    'evidence/precheck.json': '14cb091a15ba0924ef415617b3ec63ec8a329ef6f1d279e8caba6bc68b3e60a7',
    'evidence/design.json': '8a8d40e8bccc4c30ce5ebae35f0f0a5caf016db4f45c68a515ad948ce0ae57a3',
}
LOCAL = re.compile(rb'file:/{2}|/(?:Users|home|Volumes|private)/|[A-Za-z]:[\\/]Users[\\/]', re.I)


def need(ok, message):
    if not ok:
        raise ValueError(message)


def snapshot():
    files = {}

    def walk(directory):
        for path in directory.iterdir():
            name = path.relative_to(ROOT).as_posix()
            if name == '.git':
                continue
            need(not path.is_symlink() and re.fullmatch(r'[a-zA-Z0-9_./+-]+', name), 'unsafe path ' + name)
            if path.is_dir():
                walk(path)
            else:
                need(path.is_file(), 'non-file ' + name)
                data = path.read_bytes()
                need(not LOCAL.search(data), 'absolute local reference in ' + name)
                files[name] = hashlib.sha256(data).hexdigest()

    walk(ROOT)
    return files


def manifest(files):
    return ''.join(f'{files[n]}  {n}\n' for n in sorted(files) if n != 'SHA256SUMS')


def evidence(files):
    def read(name):
        return json.loads((ROOT / 'evidence' / (name + '.json')).read_bytes())

    for name, digest in FROZEN.items():
        need(files.get(name) == digest, 'stale physical record ' + name)
    layout = read('layout')['files']
    design = read('design')
    precheck = read('precheck')
    for name, digest in {**layout, **design['sources'], 'evidence/precheck.xml': precheck['result']}.items():
        need(files.get(name) == digest, 'frozen input changed ' + name)
    need(precheck['geometry'] == files[f'physical/{TOP}.gds'], 'precheck geometry')
    need(design['netlist'] == files['physical/gates.v'], 'gate netlist')
    info = (ROOT / 'info.yaml').read_text(encoding='utf-8')
    for key, value in [('top_module', f'"{TOP}"'), ('tiles', '"8x4"'), ('clock_hz', '90000000')]:
        need(re.findall(rf'^  {key}: (.*)$', info, re.M) == [value], 'metadata ' + key)
    rtl = sorted(k for k in design['sources'] if k.startswith('src/'))
    need(sorted('src/' + n for n in re.findall(r'^    - "([^"]+)"$', info, re.M)) == rtl, 'source list')
    for name in ('LICENSE', 'README.md', 'docs/info.md', 'docs/method.md', 'simulate.py', *REPLAYS):
        need(name in files, 'missing ' + name)


class Page(HTMLParser):
    def __init__(self, name):
        super().__init__()
        self.ids, self.links = set(), []
        text = (ROOT / name).read_text(encoding='utf-8')
        if name.endswith('.md'):
            text = re.sub(r'^\x60{3}[^\n]*\n.*?^\x60{3}[^\n]*$', '', text, flags=re.M | re.S)
            for title in re.findall(r'^#{1,6} +(.+)$', text, re.M):
                stem = re.sub(r'[^\w -]', '', title.lower()).replace(' ', '-')
                anchor, n = stem, 0
                while anchor in self.ids:
                    n += 1
                    anchor = f'{stem}-{n}'
                self.ids.add(anchor)
            self.links += re.findall(r'\]\(<?([^\s)>]+)>?(?:\s+"[^"]*")?\)', text)
            self.links += re.findall(r'^\[[^\]]+\]:\s*<?([^\s>]+)', text, re.M)
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == 'id':
                self.ids.add(value)
            if key in ('href', 'src', 'xlink:href') and value:
                self.links.append(value)


def links(files):
    pages = {n: Page(n) for n in sorted(files) if n.endswith(('.md', '.html', '.svg'))}
    count = 0
    for name, page in pages.items():
        for link in page.links:
            url = urlsplit(link)
            if url.scheme in ('http', 'https', 'mailto', 'data'):
                continue
            path = unquote(url.path)
            dest = posixpath.normpath(posixpath.join(posixpath.dirname(name), path)) if path else name
            need(not (url.scheme or url.netloc) and dest in files, f'bad target in {name} → {link}')
            if url.fragment and dest in pages:
                need(unquote(url.fragment) in pages[dest].ids, f'bad anchor in {name} → {link}')
            count += 1
    return count


def run(*args):
    subprocess.run([sys.executable, '-IB', *args], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', action='store_true', help='print proposed SHA256SUMS for review')
    parser.add_argument('--replay', action='store_true', help='check the guide and replay the archived trace suites')
    parser.add_argument('--kit', type=Path, help='also run Icarus on peers with this IHP libs.ref')
    parser.add_argument('--bin', type=Path, help='directory with iverilog and vvp')
    opts = parser.parse_args()
    if (opts.manifest and (opts.replay or opts.kit)) or (opts.bin and not opts.kit):
        parser.error('choose manifest or verification, and supply --kit with --bin')
    before = snapshot()
    evidence(before)
    notice = (ROOT/'NOTICE').read_text()
    need(notice in (ROOT/'docs/credits.md').read_text(), 'detached notice mismatch')
    guide = unescape((ROOT/'Atlas.html').read_text())
    need(notice in guide, 'missing guide notice')
    need((ROOT/'LICENSE').read_text().strip() in guide, 'missing guide license')
    count = links(before)
    if opts.manifest:
        # A workflow or linked source can change without a Markdown edit.
        # Never seal an old copy of that source into a new release inventory.
        subprocess.run([sys.executable, '-IB', 'guide/build.py', '--check'],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        sys.stdout.write(manifest(before))
        return
    need((ROOT / 'SHA256SUMS').read_bytes() == manifest(before).encode(), 'file list or digest mismatch')
    print(f'{len(before)-1} files, {count} local links. Frozen layout and source records match.', flush=True)
    try:
        if opts.replay:
            for script in REPLAYS:
                run(script)
            run('check_catalogue.py', '--packets')
            run('ci/pins.py', '--list')
            run('test/test_first_program.py')
            run('test/test_react.py')
            run('evidence/check_markers.py')
            run('examples/extensions/eeprom/sensitivity.py')
            run('test/switch_raw.py')
            run('test/delta/case.py')
            run('test/max31855/read.py')
            for name in ('pace', 'draw', 'spill', 'recordings', 'interop', 'continuity', 'bridge',
                         'field', 'learn', 'infer', 'ring', 'round', 'shadow', 'adc', 'react', 'observed', 'hidden', 'fresh'):
                run(f'test/{name}/case.py')
            for test in ('sensitivity','word_model','test_decode_b'):
                run('examples/extensions/switch/'+test+'.py')
            run('experiments/loader/replay.py', '.', '--read', 'experiments/loader/records')
            run('test/phase.py')
            run('test/checksum.py')
            run('examples/extensions/fsk_rx/review.py')
            run('collection.py', 'verify')
            run('collection.py', '--set', '4', 'verify')
            run('test/set4/check.py')
            run('guide/live_figure.py', '--check')
            run('test/fresh/sensitivity.py')
            run('test/pace/propagation.py')
            run('test/observed/settle.py')
            run('timed/check.py')
            run('timed/test_edges.py')
            run('timed/pairs.py')
            run('timed/extend.py', 'both', '--saved')
            run('timed/test_extend.py')
            run('timed/turns.py')
            run('timed/enum_bus.py')
            run('test/formal/run.py', '--check')
            run('test/mutation/run.py', '--check')
            run('test/headers.py')
            run('hardening/repair/test_compare.py')
            run('examples/extensions/fsi/case.py', 'model')
            run('examples/extensions/fsi/test_observer.py')
            run('examples/extensions/ledger/test_monitor.py')
            run('examples/extensions/ledger/predict.py')
            run('examples/extensions/ledger/probes.py', 'examples/extensions/ledger/vectors.json')
            run('timed/terminal.py')
            run('guide/build.py', '--check')
            folder = ROOT / 'examples/extensions'
            for entry in ('history', 'prediction_check'):
                run(str(folder / 'ibus' / (entry + '.py')))
            for case in sorted(folder.glob('*/case.py')):
                run(str(folder / 'run.py'), case.parent.name)
            run(str(folder / 'ibus' / 'observe.py'))
        if opts.kit:
            extra = ['--bin', opts.bin.resolve(strict=True)] if opts.bin else []
            with tempfile.TemporaryDirectory() as temp:
                run('simulate.py', 'peers', Path(temp) / 'peers', '--model', 'both',
                    '--kit', opts.kit.resolve(strict=True), *extra)
    finally:
        need(snapshot() == before, 'verification changed the tree')


if __name__ == '__main__':
    main()
