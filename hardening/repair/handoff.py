"""Stage a fresh LibreLane continuation. Place next to repair.py. Never runs CAD."""
import argparse
from pathlib import Path
import os
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import repair as r

STAGES={
    'finish':('40-openroad-globalrouting','OpenROAD.CheckAntennas','OpenROAD.IRDropReport'),
    'export':('60-openroad-irdropreport','Magic.StreamOut','Odb.CheckDesignAntennaProperties'),
    'signoff':('65-odb-checkdesignantennaproperties','Magic.DRC','Misc.ReportManufacturability'),
    'conditional':('66-magic-drc','Checker.MagicDRC','Misc.ReportManufacturability'),
}

def plan(stage,old,new,pdk):
    step,first,last=STAGES[stage]
    path=f'{r.RUN}/{step}/state_out.json'
    args=['--pdk-root',str(pdk),'--pdk',r.PDK,'--run-tag','compare']
    if stage=='conditional':args+=['--override-config','ERROR_ON_MAGIC_DRC=false']
    args+=['--force-run-dir',r.RUN,'--with-initial-state',path,'--from',first,'--to',last,'src/config_merged.json']
    files=set()
    writes={'args':('\n'.join(args)+'\n').encode()}
    def state(file):
        src=r.checked(old,file)
        rel=r.relative_state(src)
        r.require(r.read(src)==r.absolute_state(rel,old),'foreign state path')
        def collect(v):
            if isinstance(v,dict):
                for x in v.values():collect(x)
            else:
                r.require(v.startswith(r.RUN+'/'),'foreign view')
                r.checked(old,v)
                files.add(v)
        collect({k:v for k,v in rel.items() if k!='metrics'})
        writes[file]=r.encode(r.absolute_state(rel,new))
        return rel
    rel=state(path)
    if stage=='conditional':
        prior=state(f'{r.RUN}/65-odb-checkdesignantennaproperties/state_out.json')
        incoming=state(f'{r.RUN}/66-magic-drc/state_in.json')
        r.require(incoming==prior,'stage 66 input drift')
        prior['metrics']['magic__drc_error__count']=r.bind(r.PACKET)[0]['magic_count']
        r.require(rel==prior,'stage 66 output drift')
        for suffix in ('reports/drc.magic.rpt','reports/drc.magic.lyrdb','magic-drc.log','COMMANDS'):
            files.add(f'{r.RUN}/66-magic-drc/'+suffix)
    return rel,files,writes

def stream_id(old,rel,expected,dates):
    gds=r.checked(old,rel['gds'])
    actual=r.sha(gds)
    if actual!=expected and dates:
        from compare import compare, SOURCE, PIN
        ref=SOURCE.read_bytes()
        r.require(r.digest(ref)==expected==PIN,'reference GDS')
        result=compare(ref,gds.read_bytes())
        r.require(result['status']=='dates_only' and result['equal_after_date_zeroing'],
                  'GDS changed beyond dates')
        print('Date-only stream difference, raw SHA-256',actual)
        return actual
    return expected


def stage_run(stage,old,new,pdk,dates=False):
    for d in (old,new,pdk):
        r.safe(d)
        r.require(d.resolve()==d,'use canonical paths')
    r.require(old.is_dir() and pdk.is_dir(),'missing source or PDK root')
    r.require(new.parent==old.parent and not new.is_symlink() and not new.exists(),'need a new sibling')
    r.require(not new.is_relative_to(pdk) and not new.is_relative_to(r.ROOT),'output nested in inputs')
    fp,lock=r.bind(r.PACKET)
    r.verify(old,{'inputs.json':lock['input_id'],**lock['inputs']})
    if stage=='conditional':
        r.require(fp.get('magic_count',0) and fp['magic_count']>0,'no recorded marker checkpoint')
    rel,files,writes=plan(stage,old,new,pdk)
    if stage in ('finish','export'):
        key,view=('state40','guide') if stage=='finish' else ('state60','after')
        r.require(r.matches(rel,dict(fp,fresh=True),key),'incoming checkpoint drift')
        r.check_views(old,fp[view],True)
    files.update(lock['inputs'])
    files.add('inputs.json')
    if stage in ('signoff','conditional'):
        pin=fp['export']
        targets={rel[k]:pin[k] for k in ('def','nl','pnl')}
        targets[rel['gds']]=targets[rel['klayout_gds']]=stream_id(old,rel,pin['gds'],dates)
        targets[rel['lef']]=pin['lef']
        if stage=='conditional':
            for key,suffix in [('raw','rpt'),('xml','lyrdb')]:
                targets[f'{r.RUN}/66-magic-drc/reports/drc.magic.'+suffix]=pin[key]
        r.verify(old,targets)
    new.mkdir(mode=0o700)
    for f in sorted(files):
        src=r.checked(old,f)
        dst=new/f
        dst.parent.mkdir(parents=True,exist_ok=True)
        with src.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b)
        r.require(r.sha(src)==r.sha(dst),'copy mismatch '+f)
    for name,body in writes.items():r.put(new/name,body)
    print('Staged',stage,'only. Review args before invoking LibreLane externally.')

if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=STAGES)
    for k in ('source','output','pdk_root'):p.add_argument(k,type=Path)
    p.add_argument('--dates',action='store_true',help='allow only BGNLIB and BGNSTR date payload changes')
    a=p.parse_args()
    if a.dates and a.stage not in ('signoff','conditional'):
        p.error('use --dates only on exported stream checks')
    try:stage_run(a.stage,a.source,a.output,a.pdk_root,a.dates)
    except (OSError,ValueError,KeyError) as exc:sys.exit('HOLD. '+str(exc))
