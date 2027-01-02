// SPDX-License-Identifier: Apache-2.0
// Compare the engine ports to an instruction-level model, one tick at a time.
// The model schedules every word and supplies no fetch addresses to the DUT.
`timescale 1ns/1ps
`default_nettype none

module lane_test #(parameter integer LANE = 0) (output reg finished);
    localparam [2:0] IDLE = LANE == 5 ? 0 : 1;
    reg clk = 0, clear = 1, park = 1, start = 0;
    reg [3:0] count = 1;
    reg [6:0] limit = 127, pins = 0, prev = 0;
    reg [15:0] mem [0:255];
    reg [15:0] instruction;
    wire [15:0] issued;
    wire [7:0] addr, pc, result, x;
    wire [3:0] drive, oe;
    wire [2:0] dout, fault;
    wire busy, stage, done, read_next;

    // Same physical configurations as project.v. Inputs are already synchronized.
    proto_engine #(
        .IN_MASK(LANE == 0 ? 3 : LANE < 4 ? 1 : 0),
        .OUT_MASK(LANE == 0 ? 7 : LANE < 5 ? 1 : 0),
        .U_MASK(LANE == 2 || LANE == 5 ? 3 : 1), .IDLE(IDLE)
    ) dut (
        .clk(clk), .clear(clear), .park_state(park), .start(start), .count(count),
        .tx_head(8'ha5), .seed_x(8'h00), .working_x(x), .deadline_code(limit),
        .cfg(9'd0), .cfg_valid(1'b0), .entry_pc(8'd0), .pc(pc), .next_row(addr),
        .read_next(read_next), .instruction(instruction), .issue_word(issued),
        .port_live(1'b0), .slot_value(8'h00), .pins(pins), .prev_pins(prev),
        .dout(dout), .u_data(drive), .u_oe(oe), .busy(busy), .stage(stage),
        .done(done), .fault(fault), .result(result)
    );

    // If a read is skipped, the engine must have saved any required successor.
    always @(posedge clk) begin
        instruction <= read_next ? mem[addr] : 16'hxxxx;
        prev <= pins;
    end

    integer tick, at, job = 0;
    reg [2:0] state;
    reg [7:0] rx, expected_x;
    reg [3:0] expected_oe;
    reg [3:0] rules [0:15];
    reg [255:0] covered = 0;
    integer accepted = 0, held = 0;

    task clock_once;
        begin
            #1 clk = 1;
            #1 clk = 0;
            tick = tick + 1;
        end
    endtask

    // stage, done and fault are pre-edge pulses. Check the resulting state
    // immediately after the same edge, before the next instruction acts.
    task pulse(input [4:0] expected);
        begin
            #1;
            if ({busy,stage,done,fault} !== {1'b1,expected})
                $fatal(1, "lane %0d job %0d tick %0d pc %0d word %h busy/stage/done/fault %b expected %b",
                       LANE, job, tick, at, issued, {busy,stage,done,fault}, {1'b1,expected});
            clock_once;
        end
    endtask

    task compare_state;
        begin
            if ({busy,dout,result,x,oe,drive} !== {1'b1,state,rx,expected_x,expected_oe,4'd0})
                $fatal(1, "lane %0d job %0d tick %0d busy/dout/rx/x/oe/data %b %h %h %h %h %h expected 1 %h %h %h %h 0",
                       LANE, job, tick-1, busy, dout, result, x, oe, drive, state, rx, expected_x, expected_oe);
        end
    endtask

    task compare_word;
        begin
            if ({pc,issued} !== {at[7:0],mem[at]})
                $fatal(1, "lane %0d job %0d tick %0d pc:word %h:%h expected %h:%h",
                       LANE, job, tick, pc, issued, at[7:0], mem[at]);
        end
    endtask

    task launch(input [3:0] n, input [6:0] deadline);
        begin
            job = job + 1;
            tick = 0;
            at = 0;
            state = IDLE;
            rx = 0;
            expected_x = 0;
            expected_oe = 0;
            count = n;
            limit = deadline;
            start = 1;
            clock_once;
            start = 0;
            compare_state;
            pulse(0);   // fill at START+1
            compare_state;
            compare_word;
        end
    endtask

    task finish_job(input [2:0] code);
        begin
            if (at < 256) compare_word;
            pulse(code == 0 ? 5'd8 : {2'b0,code});
            if ({busy,stage,done,fault,dout,oe,drive,result,x} !==
                {6'd0,IDLE,8'd0,rx,expected_x})
                $fatal(1, "lane %0d job %0d bad state after stop at tick %0d, rx %h expected %h",
                       LANE, job, tick-1, result, rx);
        end
    endtask

    task abort_job(input scrub);
        integer k;
        begin
            clear = 1;
            park = scrub;
            pulse(0);
            clear = 0;
            park = 0;
            if ({busy,dout,oe,drive,result,x} !== {1'b0,IDLE,24'd0})
                $fatal(1, "job %0d bad abort state", job);
            if (scrub)
                for (k = 0; k < 16; k = k+1) rules[k] = 0;
        end
    endtask

    // Only the single-cycle nonterminals used by these programs.
    task single;
        begin
            compare_word;
            case (mem[at][15:8])
                8'hc1: expected_x = mem[at][7:0];  // LDX
                8'hc7: expected_x = {rules[2*mem[at][2:0]+1],rules[2*mem[at][2:0]]};
                8'h16: expected_oe = 1;            // PIN 3 LOW, open drain
                8'hc0: rx = 0;                    // NEXT
                default: $fatal(1, "unknown single-cycle stimulus");
            endcase
            pulse(mem[at] == 16'hc001 ? 16 : 0);
            compare_state;
            at = at + 1;
        end
    endtask

    // Program through eight ordinary two-word jobs. Keep the reference table
    // unpacked as sixteen actions, independent of the RTL byte select.
    task program_rules(input [63:0] actions);
        integer k;
        begin
            for (k = 0; k < 8; k = k+1) begin
                mem[0] = 16'hc100 | actions[8*k +: 8];
                mem[1] = 16'hc710 + k;
                launch(1,127);
                single;
                finish_job(0);
                rules[k*2] = actions[8*k +: 4];
                rules[k*2+1] = actions[8*k+4 +: 4];
            end
        end
    endtask

    task read_back;
        integer k;
        begin
            for (k = 0; k < 8; k = k+1) mem[k] = 16'hc700 + k;
            mem[8] = 0;
            launch(1,127);
            repeat (8) single;
            finish_job(0);
        end
    endtask

    // One clock of the specification. Address arithmetic uses the old
    // dedicated outputs. A captured reply comes from the new outputs.
    task sample(input [6:0] levels);
        integer mode, key;
        reg reply;
        reg [3:0] action;
        begin
            compare_word;
            pins = levels;
            mode = mem[at][10:9];
            reply = mem[at][8];
            if (mode == 1 && (prev[0] || !pins[0])) begin
                held = held + 1;
            end else begin
                case (mode)
                    0: key = 4*(state/2) + 2*pins[0] + pins[1];
                    3: key = 8*state[1] + 4*pins[3] + 2*pins[0] + pins[1];
                    default: key = 2*state + pins[1];
                endcase
                action = rules[key];
                state = action[2:0];
                if (action[3]) rx = 2*rx + (reply ? state[0] : pins[1]);
                covered[64*mode + 32*reply + 2*key + action[3]] = 1;
                accepted = accepted + 1;
            end
            pulse(0);
            compare_state;
        end
    endtask

    // Fixed xorshift32 sequence, including unused input bits.
    reg [31:0] rng = 32'h95d04e61;
    task randomize_bits;
        begin
            rng = rng ^ (rng << 13);
            rng = rng ^ (rng >> 17);
            rng = rng ^ (rng << 5);
        end
    endtask

    integer i, j, group_idx, words, sweep_ticks;
    reg [63:0] actions;
    initial begin
        finished = 0;
        for (i = 0; i < 256; i = i+1) mem[i] = 16'hffff;
        clock_once;
        clear = 0;
        park = 0;

        // HALT still requires the last byte. Other encodings below 0800
        // remain illegal, even on A with one byte left.
        mem[0] = 0;
        launch(1,127);
        finish_job(0);
        launch(2,127);
        finish_job(4);
        for (i = 1; i < 2048; i = i+1) begin
            mem[0] = i;
            launch(1,127);
            finish_job(4);
        end

        if (LANE != 0) begin
            for (i = 2048; i < 4096; i = i+1) begin
                mem[0] = i;
                launch(1,127);
                finish_job(4);
            end
        end else begin
            // No event on a stale high, low or falling edge. A rise on
            // either side of a word boundary is eligible, including tick 1.
            program_rules(64'hfedcba98_89abcdef);
            pins = 1;
            mem[0] = 16'h0a03;
            mem[1] = 16'h0b00;
            mem[2] = 16'h0a01;
            mem[3] = 0;
            launch(1,127);
            sample(3); sample(0); sample(3); sample(0);
            at = 1;
            sample(1);
            at = 2;
            sample(3); sample(0);
            at = 3;
            // Addresses 3 then 8 give actions C then 8. The first
            // captures UI4=1 and the second captures the reply bit 0.
            if ({state,rx} !== {3'd0,8'h02}) $fatal(1, "bad edge example in model");
            finish_job(0);

            // All 2,048 encodings once each, in 64-word runs. Each word
            // starts immediately after the previous word's last sample.
            // Every run includes REACT before and after NEXT in a two-byte job.
            covered = 0;
            words = 0;
            sweep_ticks = 0;
            for (group_idx = 0; group_idx < 32; group_idx = group_idx+1) begin
                randomize_bits;
                actions[31:0] = rng;
                randomize_bits;
                actions[63:32] = rng;
                program_rules(actions);
                mem[0] = 16'hc15a;
                mem[1] = 16'h1600;
                for (i = 0; i < 64; i = i+1)
                    mem[2+i+(i>=32)] = 16'h0800 + 32*i + group_idx;
                mem[34] = 16'hc001;
                mem[67] = 0;
                launch(2,127);
                single;
                single;
                while (at < 67) begin
                    if (at == 34) single;
                    else begin
                        for (j = 0; j <= mem[at][7:0]; j = j+1) begin
                            randomize_bits;
                            sample(rng[6:0]);
                            sweep_ticks = sweep_ticks + 1;
                        end
                        words = words + 1;
                        at = at + 1;
                    end
                end
                finish_job(0);
            end
            if (words != 2048 || sweep_ticks != 263168 || covered !== {256{1'b1}})
                $fatal(1, "incomplete sweep %0d words %0d ticks, coverage %h", words, sweep_ticks, covered);
            $display("A sweep: %0d words, %0d ticks, all 256 mode/reply/address/enable combinations",
                     words, sweep_ticks);

            // All actions capture. Make a forbidden extra shift observable
            // by changing UI4 on the offending clock.
            program_rules(64'hbbbbbbbb_bbbbbbbb);
            mem[1] = 0;
            for (i = 6; i <= 8; i = i+1) begin
                mem[0] = 16'h0800 + i-1;
                launch(1,0);  // D = 8, first issue at 2
                repeat (i == 8 ? 7 : i) sample(0);
                if (i != 8) at = 1;
                pins = 2;
                finish_job(i == 6 ? 0 : 5); // HALT at 8, HALT at 9, REACT at 9
            end

            // WAIT succeeds on poll 64. Its edge is stale for the next
            // REACT. The following WAIT must have its own full budget,
            // and a match on poll 65 must lose to timeout.
            mem[0] = 16'h5100;
            mem[1] = 16'h0a02;
            mem[2] = 16'h5100;
            pins = 0;
            launch(1,127);
            repeat (63) begin compare_word; pulse(0); compare_state; end
            pins = 1;
            compare_word;
            pulse(0);
            compare_state;
            at = 1;
            sample(3); sample(0); sample(3);
            at = 2;
            pins = 0;
            repeat (64) begin compare_word; pulse(0); compare_state; end
            pins = 1;
            finish_job(1);

            // Local abort during execution retains every byte. A global
            // park also clears the table. Verify through PLOAD on a new job.
            program_rules(64'hfedcba98_89abcdef);
            for (i = 0; i < 2; i = i+1) begin
                mem[0] = 16'h08ff;
                launch(1,127);
                repeat (5) sample(2);
                abort_job(i[0]);
                read_back;
                mem[0] = 16'h0800;
                mem[1] = 0;
                launch(1,127);
                sample(2);
                at = 1;
                finish_job(0);
            end

            // Word 255 must complete all its samples before overflow.
            program_rules(64'hbbbbbbbb_bbbbbbbb);
            for (i = 0; i < 255; i = i+1) mem[i] = 16'h0800;
            mem[255] = 16'h0801;
            launch(1,127);
            for (at = 0; at < 255; at = at+1) sample(0);
            sample(0);
            sample(2);
            at = 256;
            finish_job(4);

            // Last word starts at 65,282. Its 255th and last tick would
            // land on the watchdog, which must suppress capture and fault.
            for (i = 0; i < 255; i = i+1) mem[i] = 16'h08ff;
            mem[255] = 16'h08fe;
            launch(1,127);
            for (at = 0; at < 255; at = at+1) repeat (256) sample(0);
            repeat (254) sample(0);
            if (tick != 65536) $fatal(1, "wrong watchdog stimulus");
            pins = 2;
            finish_job(3);
            $display("A total: %0d transitions, %0d held samples", accepted, held);
        end
        finished = 1;
    end
endmodule

module react_test;
    wire [5:0] finished;
    genvar n;
    generate for (n = 0; n < 6; n = n+1) begin : lanes
        lane_test #(.LANE(n)) bench (.finished(finished[n]));
    end endgenerate
    initial begin
        wait (&finished);
        $display("PASS REACT engine A-F");
        $finish(0);
    end
endmodule
`default_nettype wire
