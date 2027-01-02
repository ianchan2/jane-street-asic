# SPDX-License-Identifier: Apache-2.0
"""Learn four responders through one bit, then run separate exams on the wrapper."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from fit import compare, fit, read_graph
from hidden import case as wire


def devices():
    data = json.loads((HERE/'devices.json').read_bytes())
    assert len(data) == len({d['name'] for d in data}) == 4
    # Finish every bank before opening the exam code.
    frozen = [fit(d) for d in data]
    assert len({p.bank for _, p in frozen}) == 4
    from fresh.exam import exam
    for d, (model, program) in zip(data, frozen):
        graph = read_graph(d)
        for code, bit in model.transitions:
            bad = bytearray(program.table)
            bad[code] ^= 1 << (4*bit)
            witness, _ = compare(*graph, model.initial, bad)
            assert witness and int(witness[-1]) == bit
        bits, replies = exam(d['name'])
        assert len(bits) == len(replies) == 2048 and set(bits+replies) <= set('01')
        assert len({bits[i:i+10] for i in range(len(bits)-9)}) == 1024
        state, outputs, edges = graph
        visited = set()
        for bit, expected in zip(bits, replies):
            visited.add((state, int(bit)))
            state = edges[state][int(bit)]
            assert outputs[state] == expected
        assert len(visited) == 2*len(edges)
        print(d['name'], 'exam transitions', len(visited), 'reply edits rejected', len(model.transitions))
        yield program, d['name'], bits, replies


if __name__ == '__main__':
    wire.main(HERE, devices, 4)
