// SPDX-License-Identifier: Apache-2.0
// Exercise the circuit and edited table shipped in the offline guide.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const book = readFileSync('Atlas.html','utf8');
const bench = book.split('<article id="bench">')[1].split('</article>')[0];
const code = bench.slice(bench.indexOf('const net='),bench.indexOf('const ui=name=>'))+
  bench.slice(bench.indexOf('function wheel('),bench.indexOf('function showWheel('));
const simulate = runInNewContext(code+'\n(s,t)=>wheel(net,s,t)');
const pins='01 11 11 10 00 11 01 00 10 11';
const bytes='B0 7C 38 F4 29 E5 A1 6D';
const original=simulate(pins,bytes);
assert.equal(original.result,240);
assert.equal(original.log.length,10);
assert.equal(original.bank.length,512);
const edited=simulate(pins, bytes.replace('B0','A0'));
assert.equal(edited.result,112);
assert.equal(original.bank.filter((b,i)=>edited.bank[i]!==b).length,1);
const field=book.match(/<input [^>]*id="rt-pairs"[^>]*>/)[0];
assert.doesNotMatch(field,/maxlength/i);
const longest=Array(16).fill('01 11 10 00').join(' ');
assert.equal(longest.length,191);
assert.equal(simulate(longest,bytes).log.length,64);
assert.throws(()=>simulate(longest+' 01',bytes),/64 pairs/);
assert.throws(()=>simulate('11 111',bytes));
assert.throws(()=>simulate('11','0'));
if (process.argv[2]) require('node:fs').writeFileSync(process.argv[2],original.bank,{flag:'wx'});
console.log('Wheel circuit and single-byte edit passed');
