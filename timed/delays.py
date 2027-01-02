"""Map the routed typical SDF onto the unchanged named instances in gates.v."""
import re,collections,json,hashlib,gzip
from pathlib import Path

def pair(l):
    vals=re.findall(r'\(([^()]*)\)',l)
    if len(vals)==1:vals*=2
    assert len(vals)==2,l
    return tuple(round(float(v.split(':')[1])*1000) if v else 0 for v in vals)

def parse(data):
    assert '(TIMESCALE 1ns)' in data
    types={}
    loads=collections.defaultdict(dict)
    arcs=collections.defaultdict(dict)
    cond=0
    for l in data.splitlines():
        if l.startswith('  (CELLTYPE '):type_=l.split('"')[1]
        if l.startswith('  (INSTANCE '):
            inst=l.split()[1][:-1].replace('\\','')
            assert inst not in types
            types[inst]=type_
        if l.startswith('    (INTERCONNECT '):
            src,dest=l.split()[1:3]
            id_,_,dst=dest.rpartition('.')
            i=id_.replace('\\','')
            assert dst not in loads[i]
            loads[i][dst]=pair(l)
        if l.startswith('    (COND '):condition=l.strip()[6:]
        if l.startswith('    (IOPATH '):
            src,dst=l.split()[1:3]
            assert (src,dst,'') not in arcs[inst]
            arcs[inst][src,dst,'']=pair(l)
        if l.startswith('     (IOPATH '):
            src,dst=l.split()[1:3]
            assert (src,dst,condition) not in arcs[inst]
            arcs[inst][src,dst,condition]=pair(l)
            cond+=1
    passive=set(loads)-set(types)-{""}
    assert len(passive)==17 and all(k.startswith("ANTENNA_") and len(loads[k])==1 for k in passive)
    for k in passive:del loads[k]
    assert len(types)==31243 and set(types)==set(arcs)==set(loads)-{''},(len(types),len(arcs),len(loads),list(set(types)-set(loads))[:4],list(set(loads)-set(types))[:5])
    return types,loads,arcs,cond

def generate(sdf,nl,models,bench,d,kind='typ'):
    data=gzip.decompress(sdf) if sdf.startswith(b'\x1f\x8b') else sdf
    assert hashlib.sha256(data).hexdigest()=='b754117d8cc20d049a02c2cf245fb5ca230be8375c668df8dbb6381cce08d4e8'
    types,loads,arcs,cond=parse(data.decode())
    assert hashlib.sha256(nl).hexdigest()=='11d47908d8d022ab424ad50bd9fce4dfa0bc351c7fae04cc6dcbe1731c650ed0'
    cells={inst.lstrip('\\'):c for c,inst in re.findall(r'^ (\w+) (\S+) +\(',nl.decode(),re.M)}
    assert all(cells[i]==v for i,v in types.items())
    mem=lambda c:c.startswith('RM_IHPSG13')
    model='\n'.join(p.read_text() for p in models)
    inputs={}
    outputs={}
    for c in set(types.values()):
        hits=list(re.finditer(r'\bmodule\s+'+c+r'\s*\(',model))
        assert len(hits)==1,(c,len(hits))
        first=hits[0].start()
        body=model[first:model.index('endmodule',first)]
        model=model[:first]+re.sub(r'module\s+'+c+r'\b','module base_'+c,model[first:],count=1)
        if mem(c):
            inputs[c]={}
            for width,name in re.findall(r'\binput\s+(?:\[(\d+):0\]\s+)?(\w+);',body):
                inputs[c][name]=int(width or 0)+1
            outputs[c]='A_DOUT'
        else:
            inputs[c]={item:1 for row in re.findall(r'\binput\s+([\w ,]+);',body) for item in row.replace(' ','').split(',')}
            outputs[c]=re.search(r'\boutput\s+(\w+);',body)[1]
        assert inputs[c],c
    (d/'pdk.v').write_text(model)
    fmt=lambda i,w: f'[{w-1}:0] {i}' if w>1 else i
    wiredefs=['`timescale 1ps/1ps']
    parms=[]
    seen={}
    for i,c in types.items():
        out=outputs[c]
        ports=inputs[c]
        expected=[name if size==1 else f'{name}[{k}]' for name,size in ports.items() for k in range(size)]
        assert set(expected)==set(loads[i]),(c,i,set(expected)^set(loads[i]))
        order=sorted(arcs[i])
        if c in seen:assert seen[c]==order,c
        values=[val for v in [*(loads[i][k] for k in expected),*(arcs[i][key] for key in order)] for val in v]
        assert max(values)<65536 and min(values)>=0
        n=16*len(values)
        ident=i if i.isidentifier() else '\\'+i+' '
        value=''.join(f'{x:04x}' for x in values[::-1])
        parms.append(f"defparam chip.{ident}.DT = {n}'h{value};")
        if c in seen:continue
        seen[c]=order
        header=', '.join(['input '+fmt(k,v) for k,v in ports.items()]+['output '+fmt(out,16 if mem(c) else 1)])
        param=f'parameter [{n-1}:0] DT=0'
        code=[f'module {c} #({param}) ({header});']
        code.extend('wire '+fmt('del_'+k,size)+';' for k,size in ports.items())
        def delay(j):
            off=32*j
            return f'(DT[{off+15}:{off}],DT[{off+31}:{off+16}])'
        for j,k in enumerate(expected):
            if k=='A_DLY':
                assert loads[i][k]==(0,0)
                code.append(f'assign del_{k}={k};')
            else:
                code.append(f'assign #{delay(j)} del_{k}={k};')
        code.append(f'arc_{c} #(DT) path_cell('+','.join('del_'+k for k in ports)+','+out+');')
        code.append('endmodule')
        code.append(f'module arc_{c} #({param}) ({header});')
        binds=','.join(f'.{k}({k})' for k in ports)
        if mem(c):
            code.append('wire [15:0] raw;')
            code.append(f'base_{c} f({binds},.A_DOUT(raw));')
            for j,(a,y,condition) in enumerate(order,len(expected)):
                assert a=='A_CLK'
                code.append(f'assign #{delay(j)} {y}=raw{y[6:]};')
        else:
            code.append(f'base_{c} f({binds},.{out}({out}));')
            code.append('specify')
            for j,(a,y,condition) in enumerate(order,len(expected)):
                assert a in ports and y==out
                prefix=f'if ({condition}) ' if condition else ('ifnone ' if any(u==a and q for u,v,q in order) else '')
                code.append(prefix+f'({a} => {y})={delay(j)};')
            code.append('endspecify')
        code.append('endmodule')
        wiredefs+=code
    (d/'lib.v').write_text('\n'.join(wiredefs)+'\n')
    (d/'bind.vh').write_text('\n'.join(parms)+'\n')
    print(len(parms),'instances',len(seen),'types')
    return loads['']
