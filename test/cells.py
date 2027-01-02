# SPDX-License-Identifier: Apache-2.0
"""Read-only fixed-export structural and cell table crosscheck. Python 3.9+, no CAD."""
import json, re, runpy, sys
from hashlib import sha256
from itertools import product
from pathlib import Path

if not __debug__:
    raise SystemExit('Assertions required')
if len(sys.argv) != 3:
    raise SystemExit('Usage: python3 -IB test/cells.py LIBS_REF FULL_EQUIV_LOG_DIR')
repo = Path(__file__).resolve().parents[1]
ref = Path(sys.argv[1])
saved = Path(sys.argv[2])

def pinned(path, digest):
    data = path.read_bytes()
    assert sha256(data).hexdigest() == digest, path
    return data.decode()

profile = json.loads(pinned(repo/'examples/extensions/profile.json',
    '5f4a46911b9968b7d470660dd05a9221b0a5900acc1a7d977946d2581262c11e'))
net = pinned(repo/'physical/gates.v',profile['files']['physical/gates.v'])
checker = repo/'test/equiv.py'
pinned(checker,'ec64717fdb65651e114777b042c65ea4a2bdd435bd3b3051498fe988a170961d')
formulas = runpy.run_path(str(checker))['GATES']  # definitions only
def lib(suffix):
    key = f'sg13cmos5l_stdcell/verilog/sg13cmos5l_{suffix}.v'
    return re.sub(r'//[^\n]*','',pinned(ref/key,profile['models'][key]))
models = dict(re.findall(r'^module (\w+)\s*\(.*?\);(.*?)endmodule',lib('stdcell'),re.S|re.M))
udp = dict(re.findall(r'^primitive (\w+)\s*\(.*?\btable\b(.*?)endtable',lib('udp'),re.S|re.M))

def table(op, args, old):
    hits = set()
    for row in udp[op].split(';'):
        if not row.strip(): continue
        pat, *state, out = [s.strip() for s in row.split(':')]
        argspec = pat.split()
        assert len(argspec) == len(args)
        if state and state[0] not in ('?',str(old)): continue
        if all(s == '?' or s == str(a) or (s=='b' and a in [0,1])
               for s,a in zip(argspec,args)):
            hits.add(old if out=='-' else int(out))
    assert len(hits)==1,(op,args,hits)
    return hits.pop()

def expression(text,p):
    # Only the submitted unary/binary formulas and nested parenthesized muxes.
    value = re.sub(r'\w+',lambda m:str(p[m[0]]),text)
    while '?' in value:
        value,n = re.subn(r'\(?([01])\?([01]):([01])\)?',
                          lambda m:m[2] if m[1]=='1' else m[3],value)
        assert n
    assert re.fullmatch(r'[01()~&|^]+',value)
    return eval(value,{'__builtins__':{}}) & 1

def truth(master,kind):
    body = models[master].split('specify')[0]
    # USE_POWER_PINS undefined, keep its else blocks.
    body = re.sub(r'`ifdef USE_POWER_PINS.*?(?:`else(.*?))?`endif',r'\1',body,flags=re.S)
    ports = lambda t: re.findall(r'\w+', ' '.join(re.findall(r'\b'+t+r'\s+([^;]+);',body)))
    names,out = ports('input'),ports('output')
    if not out:
        assert kind in ('fill','decap','antennanp')
        return set(names),None,0
    pin, = out
    seq = kind=='dfrbpq'
    expr = formulas.get(kind,{'buf':'A','dlygate4sd2':'A','dlygate4sd3':'A'}.get(kind))
    steps = re.findall(r'\b(\w+)\s*\(([^;]+)\)\s*;',body)
    count = 0
    for vec in product((0,1),repeat=(4 if seq else len(names))):
        wires = {'0':0,"1'b1":1,"1'b0":0}
        if seq:
            old,d,clk,notify = vec
            wires.update(delayed_CLK='(01)' if clk else '(10)',delayed_D=d,
                         delayed_RESET_B=1,power_aware_notifier=notify)
            want = d if clk else old
        else:
            old = None
            wires.update(zip(names,vec))
            want = expression(expr,wires) if expr else {'tiehi':1,'tielo':0}[kind]
        for op,args in steps:
            dst,*inputs=[a.strip() for a in args.split(',')]
            xs = [wires[a] for a in inputs]
            if op.startswith('ihp_'): bit=table(op,xs,old)
            elif op == 'and': bit=all(xs)
            elif op == 'or': bit=any(xs)
            elif op == 'xor': bit=sum(xs)%2
            elif op in ('not','buf'):
                x, = xs
                bit=x^(op=='not')
            else: raise AssertionError(op)
            assert dst not in wires
            wires[dst]=int(bit)
        assert wires[pin]==want,(master,vec,wires[pin],want)
        count+=1
    return set(names),pin,count

# Independently split all statements at semicolons, preserving macro bus order.
ports, drivers, ff, ram, names, clocks = {}, {}, {}, {}, set(), []
ops, passthrough, producers = {}, {}, set()
for stmt in net.split(';'):
    s = stmt.split()
    if not s or s[0] in ('module','endmodule','wire','input','output'): continue
    master,inst,body=stmt.strip().split(None,2)
    assert inst not in names
    names.add(inst)
    body = ''.join(body.split()).replace('\\','')[1:-1]
    p = {}
    if body:
        for term in body.split(',.'):
            k,v=term.lstrip('.').split('(')
            assert k not in p and v.endswith(')')
            p[k]=v[:-1]
    if master.startswith('RM_'):
        ram[inst.lstrip('\\')]=master,p
        continue
    kind=re.sub(r'_\d+$','',master.removeprefix('sg13cmos5l_'))
    if master not in ports: ports[master]=truth(master,kind)
    inputs,out,_=ports[master]
    if out is None:
        assert p.keys()==inputs
        continue
    if out not in p:
        assert inst.startswith('clkload') and p.keys()==inputs=={'A'}
        clocks.append(p['A'])
        continue
    y=p.pop(out)
    assert p.keys()==inputs and y not in producers
    producers.add(y)
    if kind=='dfrbpq': ff[y]=p
    elif kind in formulas: ops[y]=(kind,p)
    elif inputs: passthrough[y]=p['A']
    else: passthrough[y]={'tiehi':"1'b1",'tielo':"1'b0"}[kind]
assert len(names)==82439 and len(ops)==17523 and len(ff)==3420 and len(clocks)==23
print(len(ports),'cell masters,',sum(n for _,_,n in ports.values()),'table cases including 16 flop edges')
def root(y):
    seen=set()
    while y in passthrough:
        assert y not in seen
        seen.add(y)
        y=passthrough[y]
    return y
assert all(root(y)=='clk' for y in clocks)
assert all(root(p['CLK'])=='clk' and root(p['RESET_B'])=="1'b1" for p in ff.values())

rtl_path = saved/'rtl.json'
rtl=json.loads(rtl_path.read_bytes())['modules']['tt_um_ianchan2_proto']
cut=json.loads((saved/'cut.json').read_bytes())['modules']['reference']
m=(saved/'compare.v').read_text()
labels=(saved/'labels').read_text().splitlines()
bits, gold = [cut['ports'][k]['bits'] for k in 'ab']
number={b:f'a[{i}]' for i,b in enumerate(bits)}
assert len(number)==len(bits)==3593 and all(type(b)==int for b in bits)
assert len(set(labels))==len(labels)==len(gold)==3715
future, wires, targets = {}, {}, {}
for k,c in rtl['cells'].items():
    p=c['connections']
    if c['type']=='$dff':
        assert p['CLK']==rtl['ports']['clk']['bits'] and int(c['parameters']['CLK_POLARITY'],2)==1
        for q,d in zip(p['Q'],p['D']):
            assert q not in future
            future[q]=d
    elif k in ram:
        master,pins=ram[k]
        assert c['type']==master and p.keys()==pins.keys()
        for key,nets in pins.items():
            ys=nets.strip('{}').split(',')
            assert len(ys)==len(p[key])
            for j,y in enumerate(reversed(ys)):
                b=p[key][j]
                if key=='A_DOUT':
                    assert y not in wires and y not in producers
                    wires[y]=b
                elif key in ['A_ADDR','A_WEN','A_DIN','A_REN','A_MEN']:
                    targets[f'{k}.{key}[{j}]']=(b,y)
                elif key=='A_CLK': assert root(y)=='clk' and [b]==rtl['ports']['clk']['bits']
                else: assert root(y)=="1'b"+b
    else: assert cut['cells'][k]==c
assert len(cut['cells'])==sum(c['type']!='$dff' and k not in ram for k,c in rtl['cells'].items())
assert len(future)==3462 and len(wires)==112 and len(targets)==193

def bitnames(obj):
    for name,v in obj.items():
        if name.startswith('$'): continue
        assert not v.get('offset') and not v.get('upto')
        for i,b in enumerate(v['bits']):
            yield name if len(v['bits'])==1 else f'{name}[{i}]', b
pairs=list(bitnames(rtl['netnames']))
rtlbits=dict(pairs)
assert len(rtlbits)==len(pairs)
for y,b in bitnames(rtl['ports']):
    if y.startswith(('uo_out','uio_out','uio_oe')): targets[y]=(b,y)
    else:
        assert y not in producers and y not in wires
        wires[y]=b
assert len(wires)==131 and set(bits)==set(wires.values())|set(future)
# Derive duplicate flop pairs by normalized D signatures, independently of names.
def signature(q):
    kind,p=ops[root(ff[q]['D'])]
    return kind,tuple(sorted((pin,root(v)) for pin,v in p.items()))
# Recover the REACT alias from its physical D cone independently of the
# RTL index decoder. Only one routed Q takes ui_meta[4] gated by ena & rst_n.
def and_inputs(y):
    kind,p=ops.get(root(y),(None,{}))
    if kind=='and2':
        return {root(p['A']),root(p['B'])}
    return set()
index_q,=[q for q,p in ff.items() if 'ui_meta[4]' in and_inputs(p['D'])
          and any(and_inputs(y)=={'ena','rst_n'} for y in and_inputs(p['D']))]
assert index_q=='bank[0].engine.index[0]'
sync=rtlbits['ui_sync[4]']
assert sync in future and sync==rtlbits['bank[0].engine.pins[1]']
assert rtlbits[index_q] not in future and 'ui_sync[4]' not in ff
# The corresponding RTL D must load the same bit and clear synchronously.
def rtl_source(y,kind):
    ports,=[c['connections'] for c in rtl['cells'].values()
            if c['type']==kind and y in c['connections']['Y']]
    return ports
load=rtl_source(future[sync],'$mux')
bit=load['Y'].index(future[sync])
assert (load['A'][bit],load['B'][bit],load['S'])==(rtlbits['ui_meta[4]'],'0',[rtlbits['clear']])
clear=rtl_source(rtlbits['clear'],'$logic_or')
assert len(clear['A'])==len(clear['B'])==1
assert sorted(rtl_source(clear[k][0],'$logic_not')['A'] for k in ('A','B'))==sorted(
    [[rtlbits['ena']],[rtlbits['rst_n']]])
for q in ff:
    if q in rtlbits and q not in ('diag_hi[8]',index_q):
        assert rtlbits[q] in future
        wires[q]=rtlbits[q]
wires[index_q]=sync
wires['diag_hi[8]']=rtlbits['trace.valid']
assert len(wires)==131+3384 and len(set(wires.values()))==len(wires)
twins=set()
for q in ff.keys()-wires.keys():
    sig=signature(q)
    twin,=[t for t in ff if not t.startswith('_') and root(ff[t]['D']) in ops and signature(t)==sig]
    twins.add(wires[twin])
    wires[q]=wires[twin]
assert twins=={rtlbits[f'bank[{i}].{k}[{j}]'] for i in range(6)
               for k in ['engine.issue_word','fifo.rx_rd'] for j in range(3)}
for q,p in ff.items(): targets[q]=(future[wires[q]],p['D'])
missing=set(future)-set(wires.values())
assert len(missing)==78
for b in missing: targets[f'zero[{b}]']=(future[b],"1'b0")
assert set(targets)==set(labels)
mapped={y:number[b] for y,b in wires.items()}
mapped.update({y:f'g{i}' for i,y in enumerate(ops)})
def emit(y):
    y=root(y)
    return y if y in ("1'b0","1'b1") else mapped[y]
equations=dict(re.findall(r'^wire (g\d+) = (.+);$',m,re.M))
assert len(equations)==len(ops)
for y,(kind,p) in ops.items():
    assert equations[emit(y)]==re.sub(r'\w+',lambda t:emit(p[t[0]]),formulas[kind]),y
impl=re.search(r'assign impl = \{(.*?)\};',m)[1].split(',')[::-1]
assert len(impl)==len(labels)
for i,label in enumerate(labels):
    b,y=targets[label]
    assert gold[i]==b and impl[i]==emit(y),label
assert 'assign diff = gold ^ impl;' in m
print('PASS',len(equations),'expressions,',len(labels),'result pairs, 36 independently matched D signatures')

# Check equivalence of renamed pin and verify the exact predicates in this export.
hi=rtlbits['diag_hi[8]']
mux,=[c['connections'] for c in rtl['cells'].values()
      if c['type']=='$mux' and hi in c['connections']['Y']]
i=mux['Y'].index(hi)
assert (mux['A'][i],mux['B'][i],mux['S'])==('0','1',[rtlbits['trace.valid']])
# Require exactly the 78 removed state bits of this export.
zero_bits={rtlbits[f'bank[{i}].captured_status[0]'] for i in range(6)}
for i in range(6):
    if i!=0:
        zero_bits.update(rtlbits[f'bank[{i}].engine.dout[{j}]'] for j in (1,2))
    for name in ('u_oe','u_data','pp','od'):
        if i==2 and name=='u_oe':
            continue
        for j in range(2 if i in (2,5) else 1,4):
            zero_bits.add(rtlbits[f'bank[{i}].engine.{name}[{j}]'])
assert missing==zero_bits
control=['trace_lane','link.state','link.bit_index']
selectors=[list(reversed([f'{k}[{j}]' for j in range(n)])) for k,n in zip(control,[3,3,5])]
assert len({rtlbits[x] for row in selectors for x in row}-missing)==11
def pred(next_state):
    def sig(key):
        if next_state: return f'gold[{labels.index(key)}]'
        return mapped[key]
    def vec(items): return '{'+','.join(items)+'}'
    z=vec([sig(f'zero[{b}]') if next_state else number[b] for b in sorted(missing,reverse=True)])
    t,s,i=(vec([sig(x) for x in row]) for row in selectors)
    return f'({z} == 0) && ({t}<6) && (({s}!=4) || ({i}<=17))'
assign=dict(re.findall(r'^assign (\w+) = (.+);$',m,re.M))
assert assign['ok']==pred(False) and assign['step']==pred(True)
assert assign['clear']==f"~({mapped['rst_n']}&{mapped['ena']})"
assert assign['hot']==f"{mapped['link.live']} & gold[107] & gold[21]"
assert assign['wrong']=='gold[107] ^ impl[79]'
assert labels[21]=='uio_oe[5]' and [labels[i] for i in (79,107)]==[
    f'bank[{i}].program_store.A_WEN[0]' for i in [1,2]]
allowed=sum((t<6 and (s!=4 or i<=17)) for t,s,i in product(range(8),range(8),range(32)))
print('PASS REACT index alias to ui_sync[4], 78 exact omitted bits')
print('PASS trace alias, clear/step domain,',allowed,'of 2048 selector combinations, B/C WEN and UIO5 labels')
