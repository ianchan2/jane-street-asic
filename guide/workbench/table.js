// SPDX-License-Identifier: Apache-2.0
// The sequencer itself comes from Yosys. The UI supplies a one-cycle memory.
function wheel(network, text, bytes) {
  const pairs=text.trim().split(/\s+/);
  if(pairs.length>64 || !pairs.every(t=>/^[01]{2}$/.test(t)))
    throw Error('Give 1 to 64 pairs such as 01 11 10 00.');
  const hex=bytes.replace(/\s/g,'');
  if(!/^[a-f0-9]{16}$/i.test(hex))throw Error('Enter exactly eight bytes, two hex digits each.');
  const table=hex.match(/../g).map(s=>parseInt(s,16));
  const program=WHEEL_WORDS;
  for(let k=0;k<8;k++)program[17+3*k]=0xc100|table[k];
  program[65]=0x0900|(pairs.length-1);
  const lane=makeLane(network),read=lane.read;
  const s={count:1,paused:1,clear:1,deadline_code:127,pins:8};
  lane.edge(s,program);s.clear=0;
  const log=[];
  function job(payload,entry){
    s.entry_pc=entry;s.data=payload;s.push=1;
    lane.edge(s,program);
    s.push=0;s.paused=0;
    for(let t=0;t<100;t++){
      const busy=entry && t>=3 && t<3+pairs.length;
      const pair=busy?pairs[t-3]:'00';
      s.pins=8+Number(pair[0])+2*Number(pair[1]);
      const old=read('dout')>>1;
      const {events}=lane.edge(s,program);
      if(events&7)throw Error('Lane fault '+(events&7));
      if(busy){
        const addr=4*old+parseInt(pair,2);
        const action=(table[addr>>1]>>(4*(addr&1)))&15;
        const dout=read('dout');
        if(dout!==(action&7))throw Error('Action did not match the circuit.');
        log.push({old,pair,addr,action,dout,rx:read('result')});
      }
      if(events&8)break;
    }
    if(!read('available')||read('failed_head'))throw Error('No successful result.');
    const answer=read('forward_data');
    s.paused=1;s.pop=1;
    lane.edge(s,program);s.pop=0;
    return answer;
  }
  for(let i=0;i<8;i++){
    if(job(i,0)!==table[i]||read('dut.private_bytes['+i+']')!==table[i])
      throw Error('Setup failed on byte '+i);
  }
  const result=job(0,64);
  if(log.length!==pairs.length||result!==log.at(-1).rx)throw Error('Incomplete job.');
  const bank=Uint8Array.from(program.flatMap(w=>[w>>8,w&255]));
  return {log,result,bank};
}
function showWheel(){
  const get=k=>document.getElementById('rt-'+k);
  const bin=(n,w)=>n.toString(2).padStart(w,'0');
  const presets=['01 11 11 10 00 11 01 00 10 11','10 11 01 00 10 11 01 00','01 00 01 11 11 10 00'];
  const fields=['pairs','bytes'];
  let last;
  function execute(){
    get('save').disabled=true;
    get('body').replaceChildren();
    try{
      last=wheel(net,get('pairs').value,get('bytes').value);
      for(const [j,row] of last.log.entries()){
        const tr=get('body').insertRow();
        tr.dataset.record=String(row.action>>3);
        const cols=[j+1,bin(row.old,2),row.pair,hex(row.addr,1),hex(row.action,1),
                    bin(row.dout,3),row.action&8?row.dout&1:'—',hex(row.rx)];
        for(const value of cols)tr.insertCell().textContent=value;
      }
      const count=last.log.filter(r=>r.action&8).length;
      get('result').textContent=last.log.length+' ticks · '+count+' captures · RX = '+hex(last.result);
      get('save').disabled=false;
    }catch(err){get('result').textContent=err.message}
  }
  get('preset').onchange=()=>{
    get('pairs').value=presets[get('preset').selectedIndex];
    get('bytes').value='B0 7C 38 F4 29 E5 A1 6D';
    execute();
  };
  get('run').onclick=execute;
  get('save').onclick=()=>{
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([last.bank],{type:'application/octet-stream'}));
    a.download='wheel-A.bin';a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  };
  for(const key of fields)get(key).oninput=()=>{
    get('save').disabled=true;get('body').replaceChildren();
    get('result').textContent='Run the edit to see its result.';
  };
  get('preset').onchange();
}
