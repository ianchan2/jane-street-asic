# SPDX-License-Identifier: Apache-2.0
"""Learn the eight devices again with two of three wires disconnected."""
import argparse
from collections import deque
import gzip
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools'), str(ROOT/'test')]
from observed import case as bench
from observed import devices
from atlas_identify import identify
from hidden.boundary import boundaries


def query(step, bits):
    # An active-low alarm. No state number leaves the adapter.
    q = 1
    reply = '1'
    for bit in bits:
        q = step(q, int(bit))
        reply += '0' if q >= 4 else '1'
    return reply


def check_all(step, table):
    """Search for the shortest disagreement, starting with both devices reset."""
    pending = deque([(1, 1, '')])
    seen = set()
    while pending:
        original, code, history = pending.popleft()
        if (original, code) in seen:
            continue
        if (original < 4) != bool(code & 1):
            raise ValueError('mismatch after ' + history)
        seen.add((original, code))
        for bit in (0, 1):
            action = table[code] >> (4 * bit) & 15
            assert action & 8
            pending.append((step(original, bit), action & 7, history + str(bit)))
    return len(seen)


def negative_controls():
    def reject(fn, expected):
        try:
            identify(fn)
        except ValueError as exc:
            assert expected in str(exc)
        else:
            raise AssertionError('accepted ' + expected)

    reject(lambda bits: bits, 'reset bit')
    reject(lambda bits: bits[-1] + bits, 'inconsistent')
    # The alarm goes high only after seven consecutive ones. The previous
    # seven low states are distinct, but only four low codes fit.
    def alarm(bits):
        age = 0
        out = '0'
        for bit in bits:
            age = min(7, age + 1) if bit == '1' else 0
            out += '1' if age == 7 else '0'
        return out

    reject(alarm, 'more than four')
    boundaries(identify)


def machines():
    negative_controls()
    for i, (name, step) in enumerate(devices._MODELS):
        model = identify(lambda bits: query(step, bits))
        assert model.initial == 1
        program = model.compile(2048)
        pairs = check_all(step, program.table)
        witnesses = []
        for code, bit in model.transitions:
            bad = bytearray(program.table)
            bad[code] ^= 1 << (4*bit)
            try:
                check_all(step, bad)
            except ValueError as exc:
                witness = str(exc).removeprefix('mismatch after ')
                assert witness and set(witness) <= set('01') and int(witness[-1]) == bit
                state = model.initial
                for b in witness[:-1]:
                    state = model.transitions[state, int(b)]
                assert state == code
                witnesses.append(witness)
            else:
                raise AssertionError('missed altered table')
        print(name, 'edits caught', len(witnesses), 'longest witness', max(witnesses, key=len))
        # The input order is different from both the probes and previous exams.
        bits = devices._exam_input(i)[::-1]
        expected = query(step, bits)[1:]
        print(name, 'states', len(model.transitions)//2, 'pairs', pairs,
              'resets', model.probes, 'probe ticks', model.clocks)
        yield program, name, bits, expected


def plan(folder, source=machines, count=8):
    lanes = bench.services.source()
    lanes.update(A='.lane A\nHALT\n', F=bench.F)
    _, (image, _) = bench.join(lanes)
    b = bench.Bench(60)
    host = bench.host
    b.boot(image)
    for lane in 'BCDEF':
        b.cmd(host.service(lane, 5))
    cases, pulls = [], []
    for j, (program, name, bits, expected) in enumerate(source()):
        b.cmd(host.debug('A', 'pause'))
        b.replace('A', program.bank)
        b.cmd(host.debug('A', 'resume'))
        for index, value in enumerate(program.table):
            b.cmd(host.transaction('A', tx=index))
            b.cmd(host.transaction('A', pop=True), byte=value)
        b.cmd(host.page('A', 1))
        ack = b.cmd(host.transaction('A', tx=0))
        b.tick(3400)
        bench.peer(b, ack + 90, j, pulls)
        for k, bit in enumerate(bits):
            b.overlay(ack+2+k, 1, ui_mask=24, ui=int(bit)*16)
        cases.append((ack+4, name, expected))
        b.cmd(host.transaction('A', pop=True), byte=int(expected[-8:], 2))
        b.cmd(host.transaction('A', pop=True), snapshot=0x800)
        b.cmd(host.page('A', 0))
        b.cmd(host.debug('A', 'pause'))
        b.cmd(host.rollback('A'))
        b.cmd(host.debug('A', 'resume'))
    assert len(cases) == count
    b.tick(50)
    b.save(folder)
    return cases, bench.services.expected(len(b), pulls)


def check(folder, path, cases, peers):
    bench.load_headers(folder, path)
    bench.receive(folder, path)
    pins = [int(row, 16) for row in path.read_bytes().splitlines()]
    assert len(pins) == len(peers)
    for tick, (row, other) in enumerate(zip(pins, peers)):
        assert not ((row ^ other) & bench.PEERS or row & 0x0101), tick
    for first, name, expected in cases:
        assert len(expected) == 2048
        def observe():
            for tick, bit in enumerate(expected, first):
                if (pins[tick] >> 17) & 1 != int(bit):
                    raise ValueError(f'{name} mismatch at {tick}')
        observe()
        for offset in (0, 255, 256, 2047):
            pos = first + offset
            pins[pos] ^= 1 << 17
            try:
                observe()
            except ValueError as exc:
                assert str(exc) == f'{name} mismatch at {pos}'
            else:
                raise AssertionError('missed changed reply')
            finally:
                pins[pos] ^= 1 << 17
    return len(pins)


def main(here=HERE, source=machines, count=8):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kit', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if bool(args.kit) != bool(args.out):
        parser.error('use --kit and --out together')
    run = bench.run
    run.verify(ROOT, run.PROFILE['files'])
    if args.kit:
        run.verify(args.kit, run.PROFILE['models'])
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if args.out:
            folder = args.out.resolve()
            folder.mkdir()
        cases, peers = plan(folder, source, count)
        reference = gzip.decompress((here/'pins.hex.gz').read_bytes())
        for kind in ('rtl', 'gate') if args.kit else ('saved',):
            if args.kit:
                binary = Path(shutil.which('iverilog')).resolve().parent
                trace = run.simulate(kind, folder, args.kit.resolve(), binary, folder/'stim.txt')
            else:
                trace = folder/'out.hex'
                trace.write_bytes(reference)
            n = check(folder, trace, cases, peers)
            assert trace.read_bytes() == reference
            print(kind, n, 'clocks', run.sha(trace))


if __name__ == '__main__':
    main()
