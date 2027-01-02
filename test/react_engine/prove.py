# SPDX-License-Identifier: Apache-2.0
"""Prove one lane-A REACT transition, then require reset-based counterexamples."""
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path('test/formal').resolve()))
from run import execute, point, require, show, variants, SUCCESS, FAILURE, WITNESS

# Insert observations only. Do not use the DUT's decode, index, action,
# react_step, wait_more, execute, stop or advance to predict the next state.
MONITOR = r"""
wire [15:0] r_limit = (16'd1 + deadline_code) * 8;
wire r_limit_on = deadline_code != 127;
(* keep *) wire r_pre = busy && valid && !overflow && !clear && !park_state
    && issue_word >= 16'h0800 && issue_word <= 16'h0fff
    && (polling ? timer >= 1 && timer <= issue_word[7:0] : timer == 0)
    && (!r_limit_on || age <= r_limit)
    && deadline_due == (r_limit_on && age == r_limit);

// Flatten all sixteen nibbles in address order and select by bit offset.
wire [63:0] r_bits = {private_bytes[7],private_bytes[6],private_bytes[5],private_bytes[4],
                      private_bytes[3],private_bytes[2],private_bytes[1],private_bytes[0]};
wire [1:0] r_mode = issue_word[10:9];
wire [3:0] r_addr = r_mode == 0 ? 4*(dout >> 1) + 2*pins[0] + pins[1] :
                    r_mode == 3 ? 8*dout[1] + 4*pins[3] + 2*pins[0] + pins[1] :
                                  2*dout + pins[1];
wire [3:0] r_entry = r_bits >> (4*r_addr);
wire [2:0] r_error = age == 65535 ? 3 : (r_limit_on && age == r_limit) ? 5 : 0;
wire r_run = r_error == 0;
wire r_act = r_run && (r_mode != 1 || {prev_pins[0],pins[0]} == 2'b01);
wire r_append = issue_word[8] ? r_entry[0] : pins[1];
wire [8:0] r_ticks = polling ? timer : 9'd1 + issue_word[7:0];
wire r_finish = r_run && r_ticks == 1;
wire r_read = r_finish && pc < 254;
wire [15:0] r_successor = pending ? instruction : saved;
wire [141:0] r_data = {r_bits,u_data,x,tx,payload,bytes_left,stamp,called,looping,repeats,
                       return_pc,loop_begin,loop_end};

reg [$bits(r_data)-1:0] r_hold;
reg [2:0] r_dout;
reg [7:0] r_rx;
reg [11:0] r_drive;
reg [15:0] r_word, r_age, r_saved;
reg [13:0] r_timer;
reg [8:0] r_pc;
reg r_poll, r_due, r_busy, r_pending, r_events;
always @(posedge clk) begin
    r_events <= !stage && !done && fault == r_error && read_next == r_read
                && (!r_read || next_row == pc + 2);
    r_hold <= r_data;
    r_dout <= !r_run ? 1 : r_act ? r_entry[2:0] : dout;
    r_rx <= r_act && r_entry[3] ? 2*rx + r_append : rx;
    r_drive <= !r_run ? 0 : {u_oe,od,pp};
    r_age <= age + r_run;
    r_due <= r_limit_on && age + 1 == r_limit;
    r_busy <= r_run;
    r_timer <= !r_run ? timer : r_ticks - 1;
    r_poll <= !r_run ? polling : r_ticks > 1;
    r_pc <= pc + r_finish;
    r_pending <= r_read;
    r_word <= !r_run ? 0 : !r_finish ? issue_word : pc == 255 ? 0 : r_successor;
    r_saved <= r_run && !r_finish && pending ? instruction : saved;
end
(* keep *) wire r_ok = r_events && r_data == r_hold && dout == r_dout && rx == r_rx
    && result == r_rx && working_x == x && {u_oe,od,pp} == r_drive
    && busy == r_busy && valid == r_busy
    && age == r_age && deadline_due == r_due && timer == r_timer && polling == r_poll
    && {overflow,pc} == r_pc && issue_word == r_word && pending == r_pending && saved == r_saved;
"""

# The tick is the sampled edge on which the fault must be observable.
EDITS = [
    (8, 'row', 'private_bytes[index[3:1]]', "private_bytes[index[3:1] ^ 3'd1]"),
    (8, 'capture', 'flag ? action[0] : pins[1]', 'pins[1]'),
    (9, 'level', 'pins[0] && !prev_pins[0]', 'pins[0]'),
    (10, 'late', 'polling ? timer != 1 : |imm', 'polling ? timer != 0 : |imm'),
    (12, 'uio', 'dout[1],pins[3],pins[0]', "dout[1],1'b0,pins[0]"),
    (15, 'deadline', 'else if (deadline_due) fault = 5;', 'else if (deadline_due && !react) fault = 5;'),
]


def trace(tick):
    # Clear, store 0D in byte 1, then run modes 1, 0, 3, 2 from PC 64.
    # Values below are SRAM responses, one cycle after each request.
    words = {3: 0xc10d, 4: 0xc711, 7: 0x0b02, 8: 0x0800, 11: 0x0e00, 12: 0x0c02}
    seq = ['-set count 1 -set seed_x 0 -set port_live 0 -set deadline_code 0']
    prev = 0
    for t in range(1, tick + 2):
        pins = 9 if t == 12 else int(t >= 8)
        seq.append(point(t, clear=int(t == 1), park_state=int(t == 1), start=int(t in (2, 6)),
                         entry_pc=0 if t < 6 else 64, instruction=words.get(t, 0),
                         pins=pins, prev_pins=prev))
        prev = pins
    # Demand a valid REACT step throughout, with no earlier divergence.
    seq += [point(5, done=1), point(8, r_bits=0x0d00)]
    issued = [0x0b02]*3 + [0x0800, 0x0e00] + [0x0c02]*3
    seq += [point(t, r_pre=1, issue_word=issued[t-8]) for t in range(8, tick + 1)]
    seq += [point(t, r_ok=1) for t in range(9, tick + 1)]
    return f'-seq {tick+1} ' + ' '.join(seq)


def main(verbose):
    rtl = Path('src/engine.v').read_bytes()
    print('engine.v SHA-256', sha256(rtl).hexdigest())
    engine = rtl.decode()
    require(engine.count('endmodule') == 1, 'monitor insertion point')
    deps = Path('src/word_legal.v').read_text() + Path('src/codec.v').read_text()
    params = dict(variants('engine'))['engine-A']
    sat = (f'read_verilog -sv dut.sv\nchparam {params} proto_engine\n'
           'hierarchy -check -top proto_engine\nproc\nflatten\nopt\nmemory\nopt_clean\n'
           'check -assert\nsat -timeout 15 ')
    view = show('issue_word pins prev_pins dout r_dout rx r_rx timer r_timer pc r_pc age fault r_ok')

    def run(label, body, command, expected):
        design = deps + body.replace('endmodule', MONITOR + '\nendmodule')
        execute(('react/' + label, design, sat + command + ' ' + view, expected), verbose)

    run('step', engine, '-seq 2 -set-at 1 r_pre 1 -prove r_ok 1 -prove-skip 1 -verify', SUCCESS)
    targets = [point(9, dout=5, result=1), point(15, fault=5), point(16, r_ok=1, busy=0, result=1)]
    run('from-clear', engine, trace(15) + ' ' + ' '.join(targets), WITNESS)
    for tick, label, old, new in EDITS:
        require(engine.count(old) == 1, 'mutation site ' + label)
        cmd = trace(tick) + f' -prove r_ok 1 -prove-skip {tick} -falsify'
        run(label, engine.replace(old, new), cmd, FAILURE)


if __name__ == '__main__':
    if sys.argv[1:] not in ([], ['--verbose']):
        raise SystemExit('Usage: python3 -IB test/react_engine/prove.py [--verbose]')
    main('--verbose' in sys.argv)
