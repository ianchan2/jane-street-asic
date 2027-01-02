"""Replay the first complete USB enumeration at 60 MHz with typical routed delays."""
from argparse import ArgumentParser
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from check import probes
from edges import inspect, late_reference, _events
from run import inputs, generate, instrument, EXT, ROOT
from terminal import measure

CASE = EXT/'usb_enum'
CAP = HERE/'capture'
sys.path.insert(0, str(CASE))
import peer


def simulate(out, kit, binary, stim):
    out.mkdir()
    models = inputs(kit)
    gates = ROOT/'physical/gates.v'
    bench = (CASE/'pins.sv').read_text()
    ports = generate((HERE/'routed.sdf.gz').read_bytes(), gates.read_bytes(), models, bench, out)
    (out/'test.sv').write_text(instrument(bench, ports))
    (out/'stim.txt').write_bytes(stim)
    (out/'opts').write_text('+timescale+1ns/1ps\n')
    env = dict(os.environ, TMPDIR=str(out))
    if (binary.parent/'lib').is_dir():
        env['OSS_CAD_HOME'] = str(binary.parent)
    for step, args in [('compile', [binary/'iverilog', '-g2012', '-gspecify', '-Ttyp',
                        '-DFUNCTIONAL', '-DGL_TEST', '-DSIM', '-s', 'cold', '-o', 'sim',
                        '-f', 'opts', 'pdk.v', 'lib.v', gates, 'test.sv']),
                       ('run', [binary/'vvp', '-N', 'sim'])]:
        with (out/(step+'.log')).open('xb') as log:
            print(step, flush=True)
            subprocess.run(args, cwd=out, env=env, stdout=log, stderr=subprocess.STDOUT,
                           check=True, timeout=21600)
    assert stim == (out/'stim.txt').read_bytes()
    inputs(kit)


def epoch():
    # Derive a complete cold epoch from the three-boot record, including the final clear.
    sys.path.insert(0, str(ROOT))
    import wave
    stim, pins = wave.load('usb_enum')
    left = 774440
    assert len(pins) == (left*2 + 971176)*7
    rows = []
    for line in stim.splitlines():
        count, bits = line.split()
        n = min(left, int(count))
        rows.append(str(n).encode() + b' ' + bits + b'\n')
        left -= n
        if not left:
            break
    assert not left
    return b''.join(rows), pins[:774440*7]


def verify(stim, pins, events, log):
    tick, late = late_reference(pins, stim)
    assert tick == 774427 and b'Samples 774440\n' in log
    assert len(probes(log.decode().splitlines(), 60)) >= 6
    stats = inspect(events, pins, 60, tick)
    assert stats['clear_event']['after_fall_ps'] == measure()
    prior = int(pins[70:76], 16)
    launch, data = {}, {}
    for t, ps, word in _events(events):
        peer.pack(word)  # forbid two sinks even in intermediate vectors
        if prior & (1 << 22) and not word & (1 << 22):
            launch[t] = ps
        if word & 0x2400 and not prior & 0x2400:
            data[t] = ps
        prior = word
    assert len(launch) == 34 and launch.keys() <= data.keys()
    lead = [enable-data[t] for t, enable in launch.items()]
    assert min(lead) > 0
    print('D− sink before enable, ps', min(lead), max(lead))
    record = json.loads((CAP/'enum.json').read_bytes())
    for key, blob in [('stim.txt', stim), ('out.hex', pins), ('late.hex', late),
                      ('edges.txt', events), ('run.log', log)]:
        assert sha256(blob).hexdigest() == record.pop(key), key
    assert stats == record
    print(stats['bit_transitions'], 'transitions, min ps before fall', stats['min_before_fall_ps'])
    return late


if __name__ == '__main__':
    if not __debug__:
        sys.exit('Enable assertions')
    p = ArgumentParser(description=__doc__)
    for k in ('kit', 'bin', 'out'):
        p.add_argument('--'+k, type=Path)
    a = p.parse_args()
    stim, pins = epoch()
    if any(vars(a).values()):
        if not all(vars(a).values()):
            p.error('supply --kit KIT --bin BIN --out NEW')
        out = a.out.resolve()
        simulate(out, a.kit.resolve(), a.bin.resolve(), stim)
        events, log = ((out/f).read_bytes() for f in ('edges.txt', 'run.log'))
        assert (out/'out.hex').read_bytes() == pins
        assert (out/'late.hex').read_bytes() == verify(stim, pins, events, log)
    else:
        events = gzip.decompress((CAP/'enum.gz').read_bytes())
        log = (CAP/'enum.log').read_bytes()
        verify(stim, pins, events, log)
