# SPDX-License-Identifier: Apache-2.0
"""Fit a one-bit responder from reset and reply probes, then check its table."""
import argparse
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
from atlas_identify import identify


def read_graph(data):
    if not isinstance(data, dict) or set(data) != {'name', 'reset', 'reply', 'next'}:
        raise ValueError('need one object with name, reset, reply and next')
    name, start, outputs, graph = (data[k] for k in ('name', 'reset', 'reply', 'next'))
    if not isinstance(name, str) or not name.strip():
        raise ValueError('need a device name')
    if not isinstance(outputs, str) or not 1 <= len(outputs) <= 8 or set(outputs) - {'0', '1'}:
        raise ValueError('expected 1 to 8 binary reply labels')
    def state(i):
        return type(i) is int and 0 <= i < len(outputs)
    if not state(start) or not isinstance(graph, list) or len(graph) != len(outputs):
        raise ValueError('bad reset or row count')
    if not all(isinstance(row, list) and len(row) == 2 and all(map(state, row)) for row in graph):
        raise ValueError('each state needs two valid successors')
    return start, outputs, graph


def oracle(start, outputs, graph):
    def probe(bits):
        q = start
        result = [outputs[q]]
        for b in bits:
            q = graph[q][int(b)]
            result.append(outputs[q])
        return ''.join(result)
    return probe


def compare(start, outputs, graph, initial, table):
    """Return shortest disagreement, or None after exploring all reachable pairs."""
    pairs, queue = set(), deque([(start, initial, '')])
    while queue:
        q, state, history = queue.popleft()
        if (q, state) in pairs:
            continue
        pairs.add((q, state))
        if int(outputs[q]) != state % 2:
            return history, pairs
        for b, target in enumerate(graph[q]):
            nibble = (table[state] >> (4*b)) & 15
            if not nibble & 8:
                raise ValueError('capture disabled')
            queue.append((target, nibble & 7, history + str(b)))
    return None, pairs


def fit(data):
    graph = read_graph(data)
    model = identify(oracle(*graph))
    program = model.compile(2048)
    bad, pairs = compare(*graph, model.initial, program.table)
    if bad is not None:
        raise ValueError('disagreement after ' + (bad or 'reset'))
    print(data['name'], 'states', len(model.transitions)//2, 'pairs', len(pairs),
          'probes', model.probes, 'ticks', model.clocks, 'initial', model.initial,
          'table', program.table.hex())
    print('bank SHA256', sha256(program.bank).hexdigest())
    return model, program


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path)
    parser.add_argument('--bank', type=Path, help='new 512-byte output file')
    parser.add_argument('--flip', type=int, choices=range(16), help='invert one reply by address')
    args = parser.parse_args()
    if args.flip is not None and args.bank:
        parser.error('cannot export a deliberately altered program')
    try:
        data = json.loads(args.file.read_bytes())
        model, program = fit(data)
        print('All reachable pairs agree. No simulation or saved pins used.')
        if args.flip is not None:
            altered = bytearray(program.table)
            altered[args.flip//2] ^= 1 << (4 * (args.flip%2))
            bad, _ = compare(*read_graph(data), model.initial, altered)
            print('Edited table. First mismatch after ' + bad if bad else 'Edit unreachable from reset.')
        if args.bank:
            with args.bank.open('xb') as file:
                file.write(program.bank)
    except (ValueError, OSError) as e:
        parser.error(str(e))


if __name__ == '__main__':
    main()
