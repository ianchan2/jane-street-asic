# SPDX-License-Identifier: Apache-2.0
"""Compare the frozen RTL and flat routed logic at a rising-edge cut."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile

if not __debug__:
    raise SystemExit('Assertions required')

# Functional truth tables for the combinational IHP cells present in this export.
GATES = {
    'a21o':'(A1&A2)|B1', 'a21oi':'~((A1&A2)|B1)', 'a22oi':'~((A1&A2)|(B1&B2))',
    'a221oi':'~((A1&A2)|(B1&B2)|C1)', 'o21ai':'~((A1|A2)&B1)',
    'inv':'~A', 'nand2b':'~(~A_N&B)', 'nand3b':'~(~A_N&B&C)', 'nor2b':'~(A|~B_N)',
    'mux2':'S?A1:A0', 'mux4':'S1?(S0?A3:A2):(S0?A1:A0)',
    'xor2':'A^B', 'xnor2':'~(A^B)',
}
for op, symbol in [('and','&'), ('or','|')]:
    for n in (2,3,4):
        GATES[op+str(n)] = symbol.join('ABCD'[:n])
        GATES['n'+op+str(n)] = '~('+GATES[op+str(n)]+')'


def cut_rtl(rtl):
    names, future, ram = {}, {}, {}
    for name, v in rtl['netnames'].items():
        if not name.startswith('$'):
            for i, bit in enumerate(v['bits'], v.get('offset',0)):
                names[name if len(v['bits'])==1 else f'{name}[{i}]'] = bit
    cells = rtl['cells']
    for n,c in list(cells.items()):
        typ,p = c['type'], c['connections']
        if typ.startswith('RM_'):
            ram[n] = cells.pop(n)
        elif typ=='$dff':
            assert int(c['parameters']['CLK_POLARITY'],2) and p['CLK']==[names['clk']]
            assert len(p['D'])==len(p['Q']) and not future.keys() & set(p['Q'])
            future.update(zip(p['Q'], p['D']))
            del cells[n]
        else:
            assert typ.startswith('$') and not re.search('ff|mem|latch|any|init',typ),typ
    assert len(ram)==7 and len(future)==3462
    return names,future,ram


def parse(netlist):
    gates, flops, ram, eco, wires = {}, {}, {}, {}, {}
    missing = []
    rows = re.findall(r'^ ((?:sg13|RM_)\w+) (\S+) +\(([^;]*)\);', netlist, re.M)
    assert len(rows)==82439
    for master,inst,body in rows:
        inst = inst.lstrip('\\')
        p = {k:v.strip().lstrip('\\') for k,v in re.findall(r'\.(\w+)\(([^)]*)\)',body)}
        if master.startswith('RM_'):
            ram[inst] = master,{k:[s.strip().lstrip('\\') for s in v.strip('{}').split(',')][::-1]
                                for k,v in p.items()}
            continue
        kind = re.sub(r'_\d+$','',master.removeprefix('sg13cmos5l_'))
        if kind in ('fill','decap','antennanp'):
            continue
        if kind=='dfrbpq':
            assert set(p)=={'CLK','RESET_B','D','Q'}
            flops[p['Q']] = p
            continue
        if set(p)=={'A'}:
            assert kind in ('inv','buf') and inst.startswith('clkload')
            missing.append(p['A'])
            continue
        pin, = p.keys() & {'X','Y','L_HI','L_LO'}
        y = p.pop(pin)
        assert y not in gates and y not in wires
        if kind in ('buf','dlygate4sd2','dlygate4sd3'):
            wires[y] = p['A']
            if inst.startswith('fix_'):
                eco[inst]=(master,p['A'])
        elif kind in ('tiehi','tielo'):
            wires[y] = '1' if kind=='tiehi' else '0'
        else:
            expr = GATES[kind]
            assert set(re.findall(r'\w+',expr))==set(p),kind
            gates[y] = expr,p
    record = Path('hardening/repair/fingerprint.json').read_bytes()
    assert sha256(record).hexdigest()=='45472085c66ef2697b07b6fd1011f4ce3751bba149632d94eccf4f9baf06dcbf'
    jobs = json.loads(record)['jobs']
    assert eco=={j['name']:(j['master'],j['parent']) for j in jobs} and len(eco)==21

    def driver(n):
        while n in wires:
            n = wires[n]
        return n
    assert len(missing)==23 and all(driver(n)=='clk' for n in missing)
    assert len(flops)==3420 and all(driver(p['CLK'])=='clk' and driver(p['RESET_B'])=='1'
                                    for p in flops.values())
    print('3420 clocked flops, async resets tied high, 23 clock loads, 21 transparent repairs')
    return gates, flops, ram, driver


def generate(work,rtl,netlist,boundary=False):
    names, future, rams = cut_rtl(rtl)
    gates, flops, macros, driver = parse(netlist)
    # Associate gate outputs with RTL state or macro output port bits.
    # Synthesis kept the combinational REACT index name on a synchronizer Q.
    # Its low bit is pins[1] in the default arm and both selected arms. Prove
    # that the parallel selects are disjoint before treating this as an alias.
    index_q = 'bank[0].engine.index[0]'
    sync = names['ui_sync[4]']
    assert sync == names['bank[0].engine.pins[1]'] and sync in future
    def logic(bit, kind):
        p, = [c['connections'] for c in rtl['cells'].values()
              if c['type']==kind and bit in c['connections']['Y']]
        return p
    mux = logic(names[index_q], '$pmux')
    assert mux['Y'][0]==names[index_q] and len(mux['Y'])==len(mux['A'])==4
    assert len(mux['B'])==8 and [mux['A'][0],*mux['B'][::4]]==[sync]*3
    three, zero = mux['S']
    mode = [names[f'bank[0].engine.issue_word[{i}]'] for i in (9,10)]
    assert logic(three, '$eq')==dict(A=mode,B=['1','1'],Y=[three])
    assert logic(zero, '$logic_not')==dict(A=mode,Y=[zero])
    alias = {'diag_hi[8]':'trace.valid', index_q:'ui_sync[4]'}
    for i in range(6):
        for j in range(6):
            key = 'engine.issue_word' if j<3 else 'fifo.rx_rd'
            alias[f'_{6+6*i+j:05d}_'] = f'bank[{i}].{key}[{j%3}]'
    matched = {q:names[alias.get(q,q)] for q in flops}
    omitted = sorted(future.keys() - set(matched.values()))
    assert len(omitted)==78 and set(matched.values()) <= future.keys()
    # Require the omitted masked bits and captured status LSBs to stay zero.
    masked = {v for k,v in names.items() if re.fullmatch(
        r'bank\[\d\]\.(?:engine\.(?:od|pp|u_oe|u_data|dout)\[[1-3]\]|captured_status\[0\])',k)}
    assert set(omitted) <= masked
    # The 36 extra address flops share D logic even if Q initially differs.
    for q in (q for q in alias if q.startswith('_')):
        twin, = [k for k in flops if k not in alias and matched[k]==matched[q]]
        def source(k):
            expr,p = gates[driver(flops[k]['D'])]
            return expr,{pin:driver(n) for pin,n in p.items()}
        assert source(q)==source(twin)
    pairs = []
    for n,v in rtl['ports'].items():
        for i,b in enumerate(v['bits']):
            pad = n if len(v['bits'])==1 else f'{n}[{i}]'
            if v['direction']=='input':
                matched[pad] = b
            else:
                pairs.append((b,pad,pad))
    assert set(rams)==set(macros) and len(pairs)==24
    for name,c in rams.items():
        master,p = macros[name]
        assert master==c['type'] and set(p)==set(c['connections'])
        for k,bits in c['connections'].items():
            assert len(p[k])==len(bits)
            for j,(b,n) in enumerate(zip(bits,p[k])):
                if k=='A_DOUT':
                    assert n not in matched
                    matched[n]=b
                elif k in ('A_ADDR','A_DIN','A_WEN','A_REN','A_MEN'):
                    pairs.append((b,n,f'{name}.{k}[{j}]'))
                else:
                    assert driver(n)==('clk' if b==names['clk'] else b), (name,k,n)
    assert len(pairs)==24+193
    sample = {names[f'{x}[{j}]'] for x in
              ('u_meta','u_sync','u_sample','u_prev','ui_meta','ui_sync','ui_prev') for j in range(8)}
    for q,p in flops.items():
        if boundary and matched[q] not in sample and '.host_sample[' not in q and not q.startswith(
                ('link.dout','link.bit_index[','link.state[','trace_lane[')):
            continue
        pairs.append((future[matched[q]],p['D'],q))
    pairs.extend((future[b],'0',f'zero[{b}]') for b in omitted)
    if boundary:
        assert len(pairs)==24+193+56+96+1+5+3+3+78
    inputs = sorted(set(matched.values()) | set(omitted))
    assert len(inputs)==3462+112+19
    index = {bit:i for i,bit in enumerate(inputs)}
    outputs = [b for b,_,_ in pairs]
    rtl['attributes'] = {}
    rtl['ports'] = {}
    for name,vec,direction in [('a',inputs,'input'),('b',outputs,'output')]:
        rtl['ports'][name] = dict(direction=direction,bits=vec)
        rtl['netnames'][name] = dict(hide_name=0,attributes={},bits=vec)
    (work/'cut.json').write_text(json.dumps({'modules':{'reference':rtl}}))
    (work/'labels').write_text(''.join(f'{s}\n' for _,_,s in pairs))
    signals = {n:f'a[{index[b]}]' for n,b in matched.items()}
    signals.update({'0':"1'b0",'1':"1'b1"})
    signals.update({n:f'g{i}' for i,n in enumerate(gates)})
    def wire(n):
        return signals[driver(n)]
    def vector(v):
        return '{'+','.join(v[::-1])+'}'
    pos = {label:i for i,(_,_,label) in enumerate(pairs)}
    def legal(d):
        def bus(name,width):
            keys = [f'{name}[{i}]' for i in range(width)]
            return vector([f'gold[{pos[k]}]' if d else signals[k] for k in keys])
        zeros = vector([f'gold[{pos[f"zero[{b}]"]}]' if d else f'a[{index[b]}]' for b in omitted])
        return (f'({zeros} == 0) && ({bus("trace_lane",3)}<6) && '
                f'(({bus("link.state",3)}!=4) || ({bus("link.bit_index",5)}<=17))')
    with (work/'compare.v').open('w') as f:
        f.write(f'module m(input [{len(inputs)-1}:0] a,output [{len(pairs)-1}:0] diff, output ok, step, clear, hot, wrong);\n')
        f.write(f'wire [{len(pairs)-1}:0] gold, impl; reference r(.a(a),.b(gold));\n')
        for n,(expr,p) in gates.items():
            value = re.sub(r'\w+',lambda m:wire(p[m[0]]),expr)
            f.write(f'wire {wire(n)} = {value};\n')
        f.write('assign impl = '+vector([wire(n) for _,n,_ in pairs])+';\n')
        f.write('assign diff = gold ^ impl;\n')
        f.write(f'assign ok = {legal(False)};\nassign step = {legal(True)};\n')
        f.write(f'assign clear = ~({wire("rst_n")}&{wire("ena")});\n')
        # Counterexample on an intentionally miswired command pin, B's WEN feeding C.
        b,c = [pos[f'bank[{i}].program_store.A_WEN[0]'] for i in [1,2]]
        f.write(f'assign hot = {wire("link.live")} & gold[{c}] & gold[{pos["uio_oe[5]"]}];\n')
        f.write(f'assign wrong = gold[{c}] ^ impl[{b}];\nendmodule\n')
    print(f'{len(pairs)} comparisons: 24 pads, 193 SRAM inputs, {len(pairs)-295} D, 78 RTL zeros',flush=True)


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument('--boundary', action='store_true',help='smaller diagnostic subset only')
    ap.add_argument('--logs', type=Path,help='retain solver files in new directory')
    args=ap.parse_args()
    profile=Path('examples/extensions/profile.json').read_bytes()
    assert sha256(profile).hexdigest()=='5f4a46911b9968b7d470660dd05a9221b0a5900acc1a7d977946d2581262c11e'
    sram='test/isolation/sram.v'
    assert sha256(Path(sram).read_bytes()).hexdigest()=='c75c690778f4289c16b9d9eca44e0dcad417761f434fe678a204b6dad7af8938'
    for n,d in json.loads(profile)['files'].items():
        if n.startswith('src/') or n=='physical/gates.v':
            assert sha256(Path(n).read_bytes()).hexdigest()==d,n
    assert set(Path('src').glob('*.v'))=={Path(k) for k in json.loads(profile)['files'] if k.startswith('src/')}
    with tempfile.TemporaryDirectory() as tmp:
        work=args.logs or Path(tmp)
        if args.logs:
            work.mkdir()
        flat=work/'rtl.json'
        subprocess.run(['yosys','-q','-p',f'read_verilog -sv {sram} src/*.v; '
            f'prep -top tt_um_ianchan2_proto -flatten; memory_map; opt_clean; write_json "{flat}"'],
            check=True,timeout=30)
        rtl = json.loads(flat.read_bytes())['modules']['tt_um_ianchan2_proto']
        generate(work,rtl,Path('physical/gates.v').read_text(),args.boundary)
        script = 'read_json cut.json; read_verilog compare.v; hierarchy -check -top m; flatten; opt_clean; check -assert; '
        sat = 'sat -enable_undef -set-def-inputs -timeout 300 '
        script += '; '.join(sat+x for x in [
            '-set clear 1 -prove step 1 -verify',
            '-set ok 1 -prove step 1 -verify',
            '-set ok 1 -set hot 1 -prove wrong 0 -falsify -show hot -show wrong',
            '-set ok 1 -prove diff 0 -show diff',
        ])
        proc=subprocess.run(['yosys','-p',script],cwd=work,text=True,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=520)
        log=proc.stdout
        (work/'solver.log').write_text(log)
        success = 'SAT proof finished - no model found: SUCCESS!'
        failure = 'SAT proof finished - model found: FAIL!'
        verdicts = [line.strip() for line in log.splitlines() if line.startswith('SAT proof finished')]
        if proc.returncode or verdicts != [success,success,failure,success] or not all(
                any(line.split()==[name,'1','1','1'] for line in log.splitlines())
                for name in (r'\hot',r'\wrong')):
            print(log[-5200:])
            raise SystemExit('Equivalence failed or incomplete')
        print('PASS RTL domain clear and inductive step, B-to-C write-enable mutant rejected, '
              +('boundary subset only' if args.boundary else 'full D/pad/SRAM cut'))


if __name__=='__main__':
    run()
