# SPDX-License-Identifier: Apache-2.0
"""Infer a small synchronous responder through one wire. See test/hidden."""
from dataclasses import dataclass

if __package__:
    from .atlas_react import compile_react
else:
    from atlas_react import compile_react


@dataclass(frozen=True)
class Responder:
    initial: int
    transitions: dict
    probes: int
    clocks: int

    def compile(self, ticks):
        def step(state, bit):
            return self.transitions.get((state, bit), self.initial), True

        return compile_react(step, ticks, mode=2, capture_reply=True, initial=self.initial)


def identify(query):
    """query(bits) returns the reset output followed by one reply per bit.

    Assumes a deterministic Moore machine of at most eight reachable states.
    At most four distinguishable states per reply fit.
    The low bit of each assigned code is the reply. The other two can be
    observed on UO2 and UO3 but are never required from the original device.
    """
    observed = {}
    probes = clocks = 0

    def ask(bits):
        nonlocal probes, clocks
        result = query(bits)
        if (not isinstance(result, str) or len(result) != 1 + len(bits)
                or set(result) - {'0', '1'}):
            raise ValueError('need a reset bit and one reply bit per input')
        probes += 1
        clocks += len(bits)
        for i, y in enumerate(result):
            if observed.setdefault(bits[:i], y) != y:
                raise ValueError('inconsistent output for a repeated prefix')

    def signature(history):
        # Every shorter continuation appears as a prefix of a six-bit test.
        for n in range(64):
            extension = history + format(n, '06b')
            if extension not in observed:
                ask(extension)
        return ''.join(observed[history + s] for s in suffixes)

    suffixes = [''] + [format(n, f'0{k}b') for k in range(1, 7) for n in range(1 << k)]
    names = {}
    representatives = []
    counts = [0, 0]

    def encode(history):
        row = signature(history)
        if row in names:
            return names[row]
        reply = int(row[0])
        if counts[reply] == 4:
            raise ValueError(f'need more than four state codes with output {reply}')
        code = 2 * counts[reply] + reply
        counts[reply] += 1
        names[row] = code
        representatives.append((history, code))
        return code

    initial = encode('')
    transitions = {}
    # Appending a new representative schedules both its outgoing transitions.
    for history, source in representatives:
        for bit in (0, 1):
            transitions[source, bit] = encode(history + str(bit))

    for bits, reply in observed.items():
        state = initial
        for b in bits:
            state = transitions[state, int(b)]
        if str(state & 1) != reply:
            raise ValueError('learned model disagrees with a probe')
    return Responder(initial, transitions, probes, clocks)
