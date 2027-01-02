# SPDX-License-Identifier: Apache-2.0
"""Embed verified local sources and the lane A instruction encoding table."""
from pathlib import Path
import json
import sys
import hashlib

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import atlas_asm
from atlas_react import compile_react


def body():
    network=(HERE/'logic.json').read_text()
    for name,value in json.loads(network)['source'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=value:
            raise ValueError('Refresh the lane circuit after editing '+name)
    fields={k:v for k,v in atlas_asm.FIELDS.items() if k not in atlas_asm.ARMED}
    code='const net='+network+';\nconst opcodes='+json.dumps(fields)+';\n'
    code+='\n'.join((HERE/n).read_text() for n in ['core.js','program.js','panel.js'])
    bank=compile_react(lambda s,a,b:(0,False),1,capture_reply=True)
    code+='\n'+(HERE/'table.js').read_text().replace('WHEEL_WORDS',json.dumps(bank.words))+'\nshowWheel();'
    return (HERE/'panel.html.in').read_text().replace('LANE_SCRIPT',code)
