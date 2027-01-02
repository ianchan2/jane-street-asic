# SPDX-License-Identifier: Apache-2.0
"""What would the four exams miss? Change one fact about each device."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from exam import exam


def check(data):
    bits, expected = exam(data['name'])
    start, reply, edges = data['reset'], list(data['reply']), data['next']
    states = range(len(edges))

    def difference(q):
        for k, (b, y) in enumerate(zip(bits, expected)):
            q = edges[q][int(b)]
            if reply[q] != y:
                return k
        return None

    assert difference(start) is None
    wrong = []
    for state in states:
        if state != start:
            wrong.append(difference(state))
        label = reply[state]
        reply[state] = '1' if label == '0' else '0'
        wrong.append(difference(start))
        reply[state] = label
        for bit in range(2):
            target = edges[state][bit]
            for alternative in states:
                if target != alternative:
                    edges[state][bit] = alternative
                    wrong.append(difference(start))
            edges[state][bit] = target
    if None in wrong:
        raise ValueError('an edit survived ' + data['name'])
    print(data['name'], len(wrong), 'edits, last detected at index', max(wrong))
    return len(wrong)


if __name__ == '__main__':
    devices = json.loads(Path(__file__).with_name('devices.json').read_bytes())
    assert sum(map(check, devices)) == 422
