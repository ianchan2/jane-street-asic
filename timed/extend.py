"""Fresh 90 MHz switch and recovery propagation with the original loader and gate bench."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import re
import tempfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import coverage, probes
from edges import inspect, _events, late_reference
from pairs import compare
from run import HERE, EXT, ROOT, digest, generate, inputs, instrument
from terminal import measure

if not __debug__:
    raise SystemExit('Enable Python assertions')

CLOCKS = dict(switch=568544, recovery=438868)


def reference(name, pins, stim):
    """Split only for analysis. Share the 12 reset clocks across cold epochs."""
    sections, rows, prior = [], [], None
    for line in stim.splitlines(keepends=True):
        n, value = line.split()
        ctrl = int(value, 16) >> 16
        assert ctrl in (4, 7) and int(n) > 0
        if ctrl == 4:
            assert prior != 4 and int(n) == 12
            if rows:
                sections.append(b''.join(rows + [line]))
            rows = []
        rows.append(line)
        prior = ctrl
    assert prior == 4 and len(pins) == CLOCKS[name] * 7
    assert len(sections) == (2 if name == 'recovery' else 1)
    offset, clears, late = 0, [], bytearray(pins)
    for part in sections:
        size = sum(int(row.split()[0]) for row in part.splitlines())
        stop = offset + size
        tick, block = late_reference(pins[7*offset:7*stop], part)
        late[7*offset:7*stop] = block
        clears.append(offset + tick)
        offset = stop - 12
    assert stop == CLOCKS[name]
    assert clears == ([201139,438855] if name == 'recovery' else [568531])
    return clears, bytes(late)


def segments(raw, pins, clears, delay):
    """Keep the original global carry and check every event from clock 11."""
    events = list(_events(raw))
    start, results = 0, []
    for clear in clears:
        stop = clear + 13
        # The 90 MHz phase repeats after 9 clocks. For epoch two we seed
        # inspect at the last reset clock and check from the next clock.
        assert start % 9 == 0
        rows = b''.join(f'{t-start} {d} {p:06x}\n'.encode() for t,d,p in events
                        if start + 11 <= t < stop)
        report = inspect(rows, pins[7*start:7*stop], 90, clear-start)
        report['first_checked_tick'] = start + 11
        report['clear_event']['tick'] += start
        assert report['clear_event']['after_fall_ps'] == delay
        results.append(report)
        start = stop - 11
    assert events[-1][0] < stop and len(pins) == stop*7
    assert sum(r['checked_ticks'] for r in results) == stop - 11
    return results


def exercise(out, name, run, base, delay, saved=False):
    d = out / name
    case = EXT / name
    ref = json.loads((case/'capture/receipt.json').read_bytes())
    assert ref['clocks'] == CLOCKS[name] and ref['netlist'] == base['gate_sha256']
    script = [sys.executable, '-IB', case/'case.py']
    if run or saved:
        d.mkdir()
        if run:
            run(d, 'make', *script, 'make', 'input')
        else:
            subprocess.run([*script, 'make', d/'input'], check=True, stdout=subprocess.DEVNULL)
        shutil.copyfile(d/'input/stim.txt', d/'stim.txt')
    assert {p.name:digest(p) for p in (d/'input').iterdir()} == ref['inputs']
    assert digest(d/'stim.txt') == ref['inputs']['stim.txt']
    pins = gzip.decompress((case/'capture/pins.hex.gz').read_bytes())
    assert sha256(pins).hexdigest() == ref['capture']['gate'] == ref['capture']['rtl']
    clears, late = reference(name, pins, (d/'stim.txt').read_bytes())
    if run:
        print(name, len(pins)//7, 'ticks', flush=True)
        run(d, 'run', run.vvp, '-N', '../sim')
    assert digest(d/'stim.txt') == ref['inputs']['stim.txt']
    stored = HERE/'capture'
    if saved:
        # Reconstruct the two expected sample streams. Only a fresh run can
        # directly check both raw files. Delay events and probes are archived.
        raw = gzip.decompress((stored/(name+'.edges.gz')).read_bytes())
        sample = (stored/(name+'.log')).read_text().splitlines()
        (d/'out.hex').write_bytes(pins)
    else:
        assert (d/'out.hex').read_bytes() == pins and (d/'late.hex').read_bytes() == late
        log = (d/'run.log').read_text().splitlines()
        assert f"Samples {ref['clocks']}" in log
        sample = [s for s in log if s.startswith(('clock ', 'memory '))]
        raw = (d/'edges.txt').read_bytes()
    assert all(re.fullmatch(r'(clock (source|cell input|cell output) \d+ [01]|memory \d+ tick \d+ delta \d+)', s) for s in sample)
    verdict = subprocess.check_output([*script,'check',d/'input',d/'out.hex'], cwd=ROOT)
    assert sha256(verdict).hexdigest() == ref['decision']
    files = {'stim.txt':digest(d/'stim.txt'), 'out.hex':sha256(pins).hexdigest(),
             'late.hex':sha256(late).hexdigest(), 'edges.txt':sha256(raw).hexdigest()}
    result = dict(case=name, clocks=ref['clocks'], memory_probes_ps=probes(sample,90),
                  reports=segments(raw,pins,clears,delay), verdict_sha256=ref['decision'],
                  comparison={f:digest(HERE/f) for f in ('extend.py','terminal.py','pairs.py')},
                  files=files, **base)
    if name == 'switch':
        result['pairs'] = {k:compare(raw, pair['starts'], pair['ticks'], 0xfeffff)
                           for k,pair in json.loads(verdict)['pins']['pairs'].items()}
    if run:
        (d/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    else:
        summary = stored/(name+'.json') if saved else d/'summary.json'
        assert result == json.loads(summary.read_bytes())
    print(name, 'PASS', sum(r['bit_transitions'] for r in result['reports']), 'transitions', flush=True)


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument('case', choices=(*CLOCKS,'both'))
    p.add_argument('--out', type=Path)
    p.add_argument('--saved', action='store_true', help='review the compact archived observations')
    p.add_argument('--check', action='store_true', help='recheck existing raw outputs')
    p.add_argument('--kit', type=Path)
    p.add_argument('--bin', type=Path)
    p.add_argument('--jobs', type=int, choices=(1,2), default=1)
    args = p.parse_args()
    names = list(CLOCKS) if args.case == 'both' else [args.case]
    if args.saved:
        if args.out or args.check or args.kit or args.bin:
            p.error('use --saved by itself')
        with tempfile.TemporaryDirectory() as tmp:
            base, delay = coverage(None), measure()
            for name in names:
                exercise(Path(tmp), name, None, base, delay, saved=True)
        return
    if not args.out:
        p.error('supply an output directory or --saved')
    out = args.out.resolve()
    run = None
    if not args.check:
        if not args.bin or not args.kit:
            p.error('fresh run requires --kit and --bin')
        kit, binary = args.kit.resolve(strict=True), args.bin.resolve(strict=True)
        out.mkdir(parents=True)
        env = dict(os.environ, TMPDIR=str(out))
        if (binary.parent/'lib').is_dir():
            env['OSS_CAD_HOME'] = str(binary.parent)

        def run(folder, step, *cmd):
            with (folder/(step+'.log')).open('xb') as log:
                subprocess.run(cmd, cwd=folder, env=env, stdout=log,
                               stderr=subprocess.STDOUT, check=True, timeout=21600)

        run.vvp = binary/'vvp'
        gates = ROOT/'physical/gates.v'
        bench = (ROOT/'test/pins.sv').read_text()
        ports = generate((HERE/'routed.sdf.gz').read_bytes(),gates.read_bytes(),inputs(kit),bench,out)
        assert len(ports) == 24
        (out/'test.sv').write_text(instrument(bench,ports))
        (out/'opts').write_text('+timescale+1ns/1ps\n')
        run(out,'version',binary/'iverilog','-V')
        run(out,'compile',binary/'iverilog','-g2012','-gspecify','-Ttyp',
            '-DFUNCTIONAL','-DGL_TEST','-DSIM','-s','cold','-o','sim',
            '-f','opts','pdk.v','lib.v',gates,'test.sv')
    base = coverage(out)
    delay = measure()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(lambda n: exercise(out,n,run,base,delay),names))
    if run:
        inputs(kit)


if __name__ == '__main__':
    main()
