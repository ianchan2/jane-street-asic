# SPDX-License-Identifier: Apache-2.0
"""Cases at the exact response depth and state limit."""


def boundaries(identify):
    # Zero clears the counter. One increments through seven then saturates.
    # States 0 and 2 have the same parity for every continuation up to length
    # five. Only six consecutive ones separate them at length six.
    for invert in (0, 1):
        def counter(bits):
            q = 0
            result = str(invert)
            for b in bits:
                q = min(q+1, 7) if b == '1' else 0
                result += str((q&1) ^ invert)
            return result

        m = identify(counter)
        p = m.compile(257)
        assert len(m.transitions) == 16
        assert (m.probes, m.clocks) == (1088, 11136)
        assert m.initial == invert
        assert p.words[64:68] == (0xe380 | invert << 3, 0x0dff, 0x0d00, 0)
        # Trace the one-input spine. Its eight vertices must be distinct.
        # Each zero edge returns to the initial state.
        code = m.initial
        seen = set()
        for q in range(8):
            assert code not in seen and code & 1 == (q & 1) ^ invert
            seen.add(code)
            assert p.table[code] & 15 == 8 | m.initial
            assert p.table[code] & 128
            next_code = p.table[code] >> 4 & 7
            if q == 7:
                assert next_code == code
            code = next_code

    # A ninth state can hide until sample eight, just past every probe for
    # an apparently constant target. Consistency cannot certify this bound.
    def late(bits):
        return ''.join(str(int(i>=8)) for i in range(len(bits)+1))

    fitted = identify(late)
    assert fitted.initial == 0 and fitted.transitions == {(0,0):0, (0,1):0}
    assert late('0' * 8)[-1] == '1'
