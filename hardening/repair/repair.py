"""Stage and audit Atlas step 47. No tool launches. Python 3.10+."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parent
PACKET=ROOT.parent/'portability'/'flow-eco1'
sys.path.insert(0,str(PACKET.parent))
from packet import payload as packet_payload

EXPECTED='45472085c66ef2697b07b6fd1011f4ce3751bba149632d94eccf4f9baf06dcbf'
PACKET_ID='60e3f2c2038de0a8f2eed65e836110859922507e952ebd7f280547ca6158ddb6'
PDK='ihp-sg13cmos5l'
TOP='tt_um_ianchan2_proto'
RUN='src/runs/compare'
INIT=RUN+'/46-openroad-stamidpnr-3/state_out.json'
STEP47=RUN+'/47-openroad-detailedrouting'
LAST=RUN+'/60-openroad-irdropreport/state_out.json'
CORNER='nom_typ_1p20V_25C'
SUFFIX={'nl':'.nl.v','pnl':'.pnl.v','odb':'.odb','def':'.def'}
OPENROAD=['openroad','-no_init','-no_splash','-exit','-threads','4','add.tcl']

def require(ok,reason):
    if not ok:raise ValueError(reason)

def digest(raw):return hashlib.sha256(raw).hexdigest()

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024**2),b''):h.update(chunk)
    return h.hexdigest()

def encode(v):return (json.dumps(v,indent=2,allow_nan=False)+'\n').encode()

def unique(rows):
    obj=dict(rows)
    require(len(obj)==len(rows),'duplicate JSON key')
    return obj

def read(p):
    require(p.is_file() and not p.is_symlink(),f'missing or linked {p.name}')
    return json.loads(p.read_bytes(),object_pairs_hook=unique)

def safe(path):
    require(re.fullmatch(r'/[a-zA-Z0-9._/-]+',str(path)) and '..' not in path.parts,
            'use simple absolute paths without whitespace, parent traversal or Tcl metacharacters')
    return path

def checked(root,k):
    f=root/k
    require(f.is_file() and not f.is_symlink() and f.resolve()==f and f.is_relative_to(root),
            'missing or linked '+k)
    return f

def verify(root,files):
    for k,h in files.items():require(sha(checked(root,k))==h,'byte mismatch '+k)

def bind(packet):
    desc=ROOT/'fingerprint.json'
    require(sha(desc)==EXPECTED,'fingerprint mismatch')
    lock=packet/'lock.json'
    require(sha(lock)==PACKET_ID,'packet identity')
    plan=read(lock)
    for name,h in plan['packet'].items():packet_payload(packet,name,h)
    return read(desc),plan

def pdk_files(root,plan):
    kit=safe((root/PDK).resolve(strict=True))
    require(kit.is_relative_to(root),'resolved PDK must be under the mounted root')
    for name,h in plan['pdk_checks'].items():
        p=safe((kit/name).resolve(strict=True))
        require(p.is_relative_to(root) and sha(p)==h,'PDK mismatch '+name)
    return kit

def header(data):
    # A Yosys source prefix also appears inside automatically generated names.
    m=re.search(rb'"src": "(/[a-zA-Z0-9._/-]+)/src/project\.v:',data)
    require(m is not None,'Yosys project source')
    prefix=m[1]+b'/src/'
    require(data.count(prefix)==22801,'Yosys path count')
    return data.replace(prefix,b'@SOURCE@/src/')

def view_id(p):
    # Ignore only the date field of a delay file or the source prefix above.
    if p.name.endswith('.h.json'):return digest(header(p.read_bytes()))
    if p.suffix not in ('.sdf','.spef'):return sha(p)
    h=hashlib.sha256()
    with p.open('rb') as f:
        for _ in range(3 if p.suffix=='.sdf' else 2):h.update(f.readline())
        pattern=(rb' \(DATE "[A-Za-z0-9:, ]+"\)\n' if p.suffix=='.sdf'
                 else rb'\*DATE "[A-Za-z0-9:, ]+"\n')
        require(re.fullmatch(pattern,f.readline()),'date format '+p.name)
        h.update(b'@DATE@\n')
        for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
    return h.hexdigest()

def relative_state(path):
    # Paths in an archived state can still point at its old workspace. Never
    # follow them. The exact role -> relative file map is also fingerprinted.
    state=read(path)
    roots=set()
    def rel(v):
        if isinstance(v,dict):return {k:rel(x) for k,x in v.items()}
        p=safe(Path(v))
        root,sep,tail=str(p).partition('/'+RUN+'/')
        if not sep:root,sep,tail=str(p).partition('/changed/')
        require(sep and root and tail,'invalid state path')
        roots.add(root)
        return sep[1:]+tail
    result={k:(v if k=='metrics' else rel(v)) for k,v in state.items()}
    require(len(roots)==1,'mixed state roots')
    return result

def absolute_state(state,work):
    def expand(v):
        if isinstance(v,dict):return {k:expand(x) for k,x in v.items()}
        return str(work/v)
    return {k:(v if k=='metrics' else expand(v)) for k,v in state.items()}

def identity(state):
    return digest(json.dumps(state,sort_keys=True,allow_nan=False).encode())

# Hash the same relative states with only the 14 elapsed seconds set to
# JSON null in a comparison copy. Keep actual durations in every handoff.
SECONDS={'dpl__legalize__runtime'} | {'global_route__fastroute__'+s+'_s' for s in (
    'run','initial_rsmt','route_l','congestion_rsmt','new_route_l','spiral','route_z',
    'monotonic','overflow_iterations','finalization','snapshot_batch_route',
    'snapshot_batch_apply','snapshot_batch_sync')}
FRESH={'state46': '7a237ce95af7f50dc77db204d92de077d0d6c6925a03f4ddbea2a98ac92b3e7d', 'state47': '1161dc64b382ea9e94c567767261a9397f07281f05740886332d5414c3b8bfa0', 'state_resume': '959c3c1fc05b5e5d0ebddc0f028a90808c62f811be7317ee55ad65280161d62e', 'state40': '8f2b3135b4b95430f64cdfb4f9bdba4c3066b7e5757f27ddcae1b4f32af320af', 'state60': '4ff89bc27ec6e00956e0ec51f1987bcd023042c43d7a639805c3d0b6d94b1644'}

def matches(state,fp,key):
    if not fp.get('fresh'):return identity(state)==fp[key]
    metrics=state['metrics'].copy()
    for name in SECONDS.intersection(metrics):
        v=metrics.get(name)
        require(type(v) in (int,float) and 0<=v<math.inf,'invalid duration '+name)
        metrics[name]=None
    return identity(dict(state,metrics=metrics))==FRESH[key]

def explicit_tables(path,expected):
    # This generated *output* model has a redundant default index. Accept
    # only an observed alternate already present as an explicit table index.
    data=path.read_bytes()
    lines=data.splitlines(keepends=True)
    header=b'  lu_table_template(template_1) {\n'
    require(len(lines)>31 and lines[27]==header and
            lines[28]==b'    variable_1 : total_output_net_capacitance;\n','unexpected template')
    require(data.count(b'template_1')==data.count(b'index_1(')>1,'unexpected table count')
    indexes=set()
    for i,line in enumerate(lines):
        if i==27 or b'template_1' not in line:continue
        require(re.fullmatch(rb'        (cell_fall|cell_rise|fall_transition|rise_transition)\(template_1\) \{\n',line)
                and i+3<len(lines) and lines[i+1].startswith(b'          index_1(')
                and lines[i+2].startswith(b'          values(') and lines[i+3]==b'        }\n',
                'missing explicit table index')
        indexes.add(lines[i+1][6:])
    require(lines[29] in indexes,'unexpected template index')
    for index in indexes:
        lines[29]=index
        if digest(b''.join(lines))==expected:
            print(path.name,'verified all explicit tables and default index')
            return
    raise ValueError('changed table or other Liberty content')

def check_views(base,views,fresh=False):
    for k,h in views.items():
        p=checked(base,k)
        if view_id(p)==h:continue
        if fresh and '/59-openroad-stapostpnr/' in k and p.suffix=='.lib':
            explicit_tables(p,h)
        else:raise ValueError('view mismatch '+k)

def source_inputs(source,fp,plan):
    verify(source,{'inputs.json':plan['input_id'],**plan['inputs']})
    initial=relative_state(checked(source,INIT))
    step_in=relative_state(checked(source,STEP47+'/state_in.json'))
    require(initial==step_in and matches(initial,fp,'state46'),'incoming state mismatch')
    out=relative_state(checked(source,STEP47+'/state_out.json'))
    require(matches(out,fp,'state47'),'step 47 state mismatch')
    check_views(source,fp['before'])
    require(sha(source/out['odb'])==plan['eco']['original_odb'],'routed ODB')
    require(sha(source/initial['sdc'])==plan['eco']['original_sdc'],'SDC')
    return initial,out

def read_tcl(kit,work,state,plan):
    lines=['define_corners '+CORNER]
    lines+=['read_liberty -corner '+CORNER+' '+str(kit/k) for k in plan['eco']['libs']]
    lines+=['read_db '+str(work/'original.odb'),'read_sdc '+str(work/state['sdc'])]
    return ('\n'.join(lines)+'\n').encode()

def put(p,raw):
    p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('xb') as f:f.write(raw)

def prepare(source,work,root,packet,fp,plan):
    require(not work.exists() and not work.is_symlink() and work.parent.is_dir(),'need a fresh directory')
    require(all(not work.is_relative_to(b) for b in [root,source,packet]),'keep output outside inputs')
    kit=pdk_files(root,plan)
    initial,out=source_inputs(source,fp,plan)
    work.mkdir(mode=0o700)
    names=sorted([*plan['inputs'],'inputs.json',*fp['copied']])
    copies={k:source/k for k in names}
    copies['original.odb']=source/out['odb']
    for k,f in copies.items():
        put(work/k,f.read_bytes())
    for k in ('add.tcl','sites.txt'):put(work/k,(packet/'eco'/k).read_bytes())
    put(work/'read.tcl',read_tcl(kit,work,initial,plan))
    put(work/'original.json',encode({k:sha(work/k) for k in copies}))
    (work/'changed').mkdir()
    put(work/'prepare.json',encode(dict(input_id=plan['input_id'],openroad=OPENROAD,
        image=plan['linux_arm64_digest'],work=str(work),pdk=str(root))))
    recheck(work,kit,root,fp,plan)
    print('Prepared step 47. Run the recorded OpenROAD command externally after review.')

def recheck(work,kit,root,fp,plan):
    stamp=dict(input_id=plan['input_id'],openroad=OPENROAD,image=plan['linux_arm64_digest'],
               work=str(work),pdk=str(root))
    require(read(checked(work,'prepare.json'))==stamp,'preparation path or settings changed')
    verify(work,{'inputs.json':plan['input_id'],**plan['inputs'],'original.odb':plan['eco']['original_odb'],
                 **{k:plan['packet']['eco/'+k] for k in ['add.tcl','sites.txt']}})
    check_views(work,fp['copied'])
    old=read(checked(work,'original.json'))
    require(set(old)=={'inputs.json','original.odb',*plan['inputs'],*fp['copied']},'copy inventory')
    verify(work,old)
    require(checked(work,'read.tcl').read_bytes()==read_tcl(kit,work,fp['initial'],plan),'read script changed')

def edit_log(data):
    lines=data.splitlines()
    branches=[s for s in lines if s.startswith(b'BRANCH ')]
    require(len(branches)==21 and len(set(branches))==21,'branch log')
    require(lines[-1]==b'LOCAL_ECO_DONE' and lines.count(b'LOCAL_ECO_DONE')==1,'edit did not complete')
    require(b'[INFO GRT-0022] Global adjustment: 30%' in lines,'wrong adjustment')
    data,n=re.subn(rb'(?m)^\[INFO GRT-0303\] Global routing runtime = \d\d:\d\d:\d\d$',
                   b'@runtime@',data)
    require(n==1,'unexpected runtime log')
    return digest(data)

def layout_and_nets(source,work,fp):
    def components(p):
        block=p.read_bytes().split(b'\nCOMPONENTS ',1)[1].split(b'END COMPONENTS',1)[0]
        rows=block.decode('ascii').splitlines()
        require(len(rows)-1==len(set(rows[1:]))==int(rows[0].split()[0]),'DEF instance count')
        return set(rows[1:])
    old=components(source/STEP47/(TOP+'.def'))
    new=components(work/'changed'/(TOP+'.def'))
    require(len(old)==35028 and len(new)==35049 and old<=new,'existing placement drift')
    jobs=fp['jobs']
    sites=set()
    for j in jobs:
        orient=j['orient']
        sites.add('    - {name} {master} + PLACED ( {x} {y} ) '.format(**j)+orient+' ;')
    require(new-old==sites,'repair sites')
    for suffix in ('.nl.v','.pnl.v'):
        text=(work/'changed'/(TOP+suffix)).read_text()
        jobs_by={j['name']:j for j in jobs}
        seen=set()
        def undo(m):
            j=jobs_by[m['name']]
            name=j['name']
            parent=j['parent']
            if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_$]*',parent):parent='\\'+parent+' '
            want=f" {j['master']} {name} (.A({parent}),\n    .X({name}_out)"
            # In this library buf_4 lists X before A in both Verilog views.
            if j['master']=='sg13cmos5l_buf_4':
                want=f" {j['master']} {name} (.X({name}_out),\n    .A({parent})"
            if suffix=='.pnl.v':want+=',\n    .VDD(VPWR),\n    .VSS(VGND)'
            require(m[0]==want+');\n' and name not in seen,'inserted pin mismatch '+name)
            seen.add(name)
            return ''
        text=re.sub(r'(?m)^ sg13cmos5l_\w+ (?P<name>fix_\w+) \([^;]+;\n',undo,text)
        require(seen==set(jobs_by),'inserted cell set')
        for name,j in jobs_by.items():
            wire=name+'_out'
            text=text.replace(f' wire {wire};\n','')
            parent=j['parent']
            if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_$]*',parent):parent='\\'+parent+' '
            require(text.count(wire)==1,'changed sink count '+wire)
            text=text.replace(wire,parent)
        require(text.encode()==(source/STEP47/(TOP+suffix)).read_bytes(),'unrelated netlist difference')

def arguments(root):
    args=['--pdk-root',str(root),'--pdk',PDK,'--run-tag','compare','--force-run-dir',RUN,
          '--with-initial-state',INIT,'--from','OpenROAD.DetailedRouting','--to','OpenROAD.IRDropReport',
          'src/config_merged.json']
    return ('\n'.join(args)+'\n').encode()

def finish(source,work,root,fp,plan,write):
    kit=pdk_files(root,plan)
    initial,_=source_inputs(source,fp,plan)
    recheck(work,kit,root,fp,plan)
    require(checked(work,'original.json').read_bytes()==encode(
        {k:sha(source/k) if k!='original.odb' else plan['eco']['original_odb']
         for k in read(work/'original.json')}),'copied source changed')
    require(edit_log(checked(work,'add.log').read_bytes())==fp['log'],'edit log mismatch')
    verify(work,plan['eco']['changed'])
    layout_and_nets(source,work,fp)
    state=dict(initial)
    for k,suffix in SUFFIX.items():state[k]='changed/'+TOP+suffix
    require(matches(state,fp,'state_resume'),'unapproved state edit')
    payload=encode(absolute_state(state,work))
    args=arguments(root)
    resume=encode(dict(repair_sites=21,retained_cells=35028,views=plan['eco']['changed'],
                       initial=digest(payload),normalized_state=identity(state),args=digest(args)))
    if write:
        require(not any((work/k).exists() for k in [INIT,'args','resume.json']),'refusing existing resume files')
        require((work/INIT).parent.resolve()==(work/INIT).parent,'linked state destination')
        put(work/INIT,payload)
        put(work/'args',args)
        put(work/'resume.json',resume)
    require(checked(work,'resume.json').read_bytes()==resume,'receipt drift')
    require(checked(work,INIT).read_bytes()==payload,'state drift')
    require(checked(work,'args').read_bytes()==args,'wrong continuation arguments')
    if not write:
        require(read(checked(work,STEP47+'/state_in.json'))==absolute_state(state,work),
                'resumed from a different state')
        final=relative_state(checked(work,LAST))
        require(matches(final,fp,'state60'),'step 60 state drift')
        require(read(work/LAST)==absolute_state(final,work),'step 60 foreign paths')
        check_views(work,fp['after'],fp.get('fresh',False))
    print('Verified 35,028 prior placements and 21 insertions. Logical and powered netlists restore exactly.')
    if write:print('Prepared the external continuation through IRDropReport. No tools run.')
    else:print('Step 60 matches all recorded views. Repeat independent STA and physical acceptance.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['prepare','resume','check'])
    p.add_argument('source',type=Path,help='unchanged route through step 47')
    p.add_argument('work',type=Path,help='separate edit directory, new for prepare')
    p.add_argument('pdk_root',type=Path,help='directory containing ihp-sg13cmos5l')
    p.add_argument('--packet',type=Path,default=PACKET)
    p.add_argument('--fresh',action='store_true',help='compare design states independent of elapsed time and unused output Liberty defaults')
    a=p.parse_args()
    source=safe(a.source.resolve(strict=True))
    work=safe(a.work.parent.resolve(strict=True)/a.work.name)
    require(not work.is_symlink() and work!=source,'invalid edit directory')
    root=safe(a.pdk_root.resolve(strict=True))
    packet=a.packet.resolve(strict=True)
    fp,plan=bind(packet)
    fp['fresh']=a.fresh
    if a.action=='prepare':prepare(source,work,root,packet,fp,plan)
    else:finish(source,work,root,fp,plan,a.action=='resume')

if __name__=='__main__':
    os.umask(0o077)
    try:main()
    except (OSError,ValueError,KeyError) as exc:
        sys.exit('HOLD. '+str(exc))
