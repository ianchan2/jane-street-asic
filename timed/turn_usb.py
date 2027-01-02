"""Frozen EP0. UI3/4 are scripted RX, UO1/2/3 command a separate driver."""
import re


def analyze(stim, pins, edges):
    def require(ok, reason):
        if not ok:
            raise ValueError('EP0 ' + reason)

    def packet(hexdata):
        # Known wire bytes including check fields, low bit first. Sync then NRZI.
        level, ones, cells = 1, 0, []
        for value in bytes.fromhex('80' + hexdata):
            for bit in range(8):
                one = (value >> bit) & 1
                level ^= 0 if one else 3
                cells.append(level)
                ones = (ones + 1) * one
                if ones == 6:
                    level ^= 3
                    cells.append(level)
                    ones = 0
        return bytes(v for v in cells + [0, 0, 1] for _ in range(40))

    rx = bytearray()
    for row in stim.splitlines():
        count, value = row.split()
        v = int(value, 16)
        require(v < 1 << 18 and int(count) > 0, '60 MHz stimulus')
        rx.extend(bytes([(v >> 11) & 3]) * int(count))
    tx = bytes((int(w, 16) >> 17) & 7 for w in pins.splitlines())
    require(len(tx) == len(rx) == 512760, 'length')

    # Reconstruct the address change from wire requests, not device state or host receipts.
    read = 'c38006000100001200e0f4'
    peer = [(290303,'2d0010'), (291833,'c30005050000000000eaa1'),
            (297335,'6905d0'), (300305,'d2'), (304464,'690010'),  # no status ACK
            (311593,'2d05d0'), (313117,read), (318625,'690010'), (321589,'d3'),
            (325754,'690010'), (328735,'d2'), (332883,'2d0010'), (334401,read)]
    for lo, hi, packets in [(290303,340012,peer), (347044,368334,[
            (347044,'2d05d0'), (348539,read), (354173,'690010'), (359725,'d2'),
            (361302,'6905d0'), (366871,'d2')])]:
        expected = bytearray(b'\1' * (hi-lo))
        for tick, data in packets:
            frame = packet(data)
            expected[tick-lo:tick-lo+len(frame)] = frame
        require(rx[lo:hi] == expected, 'address exchange')

    # All enabled bursts, including EOP and the full final J. Everything else is parked.
    spans = [m.span() for m in re.finditer(rb'[\x04-\x07]+', tx)]
    code = dict(A='d2', Z='4b0000', P='4b120100020000000857e7', M='c3ff12785600010000d145', T='4b00013f8f')
    order = 'APPAA' + 'AZZZAP' + 'MMMTAAAPAPMTTA'
    require(len(spans) == len(order) and [a for a,b in spans if 290303 <= a < 368334] ==
            [295873,305944,320105,327234,352579,362782], 'retry or stale address')
    require(tx.count(1) == len(tx)-sum(b-a for a,b in spans), 'park')
    for (a,b), c in zip(spans, order):
        require(tx[a:b] == bytes(x+4 for x in packet(code[c])), 'packet or cadence')

    # Each expected wire transition must occur exactly once before the falling sample.
    def ps(half):
        return (half * 500000 + 30) // 60

    changes = {i: {} for i in range(1,len(tx)) if tx[i-1] != tx[i]}
    state, previous = 1, 0
    for row in edges.splitlines():
        t, d, word = row.split()
        i, now, new = int(t), ps(2*int(t)+1) + int(d), (int(word,16) >> 17) & 7
        require(now >= previous, 'unordered edges')
        previous = now
        if new != state:
            require(i in changes and 0 < int(d) and now < ps(2*i+2), 'unexpected edge')
            for bit in (1,2,4):
                if (new ^ state) & bit:
                    require(bit not in changes[i] and not ((tx[i]^new) & bit), 'glitch')
                    changes[i][bit] = now
            state = new
    skew, se0, se1 = [], [], []
    for i, times in changes.items():
        require(sum(times) == tx[i-1] ^ tx[i], 'missing edge')
        if 1 in times and 2 in times:
            skew.append(abs(times[1]-times[2]))
            first = min(times[1], times[2])
            start = max(first, times.get(4,first))
            width = max(times[1],times[2])-start
            if width > 0:  # transient single-ended states while enabled, excluding intended EOP
                (se1 if tx[i-1] & (1 if times[1] < times[2] else 2) == 0 else se0).append(width)
    starts, releases, leading, sync = [], [], [], []
    for a,b in spans:
        require(rx[a-200:b] == b'\0'*80 + b'\1'*(120+b-a), 'RX EOP or overlap')
        for i in range(a+40, a+280, 40):  # widths between opposite D- edges in SYNC
            sync.append(changes[i][1]-changes[i-40][1])
        starts.append(changes[a][4] - ps(2*(a-120)))
        k = rx.find(2,b)
        if k >= 0:
            require(rx[b:k] == bytes([1])*(k-b), 'non-J before next packet')
            releases.append(ps(2*k) - changes[b][4])
        else:
            require(b == spans[-1][1] and rx[b:] == b'\1'*(len(rx)-b), 'terminal idle')
        leading.append(max(changes[a].values()) - changes[a][4])
    require(min(releases)>0 and len(releases)==24, 'late release')
    require(len(skew)==926, 'D pair transition count')
    return dict(nominal_bps=1500000, sync_DM_bit_ps=[min(sync),max(sync)],
                replies=len(spans), status_ack=['absent','D3','D2'],
                post_ack_address=5, rx_J_to_enable_ps=[min(starts),max(starts)],
                release_to_next_K_min_ps=min(releases), max_enable_lead_ps=max(leading),
                max_pair_skew_ps=max(skew), transient_SE0_count_max_ps=[len(se0),max(se0,default=0)],
                transient_SE1_count_max_ps=[len(se1),max(se1,default=0)])


def challenge(stim, pins, events):
    """Reject a 10 ps enable gap and a spurious response to the old address."""
    key = b'320111 1882 ed0000\n'
    assert events.count(key)==1
    gap = events.replace(key,key+b'320111 3501 e50000\n320111 3511 ed0000\n')
    # Make UO3 active for one tick when the old address must be silent.
    i = 7*332966
    word = int(pins[i:i+6],16)
    assert word & 0x80000 == 0
    stale = pins[:i]+f'{word|0x80000:06x}'.encode()+pins[i+6:]
    for trace,edges,reason in [(pins,gap,'unexpected edge'),(stale,events,'retry or stale address')]:
        try:
            analyze(stim, trace, edges)
        except ValueError as exc:
            assert str(exc)=='EP0 '+reason
        else:
            raise AssertionError('missed '+reason)
