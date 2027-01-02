# SPDX-License-Identifier: Apache-2.0
"""Learn eight machines from recordings. Replay a separate input sequence at full rate."""
import argparse
import gzip
from pathlib import Path
from array import array
import shutil
import sys
import tempfile
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE), str(ROOT/'test')]
from devices import records
from react.case import F, PEERS, peer
from fixture import Bench, join, host, receive
from atlas_react import learn
from examples.extensions import run
from load_prefix import load_headers
import services


def compile_device(traces):
    program = learn(traces, 2048)
    assert program.bank == learn(reversed(traces), 2048).bank
    stimulus, response = traces[0]
    changed = str(int(response[0]) ^ 1) + response[1:]
    for examples in [traces + [(stimulus, changed)], [('0', '4')]]:
        try:
            learn(examples, 2048)
        except ValueError:
            continue
        raise AssertionError('bad training set accepted')
    return program


def plan(folder):
    lanes = services.source()
    lanes.update(A='.lane A\nHALT\n', F=F)
    _, (image, _) = join(lanes)
    bench = Bench(60)
    bench.boot(image)
    for lane in 'BCDEF':
        bench.cmd(host.service(lane, 5))
    def diagnostic(value):
        bench.cmd(host.diagnostic('A'))
        bench.cmd(host.transaction('A'), snapshot=value)
    pulls, cases, tables = [], [], set()
    for j, device in enumerate(records()):
        program = compile_device(device['lessons'])
        tables.add(program.table)
        bits, digits = device['exam']
        assert len(bits) == len(digits) == 2048
        bench.cmd(host.debug('A','pause'))
        diagnostic(0)
        start = len(bench)
        bench.replace('A', program.bank)
        for i in range(8):
            peer(bench, start+200+i*4200, 8*j+i, pulls)
        diagnostic(0x30)
        bench.cmd(host.debug('A','resume'))
        for index, value in enumerate(program.table):
            bench.cmd(host.transaction('A', tx=index))
            bench.cmd(host.transaction('A', pop=True), byte=value)
        bench.cmd(host.page('A', 1))
        ack = bench.cmd(host.transaction('A', tx=0))
        bench.tick(3400)
        peer(bench, ack+90, j+64, pulls)
        for k,b in enumerate(bits):
            bench.overlay(ack+2+k, 1, ui_mask=24, ui=int(b)*16)
        cases.append((ack+4, device['name'], digits))
        low = ''.join(str(int(d)&1) for d in digits[-8:])
        bench.cmd(host.transaction('A', pop=True), byte=int(low, 2))
        bench.cmd(host.transaction('A', pop=True), snapshot=0x800)
        bench.cmd(host.page('A', 0))
        bench.cmd(host.debug('A','pause'))
        diagnostic(0x30)
        bench.cmd(host.rollback('A'))
        diagnostic(0)
        bench.cmd(host.debug('A','resume'))
    assert len(cases) == len(tables) == 8
    bench.tick(50)
    bench.save(folder)
    return cases, services.expected(len(bench), pulls)


def observe(values, first, digits):
    for tick, d in enumerate(digits, first):
        actual = (values[tick] >> 17) & 7
        if actual != int(d):
            raise ValueError(f'clock {tick} got {actual}, expected {d}')


def check(folder, path, cases, gold):
    load_headers(folder, path)
    receive(folder, path)
    values = array('I', (int(x,16) for x in path.read_bytes().splitlines()))
    assert len(gold) == len(values)
    for tick, (row, expected) in enumerate(zip(values, gold)):
        if (row ^ expected)&PEERS or row & 0x0101:
            raise ValueError(f'peer changed at {tick}')
    for first, name, digits in cases:
        assert values[first+len(digits)] >> 17 & 7 == 1
        observe(values, first, digits)
        for k in (0, 255, 256, 2047):
            pos = first+k
            values[pos] ^= 1 << (17+k%3)
            try:
                observe(values, first, digits)
            except ValueError as e:
                assert str(e).startswith(f'clock {pos} ')
            else:
                raise AssertionError('missed wrong output')
            finally:
                values[pos] ^= 1 << (17+k%3)
        print(name, first, 'through', first+len(digits)-1)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kit', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--model', choices=('rtl','gate','both'), default='both')
    a=parser.parse_args()
    if bool(a.kit) != bool(a.out):
        parser.error('use --kit and --out together')
    run.verify(ROOT,run.PROFILE['files'])
    saved=HERE/'pins.hex.gz'
    if a.kit:
        run.verify(a.kit,run.PROFILE['models'])
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        if a.out:
            folder=a.out.resolve()
            folder.mkdir()
        cases,gold=plan(folder)
        for kind in (['rtl','gate'] if a.model=='both' else [a.model]) if a.kit else ['saved']:
            if a.kit:
                binary=Path(shutil.which('iverilog')).resolve().parent
                path=run.simulate(kind,folder,a.kit.resolve(),binary,folder/'stim.txt')
            else:
                path=folder/'out.hex'
                path.write_bytes(gzip.decompress(saved.read_bytes()))
            check(folder,path,cases,gold)
            print(kind, len(gold), 'clocks', run.sha(path))
            assert path.read_bytes()==gzip.decompress(saved.read_bytes())


if __name__=='__main__':
    main()
