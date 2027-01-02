"""Negative probes on existing runs. Changes are confined to memory."""
from contextlib import contextmanager
from io import StringIO
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qualify as q


@contextmanager
def reject(label):
    try:
        yield
    except ValueError as exc:
        if label not in str(exc):
            raise
        print('Rejected:', label)
    else:
        raise RuntimeError('accepted mutation: '+label)


def probes(raw, other):
    # No data copied onto disk. A full positive run separately verifies the unmodified inputs.
    dirs = {i:raw/q.RUN/f'{i}-{s}' for i,s in enumerate(q.STEPS,65)}
    d2 = {i:other/q.RUN/p.name for i,p in dirs.items()}
    cfg,_ = q.configuration(raw,dirs,False)
    state = q.chain(raw,dirs,False)
    paths = {k:raw/state[k] for k in ('def','pnl')}
    q.lvs(raw,dirs,cfg,paths)
    q.check_exit(raw,False)
    q.check_exit(other,True)
    q.configuration(other,d2,True)
    q.chain(other,d2,True)
    real = Path.read_text

    def edit(file, before, after):
        def changed(p,*args,**kwargs):
            text = real(p,*args,**kwargs)
            if p==file:
                if not before or before not in text:
                    raise RuntimeError('mutation did not apply')
                return text.replace(before,after,1)
            return text
        return patch.object(Path,'read_text',changed)

    with reject('unexpected LibreLane error'), edit(raw/q.RUN/'error.log',' - deferred',' - deferred\nother error'):
        q.check_exit(raw,False)
    with reject('lost DRC failure'), edit(d2[76]/'manufacturability.rpt','Failed','Passed'):
        q.check_exit(other,True)
    with reject('tool invocations'), edit(dirs[70]/'lvs_script.lvs',' -blackbox',''):
        q.configuration(raw,dirs,False)
    with reject('tool environment'), edit(dirs[66]/'_env.tcl','MAGIC_DRC_USE_GDS) 1','MAGIC_DRC_USE_GDS) 0'):
        q.configuration(raw,dirs,False)
    with reject('Netgen log'), edit(dirs[70]/'netgen-lvs.log','Circuits match uniquely.','No match.'):
        q.configuration(raw,dirs,False)
    with reject('LVS scope'), edit(dirs[70]/'reports/lvs.netgen.rpt','Circuits match uniquely.','No match.'):
        q.lvs(raw,dirs,cfg,paths)

    def mutate(path, key, value):
        def patched(p):
            data = q.r.read(p)
            if p==path:
                bucket = data.get('metrics',data)
                if bucket[key]==value:
                    raise RuntimeError('mutation did not apply')
                bucket[key] = value
            return data
        return patch.object(q,'read',patched)

    with reject('unexpected Magic policy'), mutate(d2[67]/'config.json','ERROR_ON_MAGIC_DRC',True):
        q.configuration(other,d2,True)
    with reject('resolved configuration'), mutate(other/q.RUN/'resolved.json','ERROR_ON_LVS_ERROR',False):
        q.configuration(other,d2,True)
    with reject('output 66'), mutate(dirs[66]/'state_out.json',q.DRC,355405):
        q.chain(raw,dirs,False)
    with reject('input 68'), mutate(dirs[68]/'state_in.json',q.DRC,0):
        q.chain(raw,dirs,False)
    with reject('output 70'), mutate(d2[70]/'state_out.json','design__lvs_error__count',1):
        q.chain(other,d2,True)
    with reject('final metrics'), mutate(other/q.RUN/'final/metrics.json',q.DRC,0):
        q.chain(other,d2,True)
    with reject('continuation stream changed'):
        q.views(raw,state,'0'*64)

    # A missing XML item must fail even with a valid category and multiplicity.
    with (dirs[66]/'reports/drc.magic.lyrdb').open() as f:
        prefix = f.read(2048)
    with reject('XML polygons'):
        q.xml_items(StringIO(prefix.split('</item>')[0]+'</item></items></report-database>'),q.MARKS['rules'])

    # Force a touching marker through both actual classifiers, bypassing the outer hash comparison.
    marker = dirs[66]/'reports/drc.magic.rpt'
    sites = q.def_sites(paths['def'],cfg)
    changed = marker.read_bytes().replace(b'228.200um',b'228.160um',1)
    with reject('outside, touching'), patch.object(Path,'open',return_value=StringIO(changed.decode())):
        q.raw_def(marker,sites)
    with reject('GDS marker outside'), patch.object(Path,'read_bytes',return_value=changed):
        q.raw_gds(marker,list(sites.values()),{v:k for k,v in sites.items()},q.MARKS['rules'])


if __name__=='__main__':
    if len(sys.argv)!=3:
        sys.exit('usage: test_qualify.py MAGIC_RUN CONTINUED_RUN')
    probes(*map(Path,sys.argv[1:]))
