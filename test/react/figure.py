# SPDX-License-Identifier: Apache-2.0
"""Render two aligned windows from recorded UO1, checking actual UI3 strobes."""
import gzip
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parent))
from case import plan, HERE

with TemporaryDirectory() as tmp:
    stimulus, records, _ = plan(Path(tmp), True)
pins = gzip.decompress((HERE/'live.hex.gz').read_bytes()).splitlines()
a,b = [start for impl, period, start, bits in records
       if period==6 and impl in ('branch','table') and bits=='000000000000111']
cells=5
width=cells*6
values=lambda t: [int(x,16)>>17 & 1 for x in pins[t:t+width]]
clock=lambda t: [x>>11 & 1 for x in stimulus[t:t+width]]
assert clock(a)==clock(b)==[1,0,0,0,0,0]*cells
rows=[('UI3',clock(a),'#63788a'),('Branch',values(a),'#ad4a24'),('Table',values(b),'#00695e')]
assert rows[1][1][:6]==[1,1,1,1,0,0] and rows[2][1][:6]==[1,1,0,0,0,0]
out=['''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 804 282" role="img" aria-labelledby="title desc">
<title id="title">One new zero every six clocks</title>
<desc id="desc">The branch program changes UO1 at tick four, one tick after the deadline. The table changes it at tick two.</desc>
<rect width="804" height="282" rx="12" fill="#f3f6f5"/>
<g font-family="system-ui,sans-serif" fill="#122e43">
<text x="23" y="34" font-size="21" font-weight="600">A new zero every six clocks</text>
<text x="776" y="33" text-anchor="end" font-size="15">UO1 read at +3</text>''']
x=lambda i:125+21*i
for i in range(width):
    if i%6==3:
        out.append(f'<rect x="{x(i)}" y="48" width="21" height="181" fill="#e7dcba"/>')
    out.append(f'<path d="M{x(i)} 48v181" stroke="{("#adc0ca" if i%6==0 else "#dce4e8")}"/>')
    if i<6:
        out.append(f'<text x="{x(i)+10}" y="247" font-size="13" text-anchor="middle">{i}</text>')
for n,(name,row,color) in enumerate(rows):
    y=61+63*n
    trace=''.join(('M' if not k else 'V')+(str(x(k))+' ' if not k else '')+str(y+27*(1-value))+f'H{x(k+1)}' for k,value in enumerate(row))
    out.append(f'<text x="23" y="{y+21}" font-size="18" fill="{color}" font-weight="600">{name}</text>')
    out.append(f'<path d="{trace}" fill="none" stroke="{color}" stroke-width="3.4"/>')
    if n:
        for i in range(3,width,6):
            out.append(f'<circle cx="{x(i)+10}" cy="{y+27*(1-row[i])}" fill="{color}" r="5"/>')
out.append('''<text x="23" y="268" font-size="14">Clock after rising UI3</text>
<text x="776" y="264" text-anchor="end" font-size="15">Five reads  ·  Branch misses 5  ·  Table misses 0</text>
</g></svg>''')
data='\n'.join(out)+'\n'
if '--check' in sys.argv:
    assert data==(HERE/'reply.svg').read_text()
else:
    (HERE/'reply.svg').write_text(data)
