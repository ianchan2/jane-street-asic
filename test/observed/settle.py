# SPDX-License-Identifier: Apache-2.0
"""When do the learned three-bit replies settle at 90 MHz? Replay or run the routed model."""
import argparse
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import case
sys.path.insert(0, str(ROOT/'timed'))
from check import coverage, probes
from edges import _events, _high_ps, inspect, late_reference
from run import digest, inputs, generate, instrument
from terminal import measure

FILES = ('out.hex', 'late.hex', 'edges.txt', 'run.log')


def schedule(folder):
    case.run.verify(ROOT, case.run.PROFILE['files'])
    cases, peers = case.plan(folder)
    pins = gzip.decompress((HERE/'pins.hex.gz').read_bytes())
    path = folder/'functional.hex'
    path.write_bytes(pins)
    case.check(folder, path, cases, peers)
    assert len(pins) == 514374*7
    # Retain every input, count and peer phase. Change the bench clock flag
    # from 60 to 90 MHz, then give the terminal clear its own control interval.
    rows = []
    for row in (folder/'stim.txt').read_bytes().splitlines():
        count, word = row.split()
        assert int(word, 16) >> 18 == 0
        rows.append(count + b' ' + f'{int(word, 16) | 0x40000:05x}\n'.encode())
    stim = b''.join(rows) + b'12 4fcff\n'
    pins += b'f20000\n' * 12
    clear, late = late_reference(pins, stim)
    assert clear == 514373
    return cases, stim, pins, clear, late


def simulate(folder, kit, binary, stim):
    folder.mkdir()
    gates = ROOT/'physical/gates.v'
    bench = (ROOT/'test/pins.sv').read_text()
    ports = generate((ROOT/'timed/routed.sdf.gz').read_bytes(), gates.read_bytes(),
                     inputs(kit), bench, folder)
    assert len(ports) == 24
    (folder/'test.sv').write_text(instrument(bench, ports))
    (folder/'stim.txt').write_bytes(stim)
    (folder/'opts').write_text('+timescale+1ns/1ps\n')
    env = dict(os.environ, TMPDIR=str(folder))
    if (binary.parent/'lib').is_dir():
        env['OSS_CAD_HOME'] = str(binary.parent)
    for step, command in (
        ('compile', [binary/'iverilog', '-g2012', '-gspecify', '-Ttyp', '-DFUNCTIONAL',
                     '-DGL_TEST', '-DSIM', '-s', 'cold', '-o', 'sim', '-f', 'opts',
                     'pdk.v', 'lib.v', gates, 'test.sv']),
        ('run', [binary/'vvp', '-N', 'sim']),
    ):
        print(step, flush=True)
        with (folder/(step+'.log')).open('xb') as log:
            subprocess.run(command, cwd=folder, env=env, stdout=log,
                           stderr=subprocess.STDOUT, timeout=7200, check=True)
    inputs(kit)


def rise(tick):
    # pins.sv starts with half a divisor in the accumulator.
    return ((2*tick + 1)*500000 + 45) // 90


def replies(raw, pins, cases):
    # inspect() already forbids missing, repeated or unrequested bit changes.
    # Only a UO[3:1] change can advance this vector's last-arrival timestamp.
    prior = int(pins[70:76], 16)
    changes = {}
    for tick, ps, word in _events(raw):
        mask = (word ^ prior) >> 17 & 7
        if mask:
            changes.setdefault(tick, []).append((ps, mask))
        prior = word
    devices = {}
    for first, name, digits in cases:
        assert int(pins[(first-1)*7:first*7], 16) >> 17 & 7 == 1
        arrivals = {}
        flips = triples = skew = 0
        previous = 1
        for tick, digit in enumerate(digits, first):
            events = changes.get(tick, [])
            delta = previous ^ int(digit)
            assert sum(mask for _, mask in events) == delta
            if events:
                arrivals[tick] = events[-1][0]
                flips += delta.bit_count()
                triples += delta == 7
                skew = max(skew, events[-1][0] - events[0][0])
            previous = int(digit)
        latest = max(arrivals, key=arrivals.get)
        margins = {t:_high_ps(t, 90) - ps for t, ps in arrivals.items()}
        tightest = min(margins, key=margins.get)
        latency = max(rise(t) - rise(t-2) + ps for t, ps in arrivals.items())
        devices[name] = dict(first_tick=first, ticks=len(digits), changed_ticks=len(arrivals),
                             bit_changes=flips, all_three_change_ticks=triples, max_skew_ps=skew,
                             latest_ps=arrivals[latest], latest_tick=latest,
                             min_before_fall_ps=margins[tightest], tightest_tick=tightest,
                             max_input_rise_to_settle_ps=latency)
    assert len(devices) == 8
    return devices


def controls(raw, pins, clear, tick):
    # Keep every falling and late sample unchanged. Delay the tick's last
    # update until sampling, then separately insert a pulse before its first.
    lines = raw.splitlines(keepends=True)
    at = [i for i, row in enumerate(lines) if row.startswith(f'{tick} '.encode())]
    i, j = at[0], at[-1]
    before = int(pins[(tick-1)*7:tick*7], 16)
    assert int(lines[i].split()[1]) > 2
    pulse = f'{tick} 1 {before ^ (1<<17):06x}\n{tick} 2 {before:06x}\n'.encode()
    late = f'{tick} {_high_ps(tick,90)} '.encode() + lines[j].split()[2] + b'\n'
    for rows, reason in [(lines[:i]+[pulse]+lines[i:], 'unexpected update'),
                         (lines[:j]+[late]+lines[j+1:], 'outside open high phase')]:
        try:
            inspect(b''.join(rows), pins, 90, clear)
        except ValueError as exc:
            assert f'tick {tick} ' in str(exc) and reason in str(exc)
        else:
            raise AssertionError('missed ' + reason)


def verify(data, plan, model):
    cases, stim, pins, clear, late = plan
    assert data['out.hex'] == pins, 'falling samples differ'
    assert data['late.hex'] == late, 'late samples differ'
    log = data['run.log'].decode().splitlines()
    assert f'Samples {len(pins)//7}' in log
    raw = data['edges.txt']
    report = inspect(raw, pins, 90, clear)
    assert report['clear_event']['after_fall_ps'] == measure(), 'terminal path sum differs'
    devices = replies(raw, pins, cases)
    controls(raw, pins, clear, cases[0][0])
    return dict(model=model, memory_ps=probes(log, 90), all_pins=report, exams=devices,
                stimulus_sha256=sha256(stim).hexdigest(),
                files={k:sha256(v).hexdigest() for k,v in data.items()},
                sources={f:digest(HERE/f) for f in ('devices.py', 'case.py', 'settle.py')})


def unpack(folder):
    saved = json.loads(gzip.decompress((folder/'settle.gz').read_bytes()))
    assert set(saved) == set(FILES), 'missing or extra archived streams'
    return {f:saved[f].encode() for f in FILES}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('kit', 'bin', 'out', 'check'):
        p.add_argument('--'+arg, type=Path)
    a = p.parse_args()
    if bool(a.kit) != bool(a.out) or (a.bin and not a.kit) or (a.check and a.kit):
        p.error('use --kit KIT [--bin BIN] --out NEW, --check DIR or no arguments')
    with tempfile.TemporaryDirectory() as tmp:
        plan = schedule(Path(tmp))
    if a.kit:
        if not a.bin and not shutil.which('iverilog'):
            p.error('provide --bin pointing to Icarus')
        binary = a.bin or Path(shutil.which('iverilog')).parent
        simulate(a.out.resolve(), a.kit.resolve(), binary.resolve(), plan[1])
    folder = a.out or a.check
    if folder:
        assert (folder/'stim.txt').read_bytes() == plan[1], 'changed stimulus'
        data = {f:(folder/f).read_bytes() for f in FILES}
    else:
        data = unpack(HERE)
    result = verify(data, plan, coverage(folder))
    if a.kit:
        packed = json.dumps({f:data[f].decode() for f in FILES}).encode()
        (folder/'settle.gz').write_bytes(gzip.compress(packed, mtime=0))
        (folder/'settle.json').write_text(json.dumps(result, indent=2)+'\n')
    if folder:
        assert data == unpack(folder), 'raw and archived streams differ'
        assert result == json.loads((folder/'settle.json').read_bytes()), 'raw summary differs'
    if not folder or (HERE/'settle.json').exists() or (HERE/'settle.gz').exists():
        assert result == json.loads((HERE/'settle.json').read_bytes()), 'saved timing differs'
        if folder:
            assert data == unpack(HERE), 'saved streams differ'
    exams = result['exams'].values()
    print('90 MHz, 16384 replies,', sum(d['bit_changes'] for d in exams), 'bit changes,',
          max(d['latest_ps'] for d in exams), 'ps latest,',
          min(d['min_before_fall_ps'] for d in exams), 'ps before falling,',
          max(d['max_input_rise_to_settle_ps'] for d in exams), 'ps from input rise')
    print('All outputs, latest ps', result['all_pins']['latest_delta_ps'],
          'terminal clear', result['all_pins']['clear_event'])


if __name__ == '__main__':
    main()
