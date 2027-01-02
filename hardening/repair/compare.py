"""Strict stream comparison against the archived Atlas GDS. No CAD or geometry rewriting."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from struct import Struct
import sys

SOURCE = Path(__file__).resolve().parents[2] / 'physical/tt_um_ianchan2_proto.gds'
PIN = '1d14a212a7f72822e3ad2e75a3eba9c9593054b9d0a23da03fa039513d043c45'
TOP = 'tt_um_ianchan2_proto'
HEAD = Struct('>HH')
KINDS = {0x0800:'BOUNDARY', 0x0900:'PATH', 0x0a00:'SREF', 0x0b00:'AREF',
         0x0c00:'TEXT', 0x1500:'NODE', 0x2d00:'BOX'}
# Tags include the datatype. A zero here denotes variable payload length.
SIZE = {0x0002:6, 0x0102:28, 0x0206:0, 0x0305:20, 0x0400:4, 0x0502:28,
        0x0606:0, 0x0700:4, **dict.fromkeys(KINDS, 4),
        0x0d02:6, 0x0e02:6, 0x0f03:8, 0x1003:0, 0x1100:4, 0x1206:0,
        0x1302:8, 0x1602:6, 0x1701:6, 0x1906:0, 0x1a01:6, 0x1b05:12, 0x1c05:12,
        0x2102:6, 0x2601:6, 0x2a02:6, 0x2b02:6, 0x2c06:0, 0x2e02:6, 0x2f03:8,
        0x3003:8, 0x3103:8, 0x3401:6}
FIELDS = {k for k in SIZE if k >= 0x0d00 and k not in KINDS and k not in (0x1100,0x3401)}

@dataclass
class Cell:
    start: int
    first: int
    end: int
    count: int

def parse(raw):
    data = bytearray(raw)
    dates = {}
    cells = {}
    p = 0
    def fail(msg):
        raise ValueError(f'offset {p}: {msg}')
    def take(allowed):
        nonlocal p
        if p + 4 > len(data):
            fail('missing or truncated record')
        n, tag = HEAD.unpack_from(data, p)
        if tag not in allowed:
            fail(f'unexpected tag 0x{tag:04x}')
        if n < 4 or n % 2 or p+n > len(data) or SIZE[tag] not in (0, n):
            fail(f'bad size {n} for 0x{tag:04x}')
        if tag == 0x1003 and (n < 12 or (n-4) % 8):
            fail('bad XY size')
        start = p
        p += n
        return tag, start
    def date(start):
        dates[start] = data[start+4:start+28].hex()
        data[start+4:start+28] = bytes(24)

    take((0x0002,))
    date(take((0x0102,))[1])
    take((0x0206,))
    take((0x0305,))
    prefix = p
    beginnings = set(KINDS) | {0x0700}
    fields = FIELDS | {0x1100}
    while True:
        t, start = take((0x0502,0x0400))
        if t == 0x0400:
            break
        date(start)
        _, pos = take((0x0606,))
        name = data[pos+4:p].decode('ascii').removesuffix('\0')
        if not name or '\0' in name or name in cells:
            fail('missing, invalid or duplicate STRNAME')
        if p+4 <= len(data) and HEAD.unpack_from(data,p)[1] == 0x3401:
            take((0x3401,))
        first, count = p, 0
        while True:
            tag, _ = take(beginnings)
            if tag == 0x0700:
                break
            count += 1
            xy = False
            while True:
                field, _ = take(fields)
                if field == 0x1100:
                    if not xy:
                        fail('element lacks XY')
                    break
                if field == 0x1003:
                    xy = True
        cells[name] = Cell(start, first, p, count)
    if p != len(data) or TOP not in cells:
        fail('trailing bytes or missing Atlas top')
    receipt = dict(bytes=len(raw), sha256=sha256(raw).hexdigest(),
                   date_zeroed_sha256=sha256(data).hexdigest(),
                   structures=len(cells), elements=sum(c.count for c in cells.values()),
                   library_date_hex=dates[6],
                   structure_date_hex={name:dates[c.start] for name,c in cells.items()})
    return data, data[:prefix], cells, receipt

def elements(data, cell):
    # Second pass over already validated records, retaining complete binary elements.
    p = cell.first
    for _ in range(cell.count):
        start = p
        while True:
            n, tag = HEAD.unpack_from(data,p)
            p += n
            if tag == 0x1100:
                break
        yield bytes(data[start:p])
    if p != cell.end - 4:
        raise ValueError('element boundary drift')

def compare(left, right):
    exact = left == right
    a, ah, ac, ar = parse(left)
    b, bh, bc, br = parse(right)
    common = ac.keys() & bc.keys()
    changed = [name for name in sorted(common)
               if ar['structure_date_hex'][name] != br['structure_date_hex'][name]]
    diffs = {}
    reordered = {}
    if ah != bh:
        diffs['library_header'] = True
    if ac.keys() != bc.keys():
        diffs.update(missing_cells=sorted(ac.keys()-bc.keys()), extra_cells=sorted(bc.keys()-ac.keys()))
    for name in sorted(common):
        x,y = ac[name],bc[name]
        if memoryview(a)[x.start:x.end] == memoryview(b)[y.start:y.end]:
            continue
        if a[x.start:x.first] != b[y.start:y.first]:
            diffs.setdefault('structure_headers',[]).append(name)
            continue
        count = Counter(elements(a, x))
        count.subtract(elements(b, y))
        lost = sum(v for v in count.values() if v > 0)
        added = -sum(v for v in count.values() if v < 0)
        if lost or added:
            example = next(k for k,v in count.items() if v)
            diffs.setdefault('element_deltas',{})[name] = dict(
                missing=lost, extra=added, sample_type=KINDS[HEAD.unpack_from(example)[1]],
                sample_sha256=sha256(example).hexdigest(), sample_reference_minus_candidate=count[example])
        else:
            reordered[name] = x.count
        del count
    in_order = list(ac) == list(bc)
    status = ('different' if diffs else 'identical' if exact else 'dates_only' if a == b else
              'element_order_normalized' if reordered else 'structure_order_normalized')
    return dict(status=status, reference=ar, candidate=br, raw_equal=exact,
                library_date_changed=ar['library_date_hex'] != br['library_date_hex'],
                changed_structure_dates=changed, equal_after_date_zeroing=a == b,
                same_cell_sequence=in_order, reordered_cell_element_counts=reordered,
                differences=diffs)

if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: python3 compare.py NEW.gds')
    try:
        base = SOURCE.read_bytes()
        if sha256(base).hexdigest() != PIN:
            raise ValueError('incorrect reference SHA-256')
        report = compare(base, Path(sys.argv[1]).read_bytes())
    except (ValueError, OSError) as e:
        print(json.dumps(dict(status='invalid', error=str(e))))
        sys.exit(2)
    print(json.dumps(report, indent=2))
    sys.exit(int(bool(report['differences'])))
