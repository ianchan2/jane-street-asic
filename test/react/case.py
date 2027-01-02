# SPDX-License-Identifier: Apache-2.0
"""Play one external challenge against two programs with five other services."""
import argparse
from array import array
import gzip
from hashlib import sha256
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'test'), str(ROOT/'test/round')]
from fixture import Bench, host, join, receive
from atlas_react import compile_react
from examples.extensions import run
from load_prefix import load_headers
import services

# UO4-7 and all UIO data and enables except A's UIO0.
PEERS = 0xf0fefe
F = """.lane F
DELAY 36
TAKE UIO5 MSB 1
J1 long
PIN UIO5 LOW 16
HALT
long:
PIN UIO5 LOW 32
HALT
"""


def edge(old, bit):
    # Remember the last output and up to two preceding 1s.
    count, level = divmod(old, 2)
    if count >= 2 and bit:
        return 1, True
    return ((count+1)*2 if bit else 0) | (level ^ (bit == (count == 1))), True


def wire(payload):
    bits = ''
    for b in payload:
        bits += b
        if bits.endswith('11'):
            bits += '0'
    return bits+'0111'


def expected(bits):
    # Derive the whole sequence from string history without the transition table.
    level = 1
    out = []
    for k, b in enumerate(bits):
        before = bits[:k]
        if (before + b).endswith('111'):
            assert k == len(bits)-1
            return out+[1]
        if (before.endswith('1') and not before.endswith('11')) == (b == '1'):
            level ^= 1
        out.append(level)
    raise AssertionError('unterminated message')


def peer(bench, start, j, pulls):
    # Reuse the four intact B-E waveforms and add F's variable-width response.
    pulls.extend(row for row in services.exchange(bench, start, j) if row[0] != 17)
    bench.overlay(start, 540, ui_mask=24, ui=24, pad_mask=1, outside=1)
    bench.overlay(start, 20, pad_mask=8)
    if not j & 1:
        bench.overlay(start+32, 11, pad_mask=32)
    pulls.append((13, start+45+(j&1), 32 if j & 1 else 16))


def plan(folder, active):
    bench = Bench(60)
    lanes = services.source()
    lanes.update(A=(HERE/'baseline.asm').read_text(), F=F)
    _, (image, _) = join(lanes)
    bench.boot(image)
    for lane in 'BCDEF':
        bench.cmd(host.service(lane, 5))
    pulls, records = [], []
    stream = compile_react(edge, 2400, mode=1, initial=1)
    # Use page 2 for a second sampling discipline with the very same table.
    paced = compile_react(edge, 2048, mode=2, initial=1)
    bank = stream.bank[:256] + paced.bank[128:384]
    samples = ['00000000000', '111111111111', '00101010110', '101011101001']
    samples += [format(sha256(bytes([i])).digest()[0], '08b')+'101' for i in range(4)]
    def command(frame, **kw):
        if active:
            return bench.cmd(frame, **kw)
        return bench.tick(96)+85

    def diagnostic(value):
        command(host.diagnostic('A'))
        command(host.transaction('A'), snapshot=value)

    def frame(payload, period, impl):
        j = len(records)
        ack = command(host.transaction('A', tx=0))
        origin = ack+90
        bench.tick(3400)
        peer(bench, origin, j, pulls)
        bits = wire(payload)
        start = origin+75+j%7
        bench.overlay(ack-10, 2700, ui_mask=24)
        for k, b in enumerate(bits):
            tick = start+k*period
            bench.overlay(tick, period, ui_mask=16, ui=int(b)*16)
            bench.overlay(tick, 1, ui_mask=8, ui=8)
        records.append((impl, period, start, bits))
        if impl == 'overrun':
            command(host.transaction('A', pop=True), byte=7)
            return
        result = int(bits[0]) if period == 1 else int(bits[-8:], 2)
        command(host.transaction('A', pop=True), byte=result)
        command(host.transaction('A', pop=True), snapshot=0x800)

    for period in (8, 6, 5):
        for payload in samples:
            frame(payload, period, 'branch')
    command(host.debug('A', 'pause'))
    diagnostic(0)
    start = len(bench)
    if active:
        bench.replace('A', bank)
    else:
        bench.tick(32928)
    for j in range(8):
        peer(bench, start+200+j*4200, j, pulls)
    diagnostic(0x30)
    command(host.debug('A', 'resume'))
    for index, value in enumerate(stream.table):
        command(host.transaction('A', tx=index))
        command(host.transaction('A', pop=True), byte=value)
    command(host.page('A', 1))
    for period in (8, 6, 5, 4, 3, 2):
        for payload in samples:
            frame(payload, period, 'table')
    # Hold UI3 high across adjacent symbols. There is now only one edge.
    frame(samples[0], 1, 'merged')

    # Now remove the strobe entirely. Drive a dense source-synchronous stream
    # right across seven instruction boundaries, without a gap or padding.
    command(host.page('A', 2))
    for j in range(8):
        ack = command(host.transaction('A', tx=0))
        bench.tick(3400)
        peer(bench, ack+90, j, pulls)
        bits = ''.join(format(n, '08b') for n in sha256(bytes([j])).digest())
        bits = wire(bits * 9)[:2044] + '0111'
        assert len(bits) == 2048 and bits.find('111') == 2045
        start = ack+2
        for k,b in enumerate(bits):
            bench.overlay(start+k, 1, ui_mask=24, ui=int(b)*16)
        records.append(('stream', 1, start, bits))
        command(host.transaction('A', pop=True), byte=int(bits[-8:], 2))
        command(host.transaction('A', pop=True), snapshot=0x800)

    command(host.page('A', 0))
    command(host.debug('A', 'pause'))
    diagnostic(0x30)
    command(host.rollback('A'))
    diagnostic(0)
    command(host.debug('A', 'resume'))
    frame(samples[1], 6, 'rollback')
    frame(samples[0], 4, 'overrun')
    bench.tick(60)
    bench.save(folder)
    return bench.stim, records, services.expected(len(bench), pulls)


def check(folder, path, active, records, gold):
    pins = array('I', (int(x, 16) for x in path.read_bytes().splitlines()))
    load_headers(folder, path)
    receive(folder, path)
    assert len(pins) == len(gold)
    for t, (v, wanted) in enumerate(zip(pins, gold)):
        if (v ^ wanted) & PEERS or v & 0x0101:
            raise ValueError(f'peer mismatch at {t}: {v:06x} vs {wanted:06x}')
    if active:
        stats = {}
        visited = set()
        for impl, period, start, bits in records:
            if impl == 'merged':
                assert all((pins[start+k] >> 17 & 7) == 0 for k in range(2, len(bits)+2))
                continue
            if impl == 'overrun':
                # POP still says 07. It takes the second zero to expose a missed edge.
                assert int(bits[-8:], 2) == 7
                assert (pins[start+8] >> 17 & 1) != expected(bits)[1]
                continue
            before = 1
            hist = stats.setdefault((impl, period), [0, 0, 0])
            for i, (b, new) in enumerate(zip(bits, expected(bits))):
                t = start+i*period
                hardware = impl in ('table', 'stream')
                latency = 2 if hardware else 4+int(b)
                for k in range(period):
                    actual = (pins[t+latency+k] >> 17) & 1
                    if k == period-1 and not hardware:
                        break  # next zero may take one less tick
                    assert actual == new, (impl, t, k, new, actual)
                    if hardware:
                        ones = 0 if i == len(bits)-1 else (len(bits[:i+1])-len(bits[:i+1].rstrip('1')))
                        assert (pins[t+2+k] >> 18 & 3) == ones, (impl, i, ones, t)
                if new != before:
                    assert pins[t+latency-1] >> 17 & 1 == before
                hist[0] += 1
                hist[1] += new != before
                hist[2] += (pins[t+min(3,period+1)] >> 17 & 1) != new
                if impl == 'table':
                    visited.add((len(bits[:i])-len(bits[:i].rstrip('1')), before, b))
                before = new
        assert len(visited) == 12
        print('implementation, period, symbols, changes, wrong at tick +3 (+2 on stream)')
        for key, row in stats.items():
            print(*key, *row)
    return pins


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--kit', type=Path)
    p.add_argument('--out', type=Path)
    p.add_argument('--model', choices=('rtl','gate','both'), default='both')
    a = p.parse_args()
    if bool(a.kit) != bool(a.out):
        p.error('use --kit and --out together')
    run.verify(ROOT, run.PROFILE['files'])
    if a.kit:
        run.verify(a.kit, run.PROFILE['models'])
    with tempfile.TemporaryDirectory() as tmp:
        base = a.out.resolve() if a.out else Path(tmp)
        if a.out:
            base.mkdir()
        for name in ('live','quiet'):
            folder = base/name
            folder.mkdir()
            stim, records, gold = plan(folder, name == 'live')
            saved = HERE/(name+'.hex.gz')
            for model in (['rtl','gate'] if a.model == 'both' else [a.model]) if a.kit else ['saved']:
                if a.kit:
                    path = run.simulate(model, folder, a.kit.resolve(),
                                        Path(shutil.which('iverilog')).resolve().parent, folder/'stim.txt')
                else:
                    path = folder/'out.hex'
                    path.write_bytes(gzip.decompress(saved.read_bytes()))
                pins = check(folder, path, name == 'live', records, gold)
                print(name, model, len(pins), 'clocks', run.sha(path), flush=True)
                assert gzip.decompress(saved.read_bytes()) == path.read_bytes()
            if name == 'live':
                control, inputs = pins, stim
            else:
                assert len(pins) == len(control) and PEERS.bit_count() == 18
                for t, (x,y) in enumerate(zip(control, pins)):
                    assert not (inputs[t]^stim[t]) & 0x7f8ff
                    assert not (x^y) & PEERS, t
                print('Five neighbors match the control throughout boot, traffic and replacement.')


if __name__ == '__main__':
    main()
