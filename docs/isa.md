# Atlas instruction set · 6AD8

[Example and assembler](lanes.md) · [Pins](#pins-and-polling) · [REACT](#transition-table) · [Flow](#flow-and-timing) · [Bytes](#bytes) · [State](#private-bytes-and-time) · [Codec](#codec) · [Listener](#listener) · [Faults](#faults)

The link profile is unchanged. [Earlier 6AD8 engines](history.md#one-operation-that-needed-hardware) lack REACT.

Each row gives assembly syntax and bits 15 through 0. Repeated letters form one unsigned field. **Only `n` encodes the operand minus one.** One issue tick per word unless specified. TX, RX and X are eight-bit registers. TX and RX are distinct from the queues. A terminal requires the last payload byte and finishes the job on its issue edge. See [job timing](lanes.md#job-timing).

## Pins and polling

Use the [pin map](lanes.md#pin-map) for selectors `p` and `s`. The flags `v`, `b`, `e` and `g` take 0 or 1, respectively LOW/HIGH, MSB/LSB, LEVEL/EDGE and UO/UIO.

| Instruction | Binary | Action |
|---|---|---|
| `PIN p v n` | `0001 pppv nnnn nnnn` | Write v, hold for n ticks. |
| `SEND p b n` | `0010 pppb nnnn nnnn` | Write the selected end of TX, shift it out, zero-fill and hold for n ticks. |
| `TAKE p b n` | `0011 pppb nnnn nnnn` | Sample once. MSB shifts RX left and inserts the sample at bit 0. LSB shifts right and inserts at bit 7. Wait n ticks including issue. |
| `TEST p v n` | `0100 pppv nnnn nnnn` | Sample once. Fault 2 on mismatch, else spend n ticks. |
| `WAIT p v n` | `0101 pppv nnnn nnnn` | Poll until p equals v, up to 64 × n ticks. |
| `CAP p v s e n` | `1111 pppv ssse nnnn` | Poll for p at v for up to 64 × n ticks. EDGE also requires a transition from the previous tick. Shift RX left and insert s at bit 0 on that same match. |
| `MODE p q` | `1101 pppq q000 0000` | Release a UIO and set its drive mode. |
| `MASK g m d n` | `1110 gmmm mddd dnnn` | Write data d to all selected outputs m together for 1–8 ticks. |

- PIN through TEST take 1–256 ticks. WAIT accepts 1–256 blocks and CAP accepts 1–16, each block 64 ticks. A poll starting at *t* can match through `t + 64*n - 1`. The next tick faults even if the input matches then. Success advances on the next tick. CAP requires both selectors in one group, UI or UIO.
- MODE values in binary order are `00 Z`, `01 OD`, `10 PP0`, `11 PP1`. Only Z can replace an actively driven mode. Z disables writes. Open drain (OD) drives low for 0 and releases for 1. PP0/PP1 preset data while released. The first driven bit must equal that preset. Use an explicit matching PIN or MASK before SEND.
- MASK bit 0 selects the first local output in its group. Mask only present pins, select at least one and clear data outside the mask. An illegal selection or unsafe drive faults the whole write.

## Transition table

| Instruction on A | Binary | Action |
|---|---|---|
| `REACT m r n` | `0000 1mmr nnnn nnnn` | Run a 16-entry transition table for 1–256 ticks. Set `r` to INPUT (0) or REPLY (1). |

The eight private bytes store two four-bit actions apiece. Even addresses use the low nibble. The low three action bits set UO3 through UO1 on that tick. If bit 3 is set, append UI4 (INPUT) or the new UO1 (REPLY) to RX, shifting left. An action cannot write a UIO or change its enable. Previously configured UIO drive persists.

| Mode | Address bits 3 through 0 | When to act |
|---|---|---|
| 0 | UO3 UO2 UI3 UI4 | Every tick |
| 1 | UO3 UO2 UO1 UI4 | Rising UI3 only |
| 2 | UO3 UO2 UO1 UI4 | Every tick |
| 3 | UO2 local UIO0 UI3 UI4 | Every tick |

Addresses use pre-edge outputs and synchronized inputs. Local UIO0 follows the cold pin map and arrives one tick later than the dedicated inputs. In mode 1 a tick without a rising edge leaves outputs and RX unchanged but counts toward the duration. The timer advances on every tick. Consecutive REACT words have no gap. The usual watchdog, deadline and PC limits apply. Follow the last tick with a valid instruction. REACT can appear before NEXT and never consumes a payload itself.

Use the [Python compiler](react.md) to populate the table and run it. Older Atlas layouts reject these words with fault 4. The boot profile cannot distinguish revisions. Use a known layout.

## Flow and timing

Address `a` is an absolute word index, 0–255. A taken branch, backward loop jump, CALL or RET costs two ticks including refill. Falling through costs one. A sequential step past word 255 faults at the next issue, after any hold.

| Instruction | Binary | Action |
|---|---|---|
| `HALT` | `0000 0000 0000 0000` | Terminal. Finish with RX. |
| `DELAY n` | `0110 nnnn nnnn nnnn` | Spend 1–4096 ticks, including issue. |
| `DLYREG` | `1100 0000 1101 0000` | Spend CFG + 1 ticks, 1–512. CFG must be valid at issue. |
| `LOOP n a` | `1000 nnnn aaaa aaaa` | Run the body n times total, 2–16 including the first pass. Target must be earlier. |
| `CALL a` | `1001 0000 aaaa aaaa` | Save PC + 1 and jump. Cannot call at word 255. |
| `RET` | `1010 0000 0000 0000` | Jump to the saved return address and clear it. |
| `J1 a` | `1011 0000 aaaa aaaa` | Jump if RX bit 0 is 1. |
| `JMP a` | `1011 0001 aaaa aaaa` | Jump unconditionally. |
| `JLAST a` | `1011 0010 aaaa aaaa` | Jump if processing the last payload byte. |
| `JRXZ a` | `1011 0011 aaaa aaaa` | Jump if RX is zero. |
| `JXZ a` | `1011 0100 aaaa aaaa` | Jump if X is zero. |

One saved return address and one active loop per lane. No nested calls, RET without CALL or second LOOP site while one is active. A taken J instruction cancels the loop if its target is before the loop start or after its LOOP word. CALL and RET preserve it.

## Bytes

`i` is an unsigned byte. The payload remains available until NEXT even after TX has shifted out.

| Instruction | Binary | Action |
|---|---|---|
| `BYTE i` | `0111 0000 iiii iiii` | TX ← i. |
| `PAYLOAD` | `1100 0000 0000 0000` | TX ← payload. |
| `NEXT` | `1100 0000 0000 0001` | Stage RX, zero RX, advance to the next payload. Illegal on the last byte. |
| `TX_RX` | `1100 0000 0001 0000` | TX ← RX. |
| `TX_X` | `1100 0000 0001 0001` | TX ← X. |
| `X_RX` | `1100 0000 0001 0010` | X ← RX. |
| `RX_X` | `1100 0000 0001 0011` | RX ← X. |
| `X_XOR_RX` | `1100 0000 0001 0100` | X ← X XOR RX. |
| `X_PAYLOAD` | `1100 0000 0001 0101` | X ← payload. |
| `LDX i` | `1100 0001 iiii iiii` | X ← i. |
| `XORI i` | `1100 0010 iiii iiii` | X ← X XOR i. |
| `ANDI i` | `1100 0011 iiii iiii` | X ← X AND i. |
| `ADDI i` | `1100 0100 iiii iiii` | X ← (X + i) modulo 256. |

## Private bytes and time

| Instruction | Binary | Action |
|---|---|---|
| `PLOAD j` | `1100 0111 0000 0jjj` | X ← private byte j, 0–7. |
| `PSTORE j` | `1100 0111 0001 0jjj` | Terminal. Store X in private byte j. RX remains the final result. |
| `STAMP` | `1100 0111 0010 0000` | Capture the 16-bit job age, *t* − 1 at issue tick *t*. |
| `X_TLO` | `1100 0111 0010 0001` | X ← stamp low byte. |
| `X_THI` | `1100 0111 0010 0010` | X ← stamp high byte. |

Immediately after a successful WAIT or CAP, STAMP records the match tick. The stamp resets at launch. Private bytes persist across jobs. See [capture example](lanes.md#capture-a-bit-and-its-arrival-time).

## Codec

Each step consumes bit `k` of X, where 0 is the low bit. [CRC logic](../src/codec.v) shifts left, XORs the incoming bit with the old top bit to decide polynomial feedback, and applies no reflection or final XOR. Supply indices 7 through 0 for MSB-first bytes. All CRC operations share one remainder, separate from the [loader CRC](host.md#cold-boot).

| Instruction | Binary | Action |
|---|---|---|
| `RESET_CODEC` | `1100 0110 0000 0000` | Zero CRC, polynomial, line level and consecutive-one count. |
| `CRC_LO_X` | `1100 0110 0000 0001` | CRC low byte ← X. |
| `CRC_HI_X` | `1100 0110 0000 0010` | CRC high byte ← X. |
| `X_CRC_LO` | `1100 0110 0000 0011` | X ← CRC low byte. |
| `X_CRC_HI` | `1100 0110 0000 0100` | X ← CRC high byte. |
| `LINE_X` | `1100 0110 0000 0101` | Set line level from X bit 0 and clear the ones count. |
| `POLY_LO_X` | `1100 0110 0000 0110` | Polynomial low byte ← X. |
| `POLY_HI_X` | `1100 0110 0000 0111` | Polynomial high byte ← X. |
| `CRCP k` | `1100 0110 0000 1kkk` | Update the 16-bit remainder with the loaded polynomial and X bit k. |
| `CRC8 k` | `1100 0110 0001 0kkk` | Update the low byte with polynomial 0x07, clearing the high byte. |
| `CRC16 k` | `1100 0110 0001 1kkk` | Update both bytes with polynomial 0x1021. |
| `NRZI k` | `1100 0110 0010 0kkk` | Toggle on 0, hold on 1. |
| `MANCHESTER k` | `1100 0110 0010 1kkk` | Produce the bit followed by its inverse. |
| `STUFF k` | `1100 0110 0011 0kkk` | Produce the bit, appending 0 after five consecutive ones. |
| `STUFF_NRZI k` | `1100 0110 0011 1kkk` | Stuff first, then apply NRZI to each resulting bit. |

The four line encoders replace TX with the first symbol in bit 7, an optional second in bit 6 and zeros elsewhere. They set RX to 1 for two symbols or 0 for one. Use J1 to test for a pair and `SEND p MSB n` to emit each symbol. The line remembers the last symbol. Only stuffing steps count ones. A zero or an insertion resets the count.

### Custom polynomials

Launch and RESET_CODEC clear both coefficient and remainder registers. For width *w* from 1 to 16, omit the leading term and shift the coefficients and seed left by *16 − w*. Load the coefficient bytes with POLY_LO_X and POLY_HI_X. Load any nonzero seed with CRC_LO_X and CRC_HI_X. Issue one CRCP per bit. Shift the result right by *16 − w* to read its numeric value.

These check values use the ASCII bytes of `123456789` in order. Every number in the last three columns is hexadecimal. The result column shows the full register before any shift.

| Step | Width | Coefficients | Seed | Result |
|---|---:|---|---|---|
| CRCP | 16 | 8005 | 0000 | FEE8 |
| CRCP | 8 | D500 | 0000 | BC00 |
| CRCP | 8 | 1D00 | FF00 | B400 |
| CRCP | 12 | 80F0 | 0000 | F5B0 |
| CRC16 | 16 | 1021 | FFFF | 29B1 |
| CRC8 | 8 | 0007 | 0000 | 00F4 |

## Listener

[Arm A/B](host.md#controls-and-ownership) with count one on both. A launches with zero payload on a synchronized UI3 falling edge while idle. A high sample during execution aborts the frame, suppressing even a same-edge terminal. B launches a pending byte when idle with UI5 high and no sticky B failure. The [bridge](../src/state_port.v) replaces both ordinary queues. Only armed A may execute these words.

| Instruction | Binary | Action |
|---|---|---|
| `SLOT_LOAD j` | `1100 0101 0000 00jj` | X ← bridge slot j, 0–3. |
| `SLOT_STORE j` | `1100 0101 0001 00jj` | Terminal. Store X in slot j. |
| `SLOT_SEND j` | `1100 0101 0010 00jj` | Terminal. Store X and queue X for B together if room, otherwise do neither and set rejected. |
| `STATUS_LOAD` | `1100 0101 0011 0000` | X bits 0–4 receive head valid, B busy, rejected, B failed, tail valid. Upper bits clear. |
| `STATUS_CLEAR` | `1100 0101 0011 0001` | Terminal. Clear rejected and failed. A simultaneous B fault wins. |

The bridge holds two pending bytes beyond any job executing on B. Launch can free space on the same edge. A rejected send still ends A's job. Check status before relying on dispatch.

## Faults

Reset, deselection or listener abort suppress execution. Otherwise the first matching row wins, including on a terminal edge. See the [encoding check](../src/word_legal.v) and [run-time checks](../src/engine.v).

| Code | Condition in priority order |
|---|---|
| 3 | Watchdog at tick 65,536. |
| 5 | [Lane deadline](lanes.md#deadlines) exceeded at tick *D* + 1. |
| 1 | Poll budget exhausted before this sample. |
| 4 | Illegal word, pin, drive mode, control or byte state, missing CFG for DLYREG, or PC overflow. |
| 2 | TEST level mismatch. |

| Test instruction | Binary | Action |
|---|---|---|
| `.BAD_COMMAND` | `1100 0101 1111 1111` | Deliberately issue a reserved word to trigger fault 4. |
