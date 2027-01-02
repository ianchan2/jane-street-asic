"""Three controls followed by two cold state probes. Compare simultaneous and isolated wire traffic."""
from array import array
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2])]
from fixture import Bench, host, join, receive
from monitor import check, SLOT
from probes import extra, storage

if not __debug__:
    raise SystemExit("Assertions required")
TRIALS = json.loads((HERE / 'vectors.json').read_bytes())
PROBES = extra(TRIALS)
STORES = storage(TRIALS)
SPAN = len(TRIALS) * SLOT


def schedule():
    _, (image, _) = join({k: (HERE / (k+'.asm')).read_text() for k in 'ABD'})
    b, offsets = Bench(90), []
    for active, trials in [('A', TRIALS), ('ABD', TRIALS), ('BD', TRIALS), ('A', PROBES), ('A', STORES)]:
        b.boot(image)
        for k in 'ABD':
            if k in active:
                b.cmd(host.service(k, 5))
            else:
                b.tick(96)
        b.tick(512)
        start = b.tick(len(trials)*SLOT)
        offsets.append(start)
        for j, v in enumerate(trials):
            at = start + SLOT * j
            period = v['bit_ticks']
            data = bytes.fromhex(v['wire_hex'])
            if 'A' in active:
                b.overlay(at, 24, ui_mask=8)
                for i, val in enumerate(data):
                    bits = [0] + [(val >> k) & 1 for k in range(8)] + [int(i != v['bad_stop_byte'])]
                    for k, bit in enumerate(bits):
                        if not bit:
                            b.overlay(at + 64 + (12*i+k)*period, period, ui_mask=16)
            if 'B' in active:
                anchor = at + 64 + (len(data)-1)*12*period
                b.overlay(anchor+300, 80 if j & 1 else 24, ui_mask=32)
                b.overlay(anchor+310, 80 if j & 2 else 24, ui_mask=64)
        b.tick(32)
    return b, offsets


def peers(pins, j):
    v = TRIALS[j]
    anchor = 64 + (len(bytes.fromhex(v['wire_hex']))-1)*12*v['bit_ticks']
    tx, pulse = anchor+359, anchor+367
    byte = 0xc9 if j & 1 else 0x36
    width = 160 if j & 2 else 96
    # Reconstruct B from active-low drive enables at bit centers.
    seen = sum(int(not (pins[tx+48+32*i] & 0x1000)) << i for i in range(8))
    assert seen == byte, (v['id'], seen, byte)
    for i, p in enumerate(pins):
        bit = (i-tx)//32
        low = bit == 0 or (1 <= bit <= 8 and not byte & (1 << (bit-1)))
        expected = int(low) << 12 | int(pulse <= i < pulse+width) << 10
        assert p & 0x1414 == expected, (v['id'], i, hex(p), hex(expected))
    return seen, width


def verdict(folder, trace):
    b, starts = schedule()
    assert len(receive(folder, trace)) == 8
    assert json.loads((folder/'calls.json').read_bytes())['calls'] == b.calls
    # Decode the actual test input and compare to the programmed experiment.
    stimulus = array('I')
    for line in (folder/'stim.txt').read_text().splitlines():
        n, word = line.split()
        stimulus.extend(array('I', [int(word, 16)])*int(n))
    assert stimulus == b.stim
    pins = [int(x, 16) for x in trace.read_bytes().splitlines()]
    assert len(pins) == len(b)
    a, both, bd = [pins[t:t+SPAN] for t in starts[:3]]
    results = [check(TRIALS, stimulus[t:t+SPAN], out) for t, out in zip(starts, (a, both))]
    assert results[0] == results[1]
    overlap = 0
    for i, (x, y, z) in enumerate(zip(a, both, bd)):
        # Data, OE and all dedicated non-host outputs. No unrelated activity.
        if x & 0xfefeff != 0xf20000 or z & 0xfeebff != 0xf20000 or y & 0xfeffff != (x | z) & 0xfeffff:
            raise AssertionError(('isolation', i, hex(x), hex(y), hex(z)))
        overlap += int(y & 0x1500 == 0x1500)
    assert overlap > 0
    def isolated(t, rows):
        end = t + len(rows)*SLOT
        assert all(p & 0xfefeff == 0xf20000 for p in pins[t:end])
        return check(rows, stimulus[t:end], pins[t:end])

    more = isolated(starts[3], PROBES)
    stores = isolated(starts[4], STORES)
    print('90 MHz | clocks', len(b), '| first slots', *starts, '| A+B+D all driving low', overlap)
    print('id input / outcome / response / latency from C / B byte / D low ticks')
    for j, row in enumerate(results[1]):
        lo = j*SLOT
        byte, width = peers(bd[lo:lo+SLOT], j)
        status = row['rejection'] or row['decision']
        if row['ignore_reply']:
            status += ' (reply discarded)'
        if row['retry_of']:
            status += ' of ' + row['retry_of']
        print(row['id'], row['wire_hex'], '/', status, '/', row['reply_hex'] or '-',
              '/', row['latency'] or '-', '/', f'{byte:02x}', '/', width)

    print('After rejection / previous receipt and CRC, then fresh requests')
    for row in more:
        if row['id'].startswith(('after-', 'fresh-')):
            print(row['id'], row['wire_hex'], '/', row['decision'], '/', row['reply_hex'])

    print('After a new request / same sequence with different check byte')
    for a, b in zip(stores[::2], stores[1::2]):
        assert (a['decision'], b['decision']) == ('new', 'retry')
        assert a['reply_hex'] == b['reply_hex']
        print(a['id'], b['id'], '/', a['reply_hex'], '/', b['reply_hex'])


def kit():
    # Preserve the original challenge inventory and pin the current replay inputs.
    assert hashlib.sha256((HERE/'KIT.sha256').read_bytes()).hexdigest() == '5401016b7aa16975a0fa36da6eb02d57d00a93ea6bd150d4328ac8a042ced792'
    replay = {
        'tools/atlas_asm.py': '91ca48fc8ad1fe45cc156e6b632e113cfcfaedd68662817fe6429e160a7725bd',
        'docs/guide.md': '8b9a95040ab5e872848fd444eb68bc563052f3db84e195bf53fce48a305b598d',
        'docs/host.md': '2f5c77b311ce1df8e96f526851734caecbea7f4328fcc581b206829465f4674e',
        'docs/isa.md': '0f325991f031e566a67e7994dc42b0c3473a2fc82e0e27cbd5781f7cde2b78e5',
    }
    for line in (HERE/'KIT.sha256').read_text().splitlines():
        digest, name = line.split()
        path = (HERE if name in ('SPEC.md', 'vectors.json') else HERE.parents[2]) / name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == replay.get(name, digest), path
    assert hashlib.sha256((HERE/'A.asm').read_bytes()).hexdigest() == (
        '8ec1536328618cd9e597fd91b2dc6b1fafeaa891deeeb988bd9b4ed400822794')


if __name__ == '__main__':
    kit()
    op, out = sys.argv[1], Path(sys.argv[2])
    if op == 'make':
        out.mkdir()
        schedule()[0].save(out)
    elif op == 'check':
        verdict(out, Path(sys.argv[3]))
    else:
        raise SystemExit('make DIR or check DIR TRACE')
