"""Replay recorded 60 MHz turnarounds. Fresh runs require the frozen kit and Icarus."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

if not __debug__:
    sys.exit("Enable assertions")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import run, turn_can as can, turn_usb as usb, turn_wire as wire
from check import coverage, probes
from edges import inspect, late_reference
from terminal import measure

CAP = HERE/'capture'
REF = json.loads((CAP/'turns.json').read_bytes())
CLEAR = {'arbitration':262825, 'usb_ep0':512747}


def defer(bench, ports):
    # Diagnostic only. Count every asynchronous conflict and still exit fatally.
    # The original falling-edge ownership and unknown-value checks remain active.
    from observe import instrument
    src=instrument(bench,ports)
    old='$fatal(1,"dual drive at %0t",$time);'
    end='#(hz==90 ? 5500 : 8300); $finish;'
    assert src.count(old)==src.count(end)==1
    return src.replace('integer edgefile,','integer conflicts=0; integer edgefile,').replace(old,'''begin
            $display("ownership violation tick %0d time %0d en=%02x data=%02x outside=%02x",cycle,$time,uio_oe,uio_out,outside);
            conflicts=conflicts+1;
        end''').replace(end,'''#(hz==90 ? 5500 : 8300);
        if (conflicts) $fatal(1,"deferred ownership failures %0d",conflicts);
        $finish;''')


def decode(rows):
    """Delta-coded time and full vector. Keep every row, even at identical times."""
    t = 0
    for line in rows.splitlines():
        delta, rest = line.split(b' ', 1)
        t += int(delta)
        yield str(t).encode()+b' '+rest+b'\n'


def strict_prefix(pins, late, edges):
    # Validate the three streams up to the first strict fatal against the diagnostic.
    before = b''.join(line for line in edges.splitlines(keepends=True) if int(line.split()[0]) < 204464)
    return {key:sha256(b).hexdigest() for key,b in
            [('out.hex',pins[:204464*7]), ('late.hex',late[:204463*7]), ('edges.txt',before)]}


# These complete endings are the expected negative control. Never accept a
# generic nonzero simulator exit, another fatal or a different stopping point.
STOPS = {
    'exclusive': ['FATAL: test.sv:22: dual drive at 3407733333',
                  '       Time: 3407733333  Scope: cold'],
    'diagnostic': [
        'ownership violation tick 204463 time 3407733333 en=01 data=00 outside=fe',
        'ownership violation tick 212885 time 3548100000 en=01 data=00 outside=fe',
        'Samples 262838',
        'FATAL: test.sv:148: deferred ownership failures 2',
        '       Time: 4380641633  Scope: cold'],
}


def digest(b):
    return sha256(b).hexdigest()


def logs(label, folder=None):
    ending = REF['endings'][label]
    if label in STOPS:
        assert ending == STOPS[label], 'wrong CAN failure'
    else:
        count = 512760 if label=='usb_ep0' else 262838
        assert len(ending)==2 and ending[0]==f'Samples {count}' and '$finish' in ending[1]
    clock = (CAP/'live_memory.log').read_text().splitlines()[:39]
    lines = clock + REF['memory']['usb_ep0' if label=='usb_ep0' else 'exclusive']
    assert len(lines)==63 and all(len(v)==4 for v in probes(lines,60).values())
    raw = ('\n'.join(lines+ending)+'\n').encode()
    assert digest(raw)==REF['logs'][label]
    if folder:
        assert raw==(folder/'run.log').read_bytes()
    return lines + [s for s in ending if s.startswith('ownership ')]


def original(name, root=None, strict=False):
    """Regenerate the exact program, peer and endpoint verdict without a simulator."""
    r = REF[name]
    assert r['name']==name
    case = run.EXT/name
    capture = case/'capture'
    receipt = json.loads((capture/'receipt.json').read_bytes())
    assert receipt['netlist']==REF['model']['gate_sha256']
    assert receipt['harness']==run.digest(run.ROOT/'test/pins.sv')
    pins = gzip.decompress((capture/'pins.hex.gz').read_bytes())
    assert digest(pins)==r['falling_sha256']==receipt['capture']['gate']==receipt['capture']['rtl']
    assert len(pins)==7*receipt['clocks']
    with TemporaryDirectory() as tmp:
        d = Path(tmp)
        cmd = [sys.executable,'-IB',case/'case.py']
        sp.run([*cmd,'make',d/'input'],check=True,stdout=sp.DEVNULL)
        assert {p.name:run.digest(p) for p in (d/'input').iterdir()}==receipt['inputs']
        stim = (d/'input/stim.txt').read_bytes()
        (d/'out.hex').write_bytes(pins)
        decision = sp.check_output([*cmd,'check',d/'input',d/'out.hex'])
        assert decision==(capture/'decision.txt').read_bytes()
        assert digest(decision)==receipt['decision']==r['decision_sha256']
    tick,late = late_reference(pins,stim)
    assert tick==CLEAR[name] and digest(late)==r['late_sha256']
    assert digest(stim)==r['stimulus_sha256']
    events = b''.join(decode(gzip.decompress((CAP/(name+'.gz')).read_bytes())))
    assert digest(events)==r['edge_sha256']
    label = 'usb_ep0' if name=='usb_ep0' else 'diagnostic'
    if root:
        folder = root/name
        assert {p.name:run.digest(p) for p in (folder/'input').iterdir()}==receipt['inputs']
        assert (folder/'stim.txt').read_bytes()==stim
        if strict:
            assert {k:run.digest(folder/k) for k in ('out.hex','late.hex','edges.txt')}==r['strict_prefix']
        else:
            assert (folder/'out.hex').read_bytes()==pins and (folder/'late.hex').read_bytes()==late
            assert (folder/'edges.txt').read_bytes()==events
    samples = logs(label,root/name if root and not strict else None)
    assert digest(('\n'.join(samples)+'\n').encode())==r['probe_sha256']
    report = inspect(events,pins,60,tick)
    assert report==r['edges'] and report['clear_event']['after_fall_ps']==measure()
    if name=='arbitration':
        logs('exclusive',root/name if root and strict else None)
        assert strict_prefix(pins,late,events)==r['strict_prefix']
        timing = can.analyze(stim,pins,events)
        assert r['ownership']=='FAIL' and timing['same_low_overlap_ps']=={'204464':10397,'212886':10396}
    else:
        timing = usb.analyze(stim,pins,events)
        assert r['ownership']=='pass' and r['strict_prefix'] is None
        usb.challenge(stim,pins,events)
    assert timing==r['timing']
    return pins,late,events


def shared(outputs, d=None):
    """Check the measured resolved wire and exercise role mutations before comparing digests."""
    ref = REF['shared']
    logs('shared',d)
    saved = gzip.decompress((CAP/'shared.gz').read_bytes())
    pins,late,events = outputs
    bus = saved
    with TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        stim = wire.stimulus(tmp)
        if d:
            assert stim==(d/'stim.txt').read_bytes()
            assert (d/'calls.json').read_bytes()==(tmp/'calls.json').read_bytes()
            pins,events,bus = ((d/f).read_bytes() for f in ('out.hex','edges.txt','bus.txt'))
        info,failures = can.attack(can.verify,stim,pins,events,bus)
        blocked = 'forbidden sink after arbitration loss'
        assert failures=={'hidden':blocked,'edge-only':blocked,'false-ack':'false ACK'}
        (tmp/'pins').write_bytes(pins)
        answers = wire.case.receive(tmp,tmp/'pins')
        pops = [r['byte'] for r in answers[1::2]]
        assert len(answers)==18 and pops==[0,2,2,2,3,3,3,1,0]
    rise = can.rising(bus)
    assert (pins,late,events)==outputs and bus==saved
    if d:
        assert (d/'late.hex').read_bytes()==late and (d/'rise.txt').read_bytes()==rise
    assert ref==dict(**info,pops=pops,rejections=failures,stimulus_sha256=digest(stim),
                     bus_sha256=digest(bus),rising_sha256=digest(rise),edges_sha256=digest(events))


def check(label=None, root=None):
    from delays import parse
    assert coverage(None)==REF['model']
    ports = parse(gzip.decompress((HERE/'routed.sdf.gz').read_bytes()).decode())[1]['']
    source = (run.ROOT/'test/pins.sv').read_text()
    for key,fn in [('exclusive',run.instrument),('diagnostic',defer),
                   ('usb_ep0',run.instrument),('shared',wire.wired)]:
        bench = fn(source,ports).encode()
        assert digest(bench)==REF['benches'][key]
        if label==key:
            assert (root/'test.sv').read_bytes()==bench
    original('usb_ep0',root if label=='usb_ep0' else None)
    print('USB EP0 PASS · 44 transactions, 25 replies, 926 intermediate SE0 intervals')
    outputs = original('arbitration',root if label in STOPS else None,label=='exclusive')
    print('CAN exclusive FAIL reproduced · dual drive at 3407733333 ps, two overlaps in diagnostic')
    shared(outputs,root if label=='shared' else None)
    print('CAN shared PASS · 528 bits, three conditional ACKs, three rejected mutations')


def fresh(label, root, kit, binary):
    if label=='shared':
        return wire.simulate(root,kit,binary)
    name = 'arbitration' if label in STOPS else 'usb_ep0'
    run.SPEED[name] = 60
    old = run.instrument
    if label=='diagnostic':
        run.instrument = defer
    try:
        run.run(SimpleNamespace(test=name,jobs=1,kit=kit,bin=binary,out=root))
    except sp.CalledProcessError as exc:
        if label not in STOPS or exc.returncode!=1 or Path(exc.cmd[0]).name!='vvp':
            raise
        logs(label,root/name)
    else:
        assert label not in STOPS, 'expected a strict ownership failure'
    finally:
        run.instrument = old


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fresh',choices=('usb_ep0','exclusive','diagnostic','shared'))
    for arg in ('out','kit','bin'):
        p.add_argument('--'+arg,type=Path)
    a = p.parse_args()
    if any(vars(a).values()) and not all(vars(a).values()):
        p.error('supply --fresh CASE --kit KIT --bin BIN --out NEW')
    try:
        if a.fresh:
            fresh(a.fresh,a.out.resolve(),a.kit.resolve(),a.bin.resolve())
        check(a.fresh,a.out)
    except Exception:
        if a.fresh not in STOPS:
            raise
        import traceback
        traceback.print_exc()
        sys.exit(2)
    if a.fresh in STOPS:
        sys.exit('VERIFIED EXPECTED FAILURE · '+STOPS[a.fresh][-2])
