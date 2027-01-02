"""TI FSI ping relay and a UART peer. One boot, the same A program throughout."""
from array import array
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT)]
from fixture import Bench, host, join, receive
from observer import observe
from answer import predict

SPAN = 1200
if not __debug__:
    raise SystemExit('Enable Python assertions')


def locked():
    # Preserve the original challenge inventory and pin the current replay inputs.
    assert sha256((HERE/'KIT.sha256').read_bytes()).hexdigest() == '9790d228417dda9b4fe1788afe3fe3b5928c7e244500a4ef92728ba78193cc81'
    replay = {
        'docs/guide.md': '8b9a95040ab5e872848fd444eb68bc563052f3db84e195bf53fce48a305b598d',
        'docs/host.md': '2f5c77b311ce1df8e96f526851734caecbea7f4328fcc581b206829465f4674e',
        'docs/isa.md': '0f325991f031e566a67e7994dc42b0c3473a2fc82e0e27cbd5781f7cde2b78e5',
        'tools/atlas_asm.py': '91ca48fc8ad1fe45cc156e6b632e113cfcfaedd68662817fe6429e160a7725bd',
    }
    for name in ('selection.sha256', 'answer/SHA256SUMS', 'KIT.sha256'):
        manifest = HERE/name
        for line in manifest.read_text().splitlines():
            digest, item = line.split()
            where = ROOT if name == 'KIT.sha256' and item not in ('SPEC.md','vectors.json') else manifest.parent
            if name == 'KIT.sha256':
                digest = replay.get(item, digest)
            assert sha256((where/item).read_bytes()).hexdigest() == digest, item
    task = json.loads((HERE/'vectors.json').read_bytes())
    expected = json.loads((HERE/'answer/expected.json').read_bytes())
    assert expected['words'] == 47
    assert [predict.predict(*case) for case in task['trials']] == expected['trials']
    return list(zip(task['trials'], expected['trials'], strict=True))


def drive(b, start, request):
    name, first, gaps, tag, bad, count = request
    word = list('111110010000' + format(tag,'04b') + '01101111')
    if bad is not None:
        word[bad] = str(1-int(word[bad]))
    t = start+first
    for i in range(count):
        width = gaps[i % len(gaps)] if i+1 < count else 14
        if not i % 2:
            b.overlay(t, width, ui_mask=8)
        if word[i] == '0':
            b.overlay(t-7, width, ui_mask=16)
        t += width


def make(path):
    cases = locked()
    source, (image, listing) = join({'A':(HERE/'answer/A.asm').read_text(),
                                     'B':(HERE/'B.asm').read_text()})
    assert image[6:518] == predict.IMAGE[6:518]
    b = Bench(60)
    b.boot(image)
    windows = []
    for concurrent in (False, True):
        for j,(row, outcome) in enumerate(cases):
            tag = (0x96+29*j) & 255
            if concurrent:
                b.cmd(host.transaction('B', tag))
            else:
                b.tick(96)
            # Frame close is the acceptance sample. The next edge starts A.
            at = b.cmd(host.transaction('A',0))+1
            b.tick(at+SPAN-len(b))
            b.overlay(at+48, 20, ui_mask=32)
            drive(b, at, row)
            b.cmd(host.transaction('A',pop=True), byte=outcome['byte'], error=outcome['error'])
            if outcome['error']:
                b.cmd(host.service('A',9))
            if concurrent:
                b.cmd(host.transaction('B',pop=True), byte=0)
            else:
                b.tick(96)
            windows.append((row,outcome,at,tag,concurrent))
    b.tick(12, enable=False, rst_n=False)
    path.mkdir()
    b.save(path)
    (path/'boot.asm').write_text(source)
    (path/'image.bin').write_bytes(image)
    return b, windows


def uart(data, value, concurrent):
    line = bytearray([1])*SPAN
    if concurrent:
        frame = [0, *[(value>>i)&1 for i in range(8)], 1]
        line[52:1052] = b''.join(bytes([bit])*50 for bit in frame*2)
    assert bytes((v>>20)&1 for v in data) == line


def check(path, trace):
    with TemporaryDirectory() as tmp:
        work = Path(tmp)/'trial'
        b,windows = make(work)
        for f in work.iterdir():
            assert f.read_bytes() == (path/f.name).read_bytes(), f.name
    receive(path, trace)
    raw = trace.read_bytes()
    pins = array('I',(int(x,16) for x in raw.splitlines()))
    assert len(raw) == len(b)*7 and len(pins) == len(b)
    assert all(v < 1<<24 and not (v>>8 & ~s & 255) for s,v in zip(b.stim,pins))
    quiet, report = {}, {}
    for row, outcome, at, tag, concurrent in windows:
        name = row[0]
        stim = list(b.stim[at:at+SPAN])
        sample = list(pins[at:at+SPAN])
        d = observe(row,stim,sample)
        assert d['edges'] == outcome['tx_edges'], name
        assert outcome['done'] < SPAN
        moves = [[i,1-(v>>8&1)] for i,v in enumerate(sample)
                 if (v ^ (sample[i-1] if i else 0)) & 256]
        assert moves == outcome['tx_data_changes'], name
        uart(sample,tag,concurrent)
        # Include data even when disabled, plus both unused A output bits.
        signals = [v & 0x0e0101 for v in sample]
        if concurrent:
            assert quiet[name] == (stim,signals), name
            report[name]['paired'] = at
        else:
            quiet[name] = (stim,signals)
            report[name] = dict(start=at, reply=d['tag'], latency=d['latency'],
                                setup=d['min_setup'], hold=d['min_hold'], byte=outcome['byte'],
                                fault=outcome['error'], beacon=tag)
        # One-tick spurious enable must fail on both positive and negative trials.
        sample[1100] ^= 256
        try:
            observe(row,stim,sample)
        except AssertionError:
            pass
        else:
            raise AssertionError(('missed glitch',name))
    assert len(report)==12 and len(windows)==24
    assert sum(d['reply'] is not None for d in report.values())==7
    assert [report[k]['reply'] for k in ('initial','same_clock')]==[0,13]
    print(json.dumps(dict(clocks=len(b), trials=report), indent=2))


if __name__=='__main__':
    if sys.argv[1]=='model':
        import contextlib, io, runpy
        locked()
        with contextlib.redirect_stdout(io.StringIO()) as predicted:
            runpy.run_path(str(HERE/'answer/predict.py'),run_name='__main__')
        assert predicted.getvalue().encode() == (HERE/'answer/expected.json').read_bytes()
        print('Matched 12 predictions and 576 additional instruction-model checks')
        raise SystemExit(0)
    target = Path(sys.argv[2])
    if sys.argv[1]=='make':
        make(target)
    elif sys.argv[1]=='check':
        check(target, Path(sys.argv[3]))
    else:
        raise SystemExit('make DIR or check DIR TRACE')
