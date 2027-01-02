"""Check the recorded routed-delay experiments or compare a fresh run."""
from argparse import ArgumentParser
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ARCHIVE = HERE/'capture'
sys.path.insert(0, str(HERE))
from edges import inspect, compare_live, late_reference
import tempfile
from run import SPEED, EXT, digest
from delays import parse
from observe import instrument


def coverage(run):
    sdf = gzip.decompress((HERE/'routed.sdf.gz').read_bytes())
    source = sha256(sdf).hexdigest()
    assert source == 'b754117d8cc20d049a02c2cf245fb5ca230be8375c668df8dbb6381cce08d4e8'
    cells, loads, paths, cond = parse(sdf.decode())
    assert len(cells) == 31243 and len(set(cells.values())) == 48
    assert sum(map(len, loads.values())) == 68517 and len(loads['']) == 24
    assert sum(map(len, paths.values())) == 97571 and cond == 32965
    assert sdf.count(b'(INTERCONNECT ') == 68534 and sdf.count(b'(TIMINGCHECK') == 3427
    assert sum(len(paths[k]) for k,c in cells.items() if c.startswith('RM_IHPSG13')) == 112
    bench = instrument((ROOT/'test/pins.sv').read_text(), loads['']).encode()
    if run:
        assert bench == (run/'test.sv').read_bytes()
        assert len((run/'bind.vh').read_bytes().splitlines()) == len(cells)
    return dict(sdf_sha256=source, instrumented_bench_sha256=sha256(bench).hexdigest(),
                gate_sha256=digest(ROOT/'physical/gates.v'),
                profile_sha256=digest(EXT/'profile.json'),
                generator={f:digest(HERE/f) for f in ('delays.py','observe.py','run.py','edges.py','check.py')})


def probes(sample, mhz):
    # wire7844 is the first routed clock load monitored by this bench.
    first = (500000 + mhz//2)//mhz
    fall = (1000000 + mhz//2)//mhz
    for tick, plus, value in ((first, (0,14,121),1),(fall, (0,12,102),0)):
        for site, offset in zip(('source','cell input','cell output'),plus):
            assert f'clock {site} {tick+offset} {value}' in sample
    memories = {}
    for row in sample:
        match = re.fullmatch(r'memory (\d+) tick (\d+) delta (\d+)', row)
        if match:
            ident, tick, delay = map(int,match.groups())
            assert ident in range(7) and tick > 12 and delay > 0
            memories.setdefault(ident,[]).append(delay)
    assert set(range(6)) <= memories.keys()
    return {str(k):v for k,v in memories.items()}


def exercise(name,mhz,base,run):
    board = EXT/name/'capture'
    ref = json.loads((board/'receipt.json').read_bytes())
    assert ref['netlist'] == base['gate_sha256']
    # Regenerate the program, host stimulus, peer schedule and pin verdict.
    subprocess.run([sys.executable, '-IB', EXT/'run.py', name], cwd=ROOT,
                   stdout=subprocess.DEVNULL, check=True)
    golden = gzip.decompress((board/'pins.hex.gz').read_bytes())
    sha = sha256(golden).hexdigest()
    assert sha == ref['capture']['gate'] == ref['capture']['rtl']
    assert len(golden) == ref['clocks'] * 7
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)/'input'
        script = [sys.executable, '-IB', EXT/name/'case.py']
        subprocess.run([*script,'make',folder], check=True, stdout=subprocess.DEVNULL)
        assert digest(folder/'stim.txt') == ref['inputs']['stim.txt']
        tick, late = late_reference(golden, (folder/'stim.txt').read_bytes())
        if run:
            outcome = run/name
            assert (outcome/'out.hex').read_bytes() == golden
            assert (outcome/'late.hex').read_bytes() == late
            verdict = subprocess.check_output([*script,'check', folder, (outcome/'out.hex').resolve()])
            assert sha256(verdict).hexdigest() == ref['decision']
    if run:
        assert digest(outcome/'stim.txt') == ref['inputs']['stim.txt']
        assert {f.name:digest(f) for f in (outcome/'input').iterdir()} == ref['inputs']
        edges = (outcome/'edges.txt').read_bytes()
        log = (outcome/'run.log').read_text().splitlines()
        assert f"Samples {ref['clocks']}" in log
        sample = [s for s in log if s.startswith(('clock ','memory '))]
    else:
        edges = gzip.decompress((ARCHIVE/(name+'.edges.gz')).read_bytes())
        sample = (ARCHIVE/(name+'.log')).read_text().splitlines()
    assert all(re.fullmatch(r'(clock (source|cell input|cell output) \d+ [01]|memory \d+ tick \d+ delta \d+)', x) for x in sample)
    summary = inspect(edges, golden, mhz, tick)
    if name == 'live_memory':
        summary['matched_windows'] = compare_live(edges,golden)
    summary.update(falling_sha256=sha, late_sha256=sha256(late).hexdigest(),
                   late_ps=11000 if mhz==90 else 16550,
                   stimulus_sha256=ref['inputs']['stim.txt'],
                   verdict_sha256=ref['decision'],
                   memory_probes_ps=probes(sample,mhz),
                   edges_sha256=sha256(edges).hexdigest(), **base)
    print(name, summary['ticks'], 'ticks,', summary['bit_transitions'], 'bit transitions,',
          summary['latest_delta_ps'], 'ps latest,',summary['min_before_fall_ps'], 'ps before falling')
    return summary,edges,sample


def main():
    if not __debug__:
        raise SystemExit('Enable Python assertions')
    p = ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, help='also verify both fresh runs')
    args = p.parse_args()
    base = coverage(args.run)
    for name,mhz in SPEED.items():
        saved = exercise(name,mhz,base,None)
        assert saved[0] == json.loads((ARCHIVE/(name+'.json')).read_bytes())
        if args.run:
            assert exercise(name,mhz,base,args.run) == saved


if __name__ == '__main__':
    main()
