"""Build Atlas.html offline from the Markdown, diagrams and saved pin data."""
from collections import deque
from pathlib import Path
import subprocess,html,sys,re,json,base64
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'guide'))
from data import architecture
from workbench.emit import body as circuit
from record import capture
from figure import render as timing_figure
here=Path(__file__).resolve().parent
tree=[
    ('Overview', [('intro','Atlas'),('trials','Experiment tour')]),
    ('Capabilities', [('table','Turn a wheel'),('react','Transition tables'),('bench','Program a lane'),('shadow','Sensor replay'),('shadow-notes','Learning on chip'),('round','Eight programs'),('ring','Two chips'),('two-chips','How they connect'),('workbench','Browser circuit'),('pace','Rate viewer'),('rates','Measuring bit time'),('experiment','Six at once'),('challenge','A new protocol')]),
    ('Architecture', [('guide','How a lane works')]),
    ('Design process', [('history','Design history'),('method','Design decisions'),('physical','Physical design')]),
    ('Verification', [('verification','Checking the pins'),('inspection','View the traces')]),
    ('Programming', [('first-program','First program'),('peripherals','Serial ports'),('usb','A USB token'),
                     ('protocols','Protocol experiments'),('catalogue','Examples')]),
    ('Reference', [('lanes','Pin map and assembly'),('isa','Instruction set'),('host','Host interface'),
                   ('hardening','Layout inputs'),('credits','Credits')]),
]
def file(i):
    if i=='table':return root/'guide/workbench/table.html.in'
    if i=='shadow':return root/'guide/shadow.html.in'
    if i=='shadow-notes':return root/'test/shadow/README.md'
    if i=='round':return root/'test/round/README.md'
    if i=='ring':return root/'guide/ring.html.in'
    if i=='two-chips':return root/'test/ring/README.md'
    if i=='bench':return root/'guide/workbench/panel.html.in'
    if i=='workbench':return root/'guide/workbench/README.md'
    if i == 'pace':return root/'guide/pace.html.in'
    if i == 'rates':return root/'test/pace/README.md'
    if i == 'first-program': return root/'docs/pulse.md'
    return root/('README.md' if i=='intro' else 'docs/inspect.html' if i=='trace' else 'docs/'+i+'.md')
ids={file(i):i for _,rows in tree for i,n in rows}
ids[root/'docs/inspect.html']='trace'
ids[root/'guide/lab.html.in']='interactive'
ids[root/'guide/placement.html']='placement'
ids[root/'guide/signals.html.in']='signals'
src={}
esc=html.escape
slug=lambda s:re.sub('[^a-z0-9 -]+','',s.lower()).replace(' ','-')
# Queue each source once. Supporting Markdown can link back to a parent
# document or forward to a file not yet referenced by the main guide.
pending=deque()
def source(p):
    if p not in src:
        src[p]='source-'+slug(p.relative_to(root).as_posix())
        pending.append(p)
    return src[p]

def link(t):
    label,url=t.split('](',1)
    label=label.strip('![')
    url=url[:-1]
    if url.startswith('https://') or url.startswith('http://'):
        return '<a rel="noopener noreferrer" target="_blank" href="'+esc(url)+'">'+inline(label)+'</a>'
    name,_,sub=url.partition('#')
    p=(page.parent/name).resolve() if name else page
    assert p.is_relative_to(root) and p.is_file(),str(p)
    if p==root/'Atlas.html' and sub:
        return '<a href="#'+esc(sub)+'">'+inline(label)+'</a>'
    if t.startswith('!') and p.name == 'simultaneous.svg':
        def data(blob):
            return 'data:image/svg+xml;base64,' + base64.b64encode(blob).decode()
        narrow=data(timing_figure(records,compact=True).encode())
        return (f'<picture class="figure widths"><source media="(max-width:680px)" srcset="{narrow}">'
                f'<img alt="{esc(label)}" src="{data(p.read_bytes())}"></picture>')
    if t.startswith('!'):
        figure_class='figure widths' if p.name in ('live.svg','die.svg') else 'figure'
        return '<span class="'+figure_class+'"><img alt="'+esc(label)+'" src="data:image/svg+xml;base64,'+base64.b64encode(p.read_bytes()).decode()+'"></span>'
    if p in ids:key=ids[p]
    elif p.suffix in ('.gz', '.png', '.gds', '.bin') or p.stat().st_size>=550000:
        # Leave large artifacts such as the gate netlist in the extracted tree.
        path=p.relative_to(root).as_posix()
        return f'<a href="{esc(path)}" target="_blank" rel="noopener noreferrer">{inline(label)}</a>'
    else:key=source(p)
    return f'<a href="#{key}'+('--'+sub if sub else '')+'">'+inline(label)+'</a>'
def inline(s):
    bits=re.split(r'(!?\[[^\]\n]+\]\([^)\n]+\)|`[^`\n]+`|\*\*[^*]+\*\*|\*[A-Za-z]+\*)',s)
    def one(t):
        if t.startswith('`'):return '<code>'+esc(t[1:-1])+'</code>'
        if t.startswith('**'):return '<strong>'+inline(t[2:-2])+'</strong>'
        if t.startswith('*'):return '<em>'+esc(t[1:-1])+'</em>'
        return link(t)
    return ''.join(one(t) if i%2 else esc(t) for i,t in enumerate(bits))
def render(text,i):
    rows=text.splitlines()
    result=[]
    add=result.append
    while rows:
        a=rows.pop(0)
        if not a:continue
        if i=='intro' and a.startswith('[Download the ZIP]('):continue
        if a.startswith('    '):
            code=[a[4:]]
            while rows and rows[0].startswith('    '):code.append(rows.pop(0)[4:])
            add('<pre>'+esc('\n'.join(code))+'</pre>')
        elif a.startswith('```'):
            code=[]
            while rows[0]!='```':code.append(rows.pop(0))
            rows.pop(0)
            if a=='```diff':
                lines=['<span class="'+{'+':'add','-':'cut'}.get(v[:1],'')+'">'+esc(v)+'</span>' for v in code]
                add('<pre class="diff">'+''.join(lines)+'</pre>')
            else:add('<pre>'+esc('\n'.join(code))+'</pre>')
        elif a.startswith('|'):
            def cells(s):return s.strip('|').split('|')
            top=cells(a)
            assert re.fullmatch(r'[\- :|]+',rows.pop(0))
            if i=='catalogue':
                add('<label for="filter">Find an example</label><input type="search" id="filter" placeholder="Try USB, Manchester or MIDI"><div id="cat-total"></div>')
            add('<div class="table"><table class="'+('cat' if i=='catalogue' else '')+'"><thead><tr>'+''.join('<th>'+inline(s.strip())+'</th>' for s in top)+'</tr></thead><tbody>')
            while rows and rows[0].startswith('|'):
                c=cells(rows.pop(0))
                assert len(c)==len(top),c
                add('<tr>'+''.join('<td>'+inline(s.strip())+'</td>' for s in c)+'</tr>')
            add('</tbody></table></div>')
        elif a.startswith('#'):
            n=len(a.split(' ',1)[0])
            title=a[n+1:]
            add(f'<h{n} id="{i}--{slug(title)}">'+inline(title)+f'</h{n}>')
        elif re.match(r'(?:[-*]|\d+\.) ',a):
            tag='ol' if a[0].isdigit() else 'ul'
            add('<'+tag+'>')
            while True:
                while rows and rows[0].startswith('  '):a+=' '+rows.pop(0).lstrip()
                add('<li>'+inline(a.split(' ',1)[1])+'</li>')
                if not rows or not re.match(r'(?:[-*]|\d+\.) ',rows[0]):break
                a=rows.pop(0)
            add('</'+tag+'>')
        else:
            while rows and rows[0] and not re.match(r'(?:#|[|]|```|    |[-*] |\d+\. )',rows[0]):
                a+=' '+rows.pop(0)
            add('<p>'+inline(a)+'</p>')
    return '\n'.join(result)
nav=''.join('<div><b>'+title+'</b>'+''.join(f'<a href="#{i}">{label}</a>' for i,label in rows)+'</div>' for title,rows in tree)
recordings=capture()
records=json.loads(recordings)
arts=[]
for page,i in ids.items():
    if i in ('signals','interactive'):
        body=page.read_text()
    elif i=='table':
        body=page.read_text()
    elif i=='shadow':
        table=subprocess.check_output([sys.executable,'-IB',here/'shadow.py'],text=True)
        body=page.read_text().replace('SHADOW_ROWS',table)
    elif i=='ring':
        table=subprocess.check_output([sys.executable,'-IB',here/'relay.py'],text=True)
        body=page.read_text().replace('RELAY_ROWS',table)
    elif i=='bench':
        body=circuit()
    elif i=='pace':
        table=subprocess.check_output([sys.executable,'-IB',here/'pace.py'],text=True)
        body=page.read_text().replace('PACE_RECORDS',table)
    elif i=='placement':
        body='<iframe id="placed" title="Placed cells and routed nets" srcdoc="'+esc(page.read_text().replace('./gds_render.png','./guide/gds_render.png'))+'"></iframe>'
    elif i=='trace':
        trace=page.read_text().replace('href="../examples/before.asm"','target="_parent" href="#source-examplesbeforeasm"').replace('href="../examples/after.asm"','target="_parent" href="#source-examplesafterasm"').replace('href="host.md"','target="_parent" href="#host"')
        for p in ['before','after']:source(root/f'examples/{p}.asm')
        body='<iframe title="Interactive digital trace" id="frame" srcdoc="'+esc(trace)+'"></iframe>'
    else:
        body=render(page.read_text(),i)
    arts.append(f'<article id="{i}">{body}</article>')
while pending:
    page=pending.popleft()
    i=src[page]
    name=esc(page.relative_to(root).as_posix())
    if page.suffix=='.md':
        body=(f'<p class="source-path"><a href="{name}" target="_blank" rel="noopener noreferrer">{name}</a> · Use Back to return.</p>'
              +render(page.read_text(),i))
    else:
        body=f'<h1>{name}</h1><p>Use Back to return.</p><pre>'+esc(page.read_text())+'</pre>'
    arts.append(f'<article class="srcpage" id="{i}">{body}</article>')
s=(here/'reader.html.in').read_text().replace('NAV_HTML',nav).replace('STAGE_LABEL','6AD8 · '+('RTL PREVIEW' if (root/'DRAFT').exists() else 'GATE REPLAY')).replace('ARTICLE_HTML','\n'.join(arts))
if (root/'evidence/waves.json').exists():
    waves=json.loads((root/'evidence/waves.json').read_bytes())
    more=json.loads((root/'evidence/packet-waves.json').read_bytes())
    assert not set(waves).intersection(more)
    for trials in more.values():
        for trial in trials:
            trial['supplement']=True
    plots=root/'evidence/collection/waves.json'
    third=json.loads(plots.read_bytes()) if plots.is_file() else {}
    rows=[line.split('](',1)[0][3:] for line in (root/'docs/catalogue.md').read_text().splitlines()
          if line.startswith('| [') and '**Set 3.**' in line]
    assert len(rows)==len(third) and set(rows)==set(third), 'Set 3 plots and catalogue rows differ'
    assert not (set(waves) | set(more)).intersection(third)
    for trials in third.values():
        for trial in trials:
            trial['collection']=True
    fourth=json.loads((root/'evidence/set4/waves.json').read_bytes())
    rows=[line.split('](',1)[0][3:] for line in (root/'docs/catalogue.md').read_text().splitlines()
          if line.startswith('| [') and '**Set 4.**' in line]
    assert len(rows)==len(fourth) and set(rows)==set(fourth)
    assert not (set(waves) | set(more) | set(third)).intersection(fourth)
    for trials in fourth.values():
        for trial in trials:
            trial['set4']=True
    blob=json.dumps({**waves,**more,**third,**fourth},separators=(',',':')).replace('<','\\u003c')
    panel=(here/'bench-panel.html.in').read_text().replace('TRACE_TABLE',blob).replace('CAPTURE_KIND','RTL OBSERVATIONS' if (root/'DRAFT').exists() else 'MATCHED PIN OBSERVATIONS')
    s=s.replace('</body></html>',panel+'</body></html>')
from html.parser import HTMLParser
class Links(HTMLParser):
    def __init__(self):super().__init__();self.ids=[];self.anchors=set()
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if 'id' in d:self.ids.append(d['id'])
        if d.get('href','').startswith('#'):self.anchors.add(d['href'][1:])
s=s.replace('LAB_SCRIPT',(here/'lab.js').read_text().replace('ACTUAL_CUTS',architecture()))
if timing_figure(records)!=(root/'docs/simultaneous.svg').read_text():
    raise ValueError('rebuild docs/simultaneous.svg with guide/figure.py')
s=s.replace('SIGNAL_SCRIPT',(here/'signals.js').read_text().replace('PIN_RUNS',recordings))
q=Links();q.feed(s);q.close()
assert len(set(q.ids))==len(q.ids)
assert not q.anchors-set(q.ids),q.anchors-set(q.ids)
target = root/'Atlas.html'
if '--check' in sys.argv:
    if target.read_bytes() != s.encode():
        raise SystemExit('Atlas.html is out of date')
else:
    target.write_bytes(s.encode())
print(len(s),'characters',len(q.anchors),'anchors',len(src),'embedded sources')
