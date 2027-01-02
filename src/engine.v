// SPDX-License-Identifier: Apache-2.0
// One lane, one pre-reserved job. The queue owns admission and publication.
// SRAM outputs are registered before decode. Input synchronizers and their
// history belong to the top level and keep running between jobs.
`default_nettype none
module proto_engine #(
    parameter [2:0] IN_MASK = 3'b011, OUT_MASK = 3'b111, IDLE = 3'b001,
    parameter [3:0] U_MASK = 4'hf
) (
    input  wire        clk, clear, park_state, start,
    input  wire [3:0]  count,
    input  wire [7:0]  tx_head, seed_x,
    output wire [7:0]  working_x,
    input  wire [6:0]  deadline_code,
    input  wire [8:0]  cfg,
    input  wire        cfg_valid,
    input  wire [7:0]  entry_pc,
    output reg  [7:0]  pc,
    output wire [7:0]  next_row,
    output wire        read_next,
    input  wire [15:0] instruction,
    output reg  [15:0] issue_word,
    input  wire        port_live,
    input  wire [7:0]  slot_value,
    input  wire [6:0]  pins, prev_pins,
    output reg  [2:0]  dout,
    output reg  [3:0]  u_data, u_oe,
    output reg         busy,
    output wire        stage, done,
    output reg  [2:0]  fault,
    output wire [7:0]  result
);
    localparam [3:0] HALT=0, PIN=1, SEND=2, TAKE=3, TEST=4, WAIT_PIN=5,
                     DELAY=6, BYTE_TX=7, LOOP=8, CALL=9, RET=10, BRANCH=11,
                     REG_OP=12, MODE=13, MASK=14, CAP=15;
    localparam [7:0] READABLE = {1'b0,U_MASK,IN_MASK};
    localparam [6:0] WRITABLE = {U_MASK,OUT_MASK};

    wire [3:0] op = issue_word[15:12];
    wire [3:0] sub = issue_word[11:8];
    wire [2:0] pin = issue_word[11:9];
    wire       flag = issue_word[8];
    wire [7:0] imm = issue_word[7:0];
    wire [7:0] target = imm;
    wire [2:0] source = issue_word[7:5];
    wire load_slot = port_live && (issue_word[15:2] == 14'h3140 || issue_word == 16'hc530);
    wire private_store = issue_word[15:4] == 12'hc71 && !issue_word[3];
    wire terminal = private_store || (port_live && (issue_word[15:2] == 14'h3144 ||
                    issue_word[15:2] == 14'h3148 || issue_word == 16'hc531));
    wire core_legal;
    // A alone has two dedicated inputs and three outputs. REACT uses an
    // otherwise illegal HALT encoding and never drives a bidirectional pin.
    localparam CAN_REACT = IN_MASK == 3'b011 && OUT_MASK == 3'b111 && U_MASK[0];
    wire react = CAN_REACT && issue_word[15:11] == 5'b00001;
    wire legal = core_legal || load_slot || terminal || react;
    word_legal check_word (.word(issue_word), .legal(core_legal));

    reg [7:0] payload, tx, rx, x;
    reg [3:0] bytes_left;
    wire last = bytes_left == 1;
    wire next_byte = issue_word == 16'hc001;
    wire dlyreg = issue_word == 16'hc0d0;
    assign result = rx;
    assign working_x = x;

    // The current word stays at PC while polling. For timed actions, advance
    // PC immediately but inhibit issue for duration-1 edges. A missed poll
    // loads 64*n-1, so timer==0 on the first forbidden polling edge.
    reg [15:0] age;
    reg [13:0] timer;
    reg polling;
    reg valid;
    wire issue = valid && (polling || timer == 0);
    wire [7:0] levels = {1'b0,pins};
    wire [7:0] history = {1'b0,prev_pins};
    wire matched = levels[pin] == flag;
    wire stale_edge = op == CAP && issue_word[4] && history[pin] == levels[pin];
    // REACT consumes imm+1 ticks including its first and last. A run of
    // adjacent words needs no fetch bubbles. Timer never polls at zero.
    wire repeat_react = react && (polling ? timer != 1 : |imm);
    wire wait_more = repeat_react ||
                     ((op == WAIT_PIN || op == CAP) && (!matched || stale_edge));
    reg [13:0] hold_ticks;
    always @* begin
        case (op)
            PIN, SEND, TAKE, TEST: hold_ticks = {6'b0,imm};
            DELAY: hold_ticks = {2'b0,issue_word[11:0]};
            REG_OP: hold_ticks = dlyreg ? {5'b0,cfg} : 14'b0;
            MASK:  hold_ticks = {11'b0,issue_word[2:0]};
            default: hold_ticks = 0;
        endcase
    end

    // Scalar writes and MASK go through the same ownership and mode checks.
    // In open drain a logical one releases the line. In push-pull, the first
    // driven bit must match the preset, so enabling cannot also change data.
    reg [3:0] od, pp;
    wire [1:0] mode = issue_word[8:7]; // Z, OD, PP0, PP1
    wire [6:0] one_pin = 7'b1 << pin;
    wire [3:0] mode_bit = one_pin[6:3];
    wire send_bit = flag ? tx[0] : tx[7];
    wire [6:0] write_mask = op != MASK ? one_pin :
                            issue_word[11] ? {issue_word[10:7],3'b0} :
                                              {3'b0,issue_word[10:7]};
    wire [6:0] write_bits = op != MASK ? {7{op == SEND ? send_bit : flag}} :
                            issue_word[11] ? {issue_word[6:3],3'b0} :
                                              {3'b0,issue_word[6:3]};
    wire [3:0] u_write = write_mask[6:3];
    wire [3:0] u_bits = write_bits[6:3];
    wire [3:0] safe_u = od | (pp & (u_oe | ~(u_data ^ u_bits)));

    reg called, looping, overflow;
    reg [7:0] return_pc, loop_begin, loop_end;
    reg [3:0] repeats;
    reg branch_taken;
    always @* begin
        case (sub)
            0: branch_taken = rx[0];
            1: branch_taken = 1;
            2: branch_taken = last;
            3: branch_taken = rx == 0;
            4: branch_taken = x == 0;
            default: branch_taken = 0;
        endcase
    end

    // State-dependent restrictions supplement the encoding table. No partial
    // MASK writes, NEXT pulses or HALT successes survive an illegal operation.
    reg invalid;
    always @* begin
        case (op)
            HALT: invalid = !last && !react;
            PIN, SEND, MASK: invalid = |(write_mask & ~WRITABLE) ||
                                      |(u_write & ~safe_u);
            TAKE, TEST, WAIT_PIN: invalid = !READABLE[pin];
            CAP: invalid = !READABLE[pin] || !READABLE[source];
            MODE: invalid = |(mode_bit & ~U_MASK) ||
                            (mode != 0 && |(mode_bit & u_oe));
            LOOP: invalid = target >= pc || (looping && loop_end != pc);
            CALL: invalid = called || pc == 255;
            RET: invalid = !called;
            REG_OP: invalid = (next_byte && last) || (dlyreg && !cfg_valid) || (terminal && !last);
            default: invalid = 0;
        endcase
    end

    // Tick D sees age D-1. Register the match to block all effects on
    // tick D+1, including a late successful terminal or a held instruction.
    // The code is stable from before launch until the lane has drained.
    reg deadline_due;
    always @(posedge clk) begin
        if (clear || !busy) deadline_due <= 0;
        else deadline_due <= !(&deadline_code) &&
                             age[9:0] == {deadline_code,3'b111};
    end

    // These are pre-edge events. At t=1 age is zero. The watchdog at 65536
    // overrides even a matching input, a held instruction, or a final HALT.
    always @* begin
        fault = 0;
        if (busy && !clear) begin
            if (&age) fault = 3;
            else if (deadline_due) fault = 5;
            else if (polling && timer == 0) fault = 1;
            else if (issue && (overflow || !legal || invalid)) fault = 4;
            else if (issue && op == TEST && !matched) fault = 2;
        end
    end
    wire execute = busy && !clear && issue && fault == 0 && !wait_more;
    assign stage = execute && next_byte;
    assign done = execute && ((op == HALT && !react) || terminal);
    wire stop = done || fault != 0;
    wire launch = !busy && start;

    // Only a successful PSTORE retires a write. A listener abort clears
    // the engine but leaves all previously committed bytes intact.
    reg [7:0] private_bytes [0:7];
    integer slot;
    always @(posedge clk) begin
        if (park_state) begin
            for (slot = 0; slot < 8; slot = slot + 1)
                private_bytes[slot] <= 0;
        end else if (done && private_store) private_bytes[imm[2:0]] <= x;
    end

    // One state transition per eligible clock, using the existing private
    // bytes as sixteen nibbles. An action selects all three next outputs
    // and can append either the sampled bit or its reply to the result.
    reg [3:0] index;
    always @* begin
        case (issue_word[10:9])
            0: index = {dout[2:1],pins[0],pins[1]};
            3: index = {dout[1],pins[3],pins[0],pins[1]};
            default: index = {dout,pins[1]};
        endcase
    end
    wire [7:0] row = private_bytes[index[3:1]];
    wire [3:0] action = index[0] ? row[7:4] : row[3:0];
    wire react_step = react && issue && busy &&
                      (issue_word[10:9] != 1 || (pins[0] && !prev_pins[0]));

    // At issue tick t, age is t-1. STAMP immediately after a successful
    // CAP or WAIT records the tick of the sample that ended the poll.
    reg [15:0] stamp;
    always @(posedge clk) begin
        if (clear || launch) stamp <= 0;
        else if (execute && issue_word == 16'hc720) stamp <= age;
    end
    wire again = op == LOOP && (!looping || repeats != 0);
    wire jump = again || op == CALL || (op == BRANCH && branch_taken);
    // At launch SRAM reads the entry word. One cycle later issue_word
    // captures it and SRAM reads its successor. Sequential issue consumes
    // that successor every tick. A redirect kills the speculative word,
    // reads the target immediately, and inserts one refill cycle.
    wire redirect = valid && (jump || op == RET);
    wire advance = busy && !stop && (!valid || execute);
    wire [8:0] sequential = {1'b0,pc} + (valid ? 9'd2 : 9'd1);
    assign next_row = launch ? entry_pc : redirect ?
                      (op == RET ? return_pc : target) : sequential[7:0];
    assign read_next = !clear && (launch || (advance && (redirect || !sequential[8])));

    // A held instruction has one outstanding successor. Save it exactly
    // once. DOUT need not remain valid when the SRAM has not been read.
    reg pending;
    reg [15:0] saved;
    always @(posedge clk) begin
        pending <= read_next;
        if (clear || launch || stop) begin
            valid <= 0;
            issue_word <= 0;
        end else if (advance) begin
            valid <= !redirect;
            if (redirect || (valid && pc == 8'hff)) issue_word <= 0;
            else issue_word <= pending ? instruction : saved;
        end else if (pending) saved <= instruction;
    end

    wire [7:0] crc_byte;
    wire [1:0] symbols;
    wire pair;
    proto_codec codec (
        .clk(clk), .clear(clear || launch),
        .step(execute && issue_word[15:8] == 8'hc6),
        .cmd(imm[5:0]), .x(x), .crc_byte(crc_byte),
        .symbols(symbols), .pair(pair)
    );

    always @(posedge clk) begin
        if (clear || launch) begin
            busy <= !clear;
            pc <= clear ? 8'b0 : entry_pc;
            overflow <= 0;
            age <= 0;
            timer <= 0;
            polling <= 0;
            called <= 0;
            looping <= 0;
            return_pc <= 0;
            loop_begin <= 0;
            loop_end <= 0;
            repeats <= 0;
            bytes_left <= clear ? 4'b0 : count;
            payload <= clear ? 8'b0 : tx_head;
            tx <= 0;
            rx <= 0;
            x <= clear ? 8'b0 : seed_x;
        end else if (stop) begin
            busy <= 0;
        end else if (busy) begin
            age <= age + 1'b1;
            if (react_step && action[3])
                rx <= {rx[6:0],flag ? action[0] : pins[1]};
            if (!issue) begin
                if (valid) timer <= timer - 1'b1;
            end else if (wait_more) begin
                polling <= 1;
                timer <= polling ? timer - 1'b1 :
                         react ? {6'b0,imm} :
                         op == CAP ? {4'b0,imm[3:0],6'h3f} : {imm,6'h3f};
            end else begin
                polling <= 0;
                timer <= hold_ticks;
                // Falling through word 255 faults on the next issue, after
                // the current word's side effects and any requested hold.
                {overflow,pc} <= {1'b0,pc} + 1'b1;
                case (op)
                    SEND: tx <= flag ? {1'b0,tx[7:1]} : {tx[6:0],1'b0};
                    TAKE: rx <= flag ? {levels[pin],rx[7:1]} : {rx[6:0],levels[pin]};
                    CAP: rx <= {rx[6:0],levels[source]};
                    BYTE_TX: tx <= imm;
                    LOOP: begin
                        if (!looping || repeats != 0) begin
                            looping <= 1;
                            loop_begin <= target;
                            loop_end <= pc;
                            repeats <= (looping ? repeats : sub) - 1'b1;
                            {overflow,pc} <= {1'b0,target};
                        end else looping <= 0;
                    end
                    CALL: begin
                        called <= 1;
                        return_pc <= pc + 1'b1;
                        {overflow,pc} <= {1'b0,target};
                    end
                    RET: begin
                        called <= 0;
                        {overflow,pc} <= {1'b0,return_pc};
                    end
                    BRANCH: if (branch_taken) begin
                        {overflow,pc} <= {1'b0,target};
                        if (target < loop_begin || target > loop_end) looping <= 0;
                    end
                    REG_OP: case (sub)
                        0: case (imm)
                            8'h00: tx <= payload;
                            8'h01: begin
                                rx <= 0;
                                bytes_left <= bytes_left - 1'b1;
                                payload <= tx_head;
                            end
                            8'h10: tx <= rx;
                            8'h11: tx <= x;
                            8'h12: x <= rx;
                            8'h13: rx <= x;
                            8'h14: x <= x ^ rx;
                            8'h15: x <= payload;
                            default: ;
                        endcase
                        1: x <= imm;
                        2: x <= x ^ imm;
                        3: x <= x & imm;
                        4: x <= x + imm;
                        5: x <= slot_value;
                        6: begin
                            if (imm == 8'h03 || imm == 8'h04) x <= crc_byte;
                            if (imm[5]) begin
                                tx <= {symbols,6'b0};
                                rx <= {7'b0,pair};
                            end
                        end
                        7: begin
                            if (imm[7:3] == 0) x <= private_bytes[imm[2:0]];
                            if (imm == 8'h21) x <= stamp[7:0];
                            if (imm == 8'h22) x <= stamp[15:8];
                        end
                        default: ;
                    endcase
                    default: ;
                endcase
            end
        end
    end

    // A local park preserves data through release. Global clear scrubs even
    // a parked lane. Each job starts afresh with all owned U pins released.
    always @(posedge clk) begin
        if (clear || launch || stop) begin
            dout <= IDLE;
            u_oe <= 0;
            od <= !clear && launch ? U_MASK : 4'b0;
            pp <= 0;
            if (clear || launch) u_data <= 0;
        end else if (react_step) begin
            dout <= action[2:0];
        end else if (execute) begin
            case (op)
                MODE: begin
                    u_oe <= u_oe & ~mode_bit;
                    od <= (od & ~mode_bit) | (mode == 1 ? mode_bit : 4'b0);
                    pp <= (pp & ~mode_bit) | (mode[1] ? mode_bit : 4'b0);
                    if (mode != 0)
                        u_data <= (u_data & ~mode_bit) | (mode == 3 ? mode_bit : 4'b0);
                end
                PIN, SEND, MASK: begin
                    dout <= (dout & ~write_mask[2:0]) | (write_bits[2:0] & write_mask[2:0]);
                    u_oe <= (u_oe & ~u_write) | ((pp | ~u_bits) & u_write);
                    u_data <= (u_data & ~u_write) | (pp & u_bits & u_write);
                end
                default: ;
            endcase
        end
    end
`ifdef FORMAL
    // Induction needs the reachable relation between the drive mode and
    // the data latch. A released PP1 preset can retain high data in Z.
    reg checked_edge = 0;
    always @(posedge clk) begin
        checked_edge <= 1;
        if (checked_edge) begin
            assert((od & pp) == 0);
            if (busy && !clear && deadline_due) begin
                assert(fault == 5 && !done && !stage && !execute);
            end
            if ($past(busy && !clear && deadline_due)) begin
                assert(!busy && u_oe == 0 && dout == IDLE);
            end
            assert((od & u_data) == 0);
            assert((u_oe & ~(od | pp)) == 0);

            // DLYREG grants one issue clock plus the sampled count. A later
            // change of configuration cannot alter an in-flight hold.
            if ($past(execute && dlyreg)) begin
                assert($past(cfg_valid) && !polling && timer == {5'b0,$past(cfg)});
                assert({overflow,pc} == {1'b0,$past(pc)} + 1'b1);
                assert({tx,rx,x,payload,bytes_left} == $past({tx,rx,x,payload,bytes_left}));
                assert({dout,u_data,u_oe} == $past({dout,u_data,u_oe}));
            end
            if ($past(busy && !clear && !polling && timer != 0 && !(&age) && !deadline_due)) begin
                assert(busy && !polling && timer == $past(timer) - 1'b1);
                assert(pc == $past(pc));
            end
        end
    end
`endif
endmodule
`default_nettype wire
