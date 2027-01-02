"""A separate wired-AND experiment, using the same Atlas program and tick boundaries."""
import json, os, subprocess, sys
from hashlib import sha256
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE)]
import run
sys.path.insert(0,str(run.EXT/'arbitration'))
import case

if not __debug__:
    sys.exit('Enable assertions')


def stimulus(folder):
    source,image,bench,starts=case.build()
    ref=json.loads((case.HERE/'capture/receipt.json').read_bytes())
    assert sha256(image).hexdigest()==ref['inputs']['image.bin']
    assert sha256(source.encode()).hexdigest()==ref['inputs']['boot.asm']
    # Each competitor independently transmits its own stuffed codeword from SOF.
    # The last two fields are CRC delimiter and a released ACK slot.
    for spec,t in zip(case.CASES,starts):
        name,_,ident,data,cut,_=spec
        if cut is not None:
            frame=case.encode(ident,data,name)+('01' if name=='delimiter' else '11')
            for bit in frame:
                bench.overlay(t,120,pad_mask=1,outside=int(bit))
                t+=120
    assert len(bench)==ref['clocks']==262838
    bench.save(folder)
    assert run.digest(folder/'calls.json')==ref['inputs']['calls.json']
    return (folder/'stim.txt').read_bytes()


def wired(bench,ports):
    # Preserve the resolved input expression, disallow driven high and every other pad.
    text=run.instrument(bench,ports)
    assert 'uio_in=outside & (~uio_oe | uio_out)' in text
    changes={
        'time lastclk;':'''integer wirefd, samplefd;
        initial wirefd=$fopen("bus.txt","w");
        initial samplefd=$fopen("rise.txt","w");
        always @(uio_in[0]) if(cycle>10) $fdisplay(wirefd,"%0d %b",$time,uio_in[0]);
        time lastclk;''',
        'always @(outside or uio_oe) if(cycle>10 && (uio_oe & ~outside)!=0) $fatal(1,"dual drive at %0t",$time);':
        '''always @(outside or uio_oe or uio_out) if(cycle>10 &&
            (uio_out!==0 || uio_oe[7:1]!==0 || outside[7:1]!==7'h7f ||
            (^{outside,uio_oe})===1'bx)) $fatal(1,"open drain at %0t",$time);''',
        'half();half();':'half();$fdisplay(samplefd,"%b",uio_in[0]);half();',
        'if ((uio_oe & ~outside)!=0) $fatal(1,"dual drive %0d",n);':
        '''if (uio_out!==0 || uio_oe[7:1]!==0 || outside[7:1]!==7'h7f ||
                    uio_in[0] !== (outside[0] & ~uio_oe[0])) $fatal(1,"wire %0d",n);'''}
    for old,new in changes.items():
        assert text.count(old)==1
        text=text.replace(old,new)
    return text


def simulate(d,kit,binary):
    d.mkdir(parents=True)
    env=dict(os.environ,TMPDIR=str(d),OSS_CAD_HOME=str(binary.parent))
    def invoke(label,*cmd):
        with (d/(label+'.log')).open('xb') as log:
            subprocess.run(cmd,cwd=d,env=env,stdout=log,stderr=subprocess.STDOUT,
                           check=True,timeout=21600)
    models=run.inputs(kit)
    gates=run.ROOT/'physical/gates.v'
    bench=(run.ROOT/'test/pins.sv').read_text()
    ports=run.generate((run.HERE/'routed.sdf.gz').read_bytes(),gates.read_bytes(),models,bench,d)
    (d/'test.sv').write_text(wired(bench,ports))
    (d/'opts').write_text('+timescale+1ns/1ps\n')
    stim=stimulus(d)
    print('Wired peer',sha256(stim).hexdigest(),flush=True)
    invoke('version',binary/'iverilog','-V')
    invoke('compile',binary/'iverilog','-g2012','-gspecify','-Ttyp','-DFUNCTIONAL',
           '-DGL_TEST','-DSIM','-s','cold','-o','sim','-f','opts','pdk.v','lib.v',gates,'test.sv')
    invoke('run',binary/'vvp','-N','sim')
    assert stim==(d/'stim.txt').read_bytes()
    run.inputs(kit)
