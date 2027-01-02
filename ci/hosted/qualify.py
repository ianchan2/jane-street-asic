"""Check one exact Atlas failure and its optional isolated continuation. No CAD."""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'hardening/repair'))
import compare
import repair as r
from repair import read, require, sha, checked, TOP, RUN

EXITS = read(ROOT / 'evidence/flow-exits.json')
MARKS = read(ROOT / 'evidence/markers.json')
PIN = MARKS['sha256']
LVS = EXITS['continued_netgen']
DRC = 'magic__drc_error__count'
TRACE = 'RM_IHPSG13_1P_64x16_c2'
BANK = 'RM_IHPSG13_1P_512x16_c2_bm_bist'
STEPS = ('odb-checkdesignantennaproperties magic-drc checker-magicdrc magic-spiceextraction '
         'checker-illegaloverlap netgen-lvs checker-lvs checker-setupviolations checker-holdviolations '
         'checker-maxslewviolations checker-maxcapviolations misc-reportmanufacturability').split()
LIBS = {'sg13cmos5l_stdcell': '7dd7f87104bf1c539be47a7dc2510166bc82e060fc0139d97d8617cdf8f4c5da',
        'sg13cmos5l_io': '1b07a9ee943fa0d9ed49c16f677f9b22d2098ac557e23477fe373ec279bafcf5'}


def configuration(base, dirs, continued):
    """Bind the complete resolved configuration, every stage configuration and invocations."""
    cfg = read(base / RUN / 'resolved.json')
    args = checked(base, 'args').read_text().splitlines()
    root = r.safe(Path(args[1]))
    command = EXITS['conditional_67_to_76' if continued else 'original_66_to_76']['command']
    require(args == command.replace('$PDK_ROOT', str(root)).split()[3:], 'LibreLane arguments')
    kit = (root / r.PDK).resolve(strict=True)
    require(kit.is_relative_to(root) and cfg['PDK_ROOT'] == str(kit.parent), 'PDK paths')
    decks = {k:PIN[k] for k in ('MAGICRC', 'MAGIC_TECH', 'MAGIC_PDK_SETUP')}
    decks['NETGEN_SETUP'] = '1d46fb0844f236d79059f078f35e0301dcbca74fb24389a47a5854ea270352b5'
    for key,pin in decks.items():
        require(sha(Path(cfg[key])) == pin, 'PDK file ' + key)
    for lib, pin in LIBS.items():
        require(sha(kit / 'libs.ref' / lib / 'spice' / (lib+'.spice')) == pin, lib)

    def normalize(text):
        require('@RUN@' not in text and '@PDK@' not in text, 'unexpected path token')
        return text.replace(str(base)+'/', '@RUN@/').replace(str(kit.parent)+'/', '@PDK@/').replace(
            '"'+str(kit.parent)+'"', '"@PDK@"')

    def fingerprint(obj):
        return r.identity(json.loads(normalize(json.dumps(obj))))

    stages = {p.name: read(p/'config.json') for i,p in dirs.items() if i >= (67 if continued else 66)}
    for config in (cfg, stages[dirs[67].name]):
        require(config['ERROR_ON_MAGIC_DRC'] is (not continued), 'unexpected Magic policy')
    require(fingerprint(dict(cfg, ERROR_ON_MAGIC_DRC=True)) ==
            'aef167d7fb6c564542b4c6d919fc2260ef12d3966790abbd08e92b5228143f6e', 'resolved configuration')
    stage_id = fingerprint(stages)
    require(stage_id == ('fe2f357c792e569af1ebefd5982965870136cbae66ddbc0bb57a5c68fb4ada06' if continued else
                         'd6da86d339e63006e42eb39e1a4da0a766e583076a4ea6c8822e56c6eb786928'), 'stage configs')
    # The script includes both library reads, the powered netlist, setup script and -blackbox -json.
    commands = [checked(dirs[i],'COMMANDS') for i in (66,68,70)] + [checked(dirs[70],'lvs_script.lvs')]
    require(r.identity([normalize(p.read_text()) for p in commands]) ==
            'ef4e1fa2a00eb95630a19a5880417deda01e4f23fa69d426f79559e9c99698fc', 'tool invocations')
    env = {66:'da0c59d7391daf1b8fab5ad8815f408b72fd89f1e32c7af359315894905777db',
           68:'1ef19dade685706aa897ba40ea66b678f83e098aff6557103525e581cfbae27e',
           70:'16a314460e81281ce4c8134f4617d50f660627a79c9e84898c231d5a0e8f148b'}
    for i,pin in env.items():
        if i!=66 or not continued:
            require(r.digest(normalize(checked(dirs[i],'_env.tcl').read_text()).encode())==pin,
                    'tool environment '+str(i))
    ng = normalize(checked(dirs[70],'netgen-lvs.log').read_text())
    require(r.digest(ng.encode()) == '19aa48ded235937e70f601d29ae379fef95f6772188112265538c25b66859b4e',
            'Netgen log including implicit pins, placeholders and unique match')
    return cfg, stage_id


def chain(base, dirs, continued):
    initial = dirs[65]/'state_out.json'
    relative = r.relative_state(initial)
    prior = r.absolute_state(relative, base)
    prior['metrics'] = prior['metrics'].copy()
    require(prior == read(initial), 'foreign state path')
    # Same 14 elapsed durations excluded from the comparison copy as in repair.py.
    state65 = '5b74ba3694a6ce2bb32c85d961cb412406d0124382ed57f5b0b14fa71e0e8322'
    metrics = relative['metrics'].copy()
    for k in r.SECONDS:
        require(type(metrics[k]) in (int, float) and 0 <= metrics[k] < float('inf'), 'timer '+k)
        metrics[k] = None
    require(r.identity(dict(relative, metrics=metrics)) == state65, 'export identity')
    for i in range(66,77):
        step = dirs[i]
        require(r.identity(read(step/'state_in.json')) == r.identity(prior), 'input '+step.name)
        out = step/'state_out.json'
        if i == 67 and not continued:
            require(not out.exists() and not out.is_symlink(), 'failed checker emitted a state')
            continue  # Deferred checker fails, stage 68 must still consume the stage 66 failure.
        if i == 66:
            prior['metrics'][DRC] = 355406
        if i == 68:
            prior['spice'] = str(step/(TOP+'.spice'))
            prior['metrics']['magic__illegal_overlap__count'] = 0
        if i == 70:
            prior['metrics'].update(LVS['error_metrics'])
        require(r.identity(read(out)) == r.identity(prior), 'output '+step.name)
    require(r.identity(read(base/RUN/'final/metrics.json')) == r.identity(prior['metrics']), 'final metrics')
    return relative


def check_exit(run, continued):
    code = 0 if continued else 2
    require(sha(checked(run,'route.exit')) == r.digest(f'{code}\n'.encode()), 'wrong exit')
    log = checked(run,'route.log').read_text()
    deferred = '355406 Magic DRC errors found.'
    warnings = 'klayout__drc_error__count not reported. KLayout.DRC may have been skipped.\n'
    require(checked(run, RUN+'/error.log').read_text() == ('' if continued else deferred+' - deferred\n'),
            'unexpected LibreLane error')
    require(checked(run, RUN+'/warning.log').read_text() == ((deferred+'\n' if continued else '')+warnings),
            'unexpected LibreLane warning')
    errors = re.findall(r'^\[\d\d:\d\d:\d\d\]\s+ERROR\s+(.+)$', log, re.M)
    if continued:
        require(not errors and 'Flow complete.' in log and deferred in log, 'continuation status')
    else:
        require(len(errors) == 3 and errors[0].startswith(deferred+' - deferred') and
                errors[1].startswith('The following error was encountered') and
                errors[2].startswith('LibreLane will now quit.') and
                'One or more deferred errors were encountered: '+deferred in ' '.join(log.split()), 'failure scope')
    for token in ['Check for Magic Illegal Overlap errors clear.', 'Check for LVS errors clear.',
                  'Circuits match uniquely.', "Skipping step 'KLayout DRC Checker'"] + [
                      'No '+name+' violations found' for name in ('setup','hold','max slew','max cap')]:
        require(token in log, 'missing evidence '+token)
    rpt = checked(run, RUN+'/76-misc-reportmanufacturability/manufacturability.rpt').read_text()
    require(rpt == '* Antenna\nPassed ✅\n\n* LVS\nPassed ✅\n\n* DRC\nFailed 𐄂\nKLayout DRC errors: N/A\n'
            'Magic DRC errors: 355406\nCheck the report directories of KLayout.DRC and Magic.DRC.\n\n'
            and rpt in log, 'lost DRC failure')
    return code


def views(base, state, previous):
    paths = {k:checked(base,state[k]) for k in ('gds','klayout_gds','def','nl','pnl','lef')}
    actual = sha(paths['gds'])
    if previous is None:
        source = compare.SOURCE.read_bytes()
        require(r.digest(source) == compare.PIN == PIN['gds'], 'GDS reference')
        if actual != compare.PIN:
            report = compare.compare(source,paths['gds'].read_bytes())
            require(report['status']=='dates_only' and report['equal_after_date_zeroing'], 'GDS changed')
    else:
        require(actual == previous, 'continuation stream changed')
    for key,path in paths.items():
        pin = actual if key in ('gds','klayout_gds') else PIN[key]
        require(sha(path)==pin and sha(checked(base, f'{RUN}/final/{key}/{path.name}'))==pin, 'view '+key)
    return paths, actual


def lvs(base, dirs, cfg, paths):
    ext,ng = dirs[68],dirs[70]
    require('set ::env(MAGIC_EXT_USE_GDS) 0\n' in (ext/'_env.tcl').read_text() and
            f"> def read {paths['def']} -noblockage" in (ext/'magic-spiceextraction.log').read_text() and
            f"set ::env(NETGEN_SETUP) {cfg['NETGEN_SETUP']}\n" in (ng/'_env.tcl').read_text(), 'extraction mode')
    spice = 'b1eadab050fb38f1ed4c0342fb26cd040b77fcccd9fc4a024c081570fb9e376b'
    for p in (ext,base/RUN/'final/spice'):
        require(sha(checked(p,TOP+'.spice'))==spice, 'stock abstract SPICE')
    report = checked(ng,'reports/lvs.netgen.rpt')
    data = checked(ng,'reports/lvs.netgen.json')
    require(sha(report) == LVS['report_sha256'] and
            sha(data) == '072fe42c2b2df1bf943084e5ca0cfe3416bf3fde3f1f0cbf88db36e70e443e25', 'Netgen reports')
    text,top = report.read_text(),read(data)[-1]
    one,two = top['devices']
    require(text.count('Final result:') == text.count(LVS['result']) == 1 and top['name'] == [TOP,TOP]
            and top['nets']==[35168,35168] and not top['badnets'] and not top['badelements'] and one==two
            and sum(dict(one).values())==35063 and dict(one)[TRACE]==1 and dict(one)[BANK]==6, 'LVS scope')
    return dict(LVS, spice_sha256=spice, json_sha256=sha(data))


def def_sites(path, cfg):
    text = path.read_text().replace('\\','')
    require('UNITS DISTANCE MICRONS 1000 ;' in text and 'DESIGN '+TOP+' ;' in text, 'DEF units')
    sizes = {}
    for m in (BANK,TRACE):
        lef, = cfg['MACROS'][m]['lef']
        p = Path(lef)
        require(sha(p)==PIN[m+'.lef'] and '  ORIGIN 0 0 ;' in p.read_text(), 'LEF '+m)
        sizes[m] = tuple(int(Decimal(a)*1000) for a in re.search(r'  SIZE (\S+) BY (\S+) ;',p.read_text()).groups())
    sites = {}
    for n,m,x,y,o in re.findall(r'^ +- (\S+) (RM_\S+) \+ FIXED \( (\d+) (\d+) \) (FS|N) ;$',text,re.M):
        w,h = sizes[m]
        sites[n] = (int(x),int(y),int(x)+w,int(y)+h)
    require(len(sites)==text.count(' RM_IHP')==7 and sites.keys()==MARKS['inside'].keys(), 'DEF sites')
    return sites


def gds_sites(path):
    """Read direct SREFs, transforms and layer 189/4 master boundaries at 1 nm DBU."""
    raw = path.read_bytes()
    data,_,cells,_ = compare.parse(raw)
    require(bytes.fromhex('001403053e4189374bc6a7f03944b82fa09b5a54') in data[:cells[TOP].start], 'GDS units')
    heights = {TRACE:64360,BANK:191340}
    for name,h in heights.items():
        low = -225 if name==TRACE else 0
        edges = [e for e in compare.elements(data,cells[name])
                 if e.startswith(bytes.fromhex('0004080000060d0200bd00060e020004'))]
        edge, = edges
        require(struct.unpack_from('>10i',edge,20)==(0,low,0,h,236800,h,236800,low,0,low), 'SRAM boundary')
    boxes = []
    for elem in compare.elements(data,cells[TOP]):
        if not elem.startswith(b'\x00\x04\x0a\x00') or elem[8:11]!=b'RM_':
            continue
        n = 4+struct.unpack_from('>H',elem,4)[0]
        master = elem[8:n].rstrip(b'\0').decode('ascii')
        flags = elem[n:-16]
        require(flags in (b'',bytes.fromhex('00061a018000')) and elem[-16:-12]==b'\x00\x0c\x10\x03', 'SRAM SREF')
        x,y = struct.unpack_from('>ii',elem,len(elem)-12)
        h = heights[master]
        # Even for the trace RAM, exclude the extra 225 nm below its LEF origin.
        y -= h if flags else 0
        boxes.append((x,y,x+236800,y+h))
    require(len(boxes)==len(set(boxes))==7, 'GDS SRAM inventory')
    return boxes


def raw_def(path, sites):
    sep = '-'*40
    results = {}
    with path.open(encoding='ascii') as rows:
        require(next(rows)==TOP+'\n' and next(rows)==sep+'\n','Magic header')
        while True:
            rule = next(rows).rstrip()
            if rule == '[INFO] COUNT: 355406':
                require(rows.read()=='[INFO] Should be divided by 3 or 4\n\n','Magic footer')
                break
            require(rule not in results and next(rows)==sep+'\n','Magic rule')
            counts = Counter()
            digest = sha256()
            minimum = 10**9
            for line in rows:
                if line == sep+'\n':
                    break
                a,b,c,d = [int(v.removesuffix('um').replace('.','')) for v in line.split()]
                owners = [(name,min(a-x,b-y,u-c,v-d)) for name,(x,y,u,v) in sites.items()
                          if x<a<c<u and y<b<d<v]
                require(len(owners)==1, 'outside, touching or ambiguous DEF marker')
                name,gap = owners[0]
                counts[name] += 1
                if gap < minimum:
                    minimum,nearest = gap,[a,b,c,d]
                digest.update(struct.pack('>4i',a,b,c,d))
            results[rule] = dict(inside=dict(counts),count=sum(counts.values()),minimum_nm=minimum,
                                 nearest_nm=nearest,ordered_sha256=digest.hexdigest())
    require(results==MARKS['rules'], 'raw DEF rule/site counts, inset or ordered rectangles')
    return results


def raw_gds(path, boxes, names, rules):
    """Second scan directly from bytes, independent of the text parser and DEF origins."""
    seen = Counter()
    minimum = 10**9
    parts = path.read_bytes().split(b'-'*40+b'\n')
    require(len(parts)==2*len(rules)+2, 'section count')
    for i in range(1,len(parts)-1,2):
        key = parts[i].strip().decode('ascii')
        groups = Counter()
        for block in re.finditer(rb'^ ((?:\d+\.\d{3}um ){3}\d+\.\d{3}um)$',parts[i+1],re.M):
            l,b,r,t = [int(Decimal(s.decode())*1000) for s in block[1][:-2].split(b'um ')]
            require(r>l and t>b, 'invalid GDS marker')
            hits = []
            for box in boxes:
                x,y,u,v = box
                inset = min(l-x,b-y,u-r,v-t)
                if inset>0:
                    hits.append((box,inset))
            require(len(hits)==1, 'GDS marker outside, touching or ambiguous')
            box,inset = hits[0]
            minimum = min(inset,minimum)
            groups[names[box]] += 1
        require(groups==rules[key]['inside'], 'GDS site/rule mismatch')
        seen.update(groups)
    require(seen==MARKS['inside'] and sum(seen.values())==355406 and minimum==40, 'GDS counts or inset')
    return dict(inside=seen, minimum_inset_nm=minimum, outside=0, raw_magic=sum(seen.values()))


def xml_items(path, rules):
    labels = {}
    counts = Counter()
    digest = defaultdict(sha256)
    for _,item in ET.iterparse(path):
        if item.tag=='category' and len(item):
            name = item.findtext('name')
            rule = item.findtext('description')
            require(name not in labels and rule in rules and rule not in labels.values(), 'XML category')
            labels[name] = rule
        if item.tag!='item':
            continue
        rule = labels[item.findtext('category').strip("'")]
        require(item.findtext('cell')==TOP and int(item.findtext('multiplicity'))==rules[rule]['count'], 'XML item')
        poly,note = (v.text for v in item.findall('values/value'))
        require(note=="text: 'None'", 'XML note')
        x,y,u,v = re.fullmatch(r'polygon: \(([.\d]+),([.\d]+);([.\d]+),\2;\3,([.\d]+);\1,\4\)',poly).groups()
        digest[rule].update(struct.pack('>4i',*(int(a.replace('.','')) for a in (x,y,u,v))))
        counts[rule] += 1
        item.clear()
    for rule,n in counts.items():
        require(n==rules[rule]['count'] and digest[rule].hexdigest()==rules[rule]['ordered_sha256'], 'XML polygons')
    missing = {k:v['count'] for k,v in rules.items() if k not in counts}
    require(missing==MARKS['raw_only'] and sum(counts.values())==355268 and
            labels['Cnt.c'].endswith('(Cnt.c SRAM exception)'), 'unexpected XML omissions')
    return dict(xml_entries=sum(counts.values()), raw_only=missing)


def magic(step, paths, cfg):
    raw,xml = (checked(step, 'reports/drc.magic.'+suffix) for suffix in ('rpt','lyrdb'))
    log = checked(step,'magic-drc.log').read_text()
    require(f"set ::env(CURRENT_GDS) {paths['gds']}\n" in (step/'_env.tcl').read_text()
            and 'DRC style is now "drc(full)"' in log and f'[INFO] DRC Checking DONE ({raw})' in log
            and re.findall(r'^\[INFO\] COUNT: (\d+)$',log,re.M)==['355406'], 'full Magic check')
    require(sha(raw)==PIN['raw'] and sha(xml)==PIN['xml'], 'Magic reports changed')
    sites = def_sites(paths['def'],cfg)
    boxes = gds_sites(paths['gds'])
    require(set(boxes)==set(sites.values()),'GDS and DEF/LEF disagree')
    rules = raw_def(raw,sites)
    return dict(raw_sha256=PIN['raw'],xml_sha256=PIN['xml'],drc_status='FAIL',
                **raw_gds(raw,boxes,{v:k for k,v in sites.items()},rules),**xml_items(xml,rules))


def session(base, stock=None):
    continued = stock is not None
    require(r.safe(base).resolve(strict=True)==base, 'noncanonical session')
    require(all(PIN[k]==v for k,v in EXITS['common_sha256'].items()), 'evidence mismatch')
    _,lock = r.bind(r.PACKET)
    r.verify(base, {'inputs.json':PIN['input_manifest'], **lock['inputs']})
    dirs = {i:base/RUN/f'{i}-{s}' for i,s in enumerate(STEPS,65)}
    require(all(p.resolve(strict=True)==p for p in dirs.values()), 'foreign stage directory')
    code = check_exit(base, continued)
    cfg,stage_id = configuration(base, dirs, continued)
    state = chain(base,dirs,continued)
    paths,actual = views(base,state,stock['gds_sha256'] if continued else None)
    result = dict(exit_code=code, error_on_magic_drc=cfg['ERROR_ON_MAGIC_DRC'], stage_configs_sha256=stage_id,
                  route_log_sha256=sha(base/'route.log'), gds_sha256=actual,
                  stream='identical' if actual==compare.PIN else 'dates_only',
                  lvs=lvs(base,dirs,cfg,paths), manufacturability_drc='FAIL')
    if not continued:
        result['magic'] = magic(dirs[66],paths,cfg)
    result['verified_views_sha256'] = {k:actual if k in ('gds','klayout_gds') else PIN[k] for k in paths}
    return result,state


def qualify(base, other=None):
    original,state = session(base)
    report = dict(stock=original)
    if other:
        require(other.parent==base.parent and other!=base, 'need distinct sibling')
        continued,second = session(other,original)
        require(r.identity(second)==r.identity(state), 'changed continuation state')
        require(checked(base,'args').read_text().splitlines()[1] ==
                checked(other,'args').read_text().splitlines()[1], 'changed kit root')
        expected = json.dumps(read(base/RUN/'resolved.json')).replace(str(base)+'/',str(other)+'/')
        require(dict(json.loads(expected), ERROR_ON_MAGIC_DRC=False) == read(other/RUN/'resolved.json'),
                'unexpected resolved config delta')
        for suffix in ('COMMANDS','magic-drc.log','reports/drc.magic.rpt','reports/drc.magic.lyrdb'):
            key = RUN+'/66-magic-drc/'+suffix
            require(sha(checked(base,key))==sha(checked(other,key)), 'stage 66 copy drift')
        report['conditional'] = continued
    return report


if __name__=='__main__':
    if not ((len(sys.argv)==3 and sys.argv[1]=='stock') or (len(sys.argv)==4 and sys.argv[1]=='conditional')):
        sys.exit('usage: qualify.py stock MAGIC_RUN | conditional MAGIC_RUN CONTINUED_RUN')
    try:
        print(json.dumps(qualify(*map(Path,sys.argv[2:])),indent=2,sort_keys=True))
    except (ValueError, OSError, KeyError, TypeError, AttributeError, StopIteration, struct.error, ET.ParseError) as exc:
        sys.exit('HOLD. '+str(exc))
