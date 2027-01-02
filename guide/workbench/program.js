// SPDX-License-Identifier: Apache-2.0
// Lane A only. Numeric operands are decimal or 0x-prefixed hexadecimal.
const lessons=[
  ['Shift out a byte','Swap MSB for LSB. The first bit changes. The result byte stays the same.',
   '0xb2',12,1,`# UI3 rises to start
WAIT UI3 HIGH 2
X_PAYLOAD
TX_X
again:
SEND UO1 MSB 4
PIN UO2 HIGH 4
PIN UO2 LOW 2
LOOP 8 again
PIN UO1 HIGH 2
RX_X
HALT`],
  ['Capture a timestamp','Move the input edge from 258 to 257. Now toggle UI4. Compare all three returned bytes.',
   '0 0 0',258,1,`CAP UI3 HIGH UI4 EDGE 16
STAMP
NEXT
X_TLO
RX_X
NEXT
X_THI
RX_X
HALT`],
  ['Change a pulse','Edit the LOW hold from 6 to 12 clocks. Check the output width and when the job finishes.',
   '0',8,0,`WAIT UI3 HIGH 1
PIN UO1 LOW 6
PIN UO1 HIGH 2
STAMP
X_TLO
RX_X
HALT`],
  ['Check a qualifier pin','Run with UI4 low and inspect fault 2. Set UI4 high and run again.',
   '0x49',14,0,`WAIT UI3 HIGH 2
TEST UI4 HIGH 1
X_PAYLOAD
XORI 255
TX_X
PIN UO1 LOW 12
send:
SEND UO1 LSB 10
LOOP 8 send
DELAY 1
PIN UO1 HIGH 12
RX_X
HALT`],
  ['Return a UART byte','Set a new byte and run. A bit lasts 12 clocks, including the loop. DELAY 1 covers the shorter fall-through.',
   '0x35',8,1,`WAIT UI3 HIGH 2
X_PAYLOAD
TX_X
PIN UO1 LOW 12
bits:
SEND UO1 LSB 10
LOOP 8 bits
DELAY 1
PIN UO1 HIGH 12
RX_X
HALT`]
];
function number(text,lo,hi){
  if(!/^(?:0x[\da-f]+|\d+)$/i.test(text)||+text<lo||+text>hi)
    throw Error('Expected '+lo+' to '+hi+', got '+text);
  return +text;
}
function assemble(text,fields){
  const labels=new Map(),ins=[],src=[];
  let line=0;
  try{
    for(let row of text.split('\n')){
      line++;
      row=row.split('#')[0].trim().toUpperCase();
      if(!row)continue;
      if(/^[A-Z_]\w*:$/.test(row)){
        const label=row.slice(0,-1);
        if(labels.has(label))throw Error('Duplicate label '+label);
        labels.set(label,ins.length);continue;
      }
      if(ins.length===256)throw Error('256 words per lane');
      ins.push([line,...row.split(/\s+/)]);src.push(row);
    }
    if(!ins.length)throw Error('Enter a program');
    const program=new Uint16Array(256).fill(0xffff);
    function pick(v,list){
      if(list.includes(v))return list.indexOf(v);
      throw Error('Expected '+list.filter(Boolean).join(' or ')+', got '+v);
    }
    const input=v=>pick(v,['UI3','UI4',null,'UIO0']);
    const output=v=>pick(v,['UO1','UO2','UO3','UIO0']);
    const level=v=>pick(v,['LOW','HIGH']);
    const address=v=>labels.has(v)?number(labels.get(v),0,ins.length-1):number(v,0,ins.length-1);
    for(const [at,[l,op,...args]] of ins.entries()){
      line=l;
      if(!Object.hasOwn(fields,op))throw Error('Unknown lane A instruction '+op);
      const [base,shift]=fields[op];
      if(shift.length!==args.length)throw Error(op+' takes '+shift.length+' operands');
      const [a,b,c,d,e]=args;
      let vs=[];
      if(['PIN','SEND','TAKE','TEST','WAIT'].includes(op)){
        const pin=['PIN','SEND'].includes(op)?output(a):input(a);
        vs=[pin,['SEND','TAKE'].includes(op)?pick(b,['MSB','LSB']):level(b),number(c,1,256)-1];
      }else if(op==='REACT'){
        vs=[number(a,0,3),pick(b,['INPUT','REPLY']),number(c,1,256)-1];
      }else if(op==='CAP'){
        if((input(a)<3)!==(input(c)<3))throw Error('CAP needs one input group');
        vs=[input(a),level(b),input(c),pick(d,['LEVEL','EDGE']),number(e,1,16)-1];
      }else if(op==='MODE'){
        if(a!=='UIO0')throw Error('Use UIO0');
        vs=[3,pick(b,['Z','OD','PP0','PP1'])];
      }else if(op==='MASK'){
        const g=pick(a,['UO','UIO']),m=number(b,1,g?1:7),v=number(c,0,7);
        if(v&~m)throw Error('Data outside mask');
        vs=[g,m,v,number(d,1,8)-1];
      }else if(op==='DELAY')vs=[number(a,1,4096)-1];
      else if(op==='LOOP'){
        vs=[number(a,2,16)-1,address(b)];
        if(vs[1]>=at)throw Error('LOOP must go backward');
      }else if(op==='CALL'||op.startsWith('J'))vs=[address(a)];
      else if(args.length)vs=[number(a,0,['BYTE','LDX','XORI','ANDI','ADDI'].includes(op)?255:7)];
      program[at]=vs.reduce((w,v,i)=>w|(v<<shift[i]),base);
    }
    return {program,src};
  }catch(e){throw Error('Line '+line+' · '+e.message)}
}
function runJob(net,fields,text,bytes,at,high){
  const {program,src}=assemble(text,fields), data=bytes.trim().split(/\s+/).map(x=>number(x,0,255));
  if(data.length>8)throw Error('The input queue holds eight bytes');
  at=number(at,1,2048);
  const lane=makeLane(net),r=lane.read;
  const s={clear:1,count:data.length,paused:1,deadline_code:127,pins:8+2*high};
  lane.edge(s,program);
  s.clear=0;s.push=1;
  for(const b of data){s.data=b;lane.edge(s,program)}
  s.push=0;s.paused=0;
  const log=[],result=[];
  for(let t=0;t<4096;t++){
    s.pins=8+2*high+(t>=at?1:0);
    const {events,attempt,pc}=lane.edge(s,program);
    log.push({t,events,attempt,pc,pins:s.pins,dout:r('dout'),enable:r('u_oe'),bit:r('u_data'),
              x:r('working_x'),rx:r('result'),tx:r('dut.tx'),staged:r('q.staged'),ready:r('q.rx_used')});
    if(events&15)break;
  }
  s.paused=s.pop=1;
  for(let i=0;i<8&&r('available');i++){result.push(r('forward_data'));lane.edge(s,program)}
  return {log,src,result};
}
function exportLane(trace,text,bytes,at,high){
  const tx=bytes.trim().split(/\s+/).map(Number);
  if(trace.result.length!==tx.length)throw Error('Run to a successful result before exporting.');
  const pins=trace.log.map(r=>r.dout|r.enable<<3|((r.enable&r.bit)<<4));
  const meta={tx,at:+at,high:+high,rx:trace.result,pins};
  return '# Atlas editor '+JSON.stringify(meta)+'\n.pinmap 0\n.lane A '+tx.length+'\n'+text.trim()+'\n'+
    [...'BCDEF'].map(lane=>'.lane '+lane+'\nHALT\n').join('');
}
