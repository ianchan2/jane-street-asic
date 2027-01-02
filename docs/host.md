# Driving Atlas from a host

[Clocking](#clocking-one-window) · [Boot](#cold-boot) · [Frames](#reading-a-frame) · [Controls](#controls-and-ownership) · [Deadline](#setting-a-deadline) · [Replacement](#replacing-one-program) · [Recovery](#services-and-faults) · [Trace](#fetching-a-trace)

Atlas uses profile `6AD8`. That identifies the link format. Earlier chips share this profile but lack [REACT](react.md). Check the hardware revision before loading a table program. Give one host exclusive access. All six lanes share a [serial link](../src/link.v), a reply cache and one phase bit. [atlas_host.py](../tools/atlas_host.py) packs commands and checks receipts. Your transport clocks the pins.

## First exchange

Lane A runs `PLOAD 3`, `ADDI 1`, `RX_X`, `PSTORE 3`. Each input byte starts a job that increments private byte 3 and returns its new value. These are the first two live frames after boot in the digital counter test. Ticks start at zero. Wire words are hexadecimal, MSB first.

| Action | DIN, 18 bits | Reply, 15 bits | Close ACK | ACK tick |
|---|---:|---:|---:|---:|
| PUSH AA to A | `04155` | `2800` | 1 | 197189 |
| POP A | `02001` | `4C02` | 1 | 197285 |

The PUSH receives phase 0 and value `0800`. ACK plus bit 11 grants the write. The POP receives phase 1 and value `0C02`. Bit 10 grants the read, bit 9 is clear and bits 8–1 give `01`.

**Check ACK and the grant together.** An early POP can receive ACK with bit 10 clear. Advance the phase before making a new POP request.

```python
import atlas_host as h                 # tools/ on the Python path

s = h.Session()                       # only after a verified boot
sent = s.receive(h.transaction("A", tx=0xAA), 0x2800, 1)
got = s.receive(h.transaction("A", pop=True), 0x4C02, 1)
assert sent.tx_granted and got.rx_granted and not got.error and got.byte == 1
```

## Clocking one window

Drive UI0 as STB, UI1 as DIN and UI2 as active-low CS. Read UO0 as DOUT. Idle with CS high and STB low. Keep the core clock running. CS delimits one serial window. Dropping the separate chip enable `ena` ends the entire session.

For the synchronous test above, set inputs before each rising core edge and sample outputs once settled. One tick is one core clock.

1. For a cold start, hold `rst_n` and `ena` low for 12 ticks, then both high for 12 idle ticks.
2. Lower CS for six ticks with STB low. For each bit set DIN and drive STB **low, high, high, low** over four ticks. The host input pipeline delays each sampled STB rise by three ticks. For a rise at tick `t`, read UO0 at `t+3`, during setup for the next bit.
3. After the last bit cell, add four low-STB ticks with CS still low. Raise CS at tick `c`, sample the separate ACK at `c+3`, and allow 14 CS-high ticks total before the next window. No ACK strobe is sent.

Keep STB low on and immediately before either CS transition. During boot or replacement, space STB rises 4–63 ticks apart to allow SRAM reads and avoid timeout. Start and close within 63 ticks of the preceding CS assertion or final strobe, respectively. These are digital test timings. Budget separately for clock alignment, board delay and setup/hold.

## Cold boot

Send `boot_stream(image)` in **one 49,264-bit window**. All words are big-endian. The three parts must follow without raising CS.

| Part | DIN | DOUT to check |
|---|---|---|
| Load | 3,078-byte [assembler image](lanes.md#assembly) | — |
| Verify | Bitwise complement of that image, same order | The original 3,078 bytes |
| GO | Two-byte tag computed below | Separate ACK after CS rises |

The six header bytes are `6A D8 AB CD EF mm`. Each A–F nibble gives that lane’s job size, 1–8 bytes. Each lane then contributes 256 instruction words in A–F order. For six one-byte jobs on default pins use `6A D8 11 11 11 00`.

Set `.pinmap` before the lanes. The final byte `mm` selects independent UIO swaps. Bits 7–3 must be zero, even with a correct tag.

| Bit | When set |
|---:|---|
| 0 | A uses UIO4 and B uses UIO0 |
| 1 | D uses UIO1 and E uses UIO2 |
| 2 | F’s first and second pads become UIO5 and UIO3 |

Input samples, drive data and enables move together. C’s UIO6/7 orientation is a separate control. Change the map only by resetting and loading a new image.

Compute both tag types from **intended bytes**. The CRC uses polynomial `1021`, initial `FFFF`, MSB first, without reflection. The device independently folds the readback.

```python
from binascii import crc_hqx

boot_tag = crc_hqx(image, 0xFFFF) ^ 0x5AD0          # include all six header bytes
live_tag = crc_hqx(bank, 0xFFFF) ^ (0x5AB0 + lane)  # 512 bytes, lane 0–5
```

In the counter test the boot tag is `4EB8` and the close ACK arrives at tick 197093. Pass all 6,158 sampled bytes and ACK to `boot_receipt(image, wire, ack)`. Require the exact echo and a trusted 1 or True. Reset on failure. A reset or deselection parks the pins, ends the session and requires a full reload. Treat programs, backups, queues, private bytes and settings as lost.

## Reading a frame

| Wire | Fields from high bit to low bit |
|---|---|
| DIN | 17–15 address, 14–13 RW, 12 EXT, 11–10 OP, 9 parity, 8–1 data, 0 fixed one |
| DOUT | 17–15 zero, 14 phase, 13 parity, 12–0 value |
| After CS rises | UO0 carries ACK independently of the frame |

Use even parity on each word, including the DIN stop bit. Addresses 0–5 select A–F. Pass the low 15 DOUT bits and ACK to `Session.receive`. The reply reports **pre-close** state. The synchronized CS rise commits accepted commands. API lane names are uppercase A–F or integer indices 0–5.

* **Phase** starts at 0. Toggle on ACK except for address 6 and plain cache reads. Address 7 diagnostics toggle phase. A trusted low ACK with a valid reply means refusal and leaves phase unchanged.
* **Queue** requests set EXT and OP to zero. RW 2 requests PUSH, 1 POP and 3 both. The snapshot is taken one tick after the fourth synchronized rise and frozen on the fifth. Bit 11 signals TX space, 10 RX valid, 9 RX fault and 8–1 the byte. Bits 12 and 0 are zero. Apply only requested grants with ACK. Combined requests may transfer both, either or neither.
* **Cache** reads set RW, EXT and OP to zero on an available data lane. Read immediately after a control write. Queue requests cache their snapshot. Ordinary EXT commands cache `(address << 10) | (op << 8) | data`. Diagnostic and replacement receipts differ as shown below.

**Stop on uncertainty.** Pass unknown words or ACKs as `None`. On `LostSession`, transport loss or possible reset, reconcile prior external effects and cold-load before resuming. Never replay an uncertain write or POP automatically. Parity omits ACK and misses even-bit changes.

## Controls and ownership

Use RW 0 except for queue transfers and trace reads. Zero unused bits. A drained lane is healthy and idle with both eight-entry queues empty.

| Address | EXT | OP | Data and effect |
|---|---:|---:|---|
| A–F | 0 | 2 or 3 | `rate(lane,n)` sets CFG to 0–511. OP is 2 plus bit 8 of n. Data is the low byte. |
| A | 0 | 1 | `A5` arms the A/B listener until reset. |
| C | 0 | 1 | `D0 + 2*flipped + uart` sets the connector. |
| A–F | 1 | 0 | Page 0–3 selects entry PC 0, 64, 128 or 192. |
| Destination | 1 | 1 | Source 0–5 connects its RX to destination TX. Use 7 to detach. |
| A–F | 1 | 2 | 0 resumes, 1 pauses future launches, 2 runs one ready job while paused. |
| A–F | 1 | 3 | Service command 0–10 decimal or deadline byte `80`–`FF` hex. |
| 7 | 1 | 3 | `D0 + lane` caches a diagnostic snapshot. Follow with a plain cache read. |

**CFG and entry page** require separate writes. CFG needs an idle healthy lane with empty TX. Page needs a drained lane. Both require no local service owner and, for a linked target, all linked lanes drained. `Session.rate_with_receipt` checks the commit receipt `(lane << 10) | (n << 1) | 1`. `DLYREG` lasts n+1 clocks. Step requires an unowned paused lane ready for a [complete job](lanes.md#job-timing).

**Routes** reserve source POP and destination PUSH. Configure [disjoint equal-width chains](../tools/atlas_plan.py) before service. All ordinary lanes must be drained and no service owners present. Each source feeds at most one other lane. The host can still POP a fault at the head.

**Special pins** have extra restrictions. Arm [the listener](isa.md#listener) with A and B drained, unpaused, unlinked, unowned, both counts one and UI3 stably high. Both leave host queue control until reset. Reserve A’s mapped UIO for input in listener firmware. Only the assembler’s `--armed` check enforces this. Switch C only when drained and unowned, count one, output enables off and select high. Choose orientation at first selection, before admitting work. See the [pin map](lanes.md#pin-map).

The diagnostic value packs fault in bits 12–10, overrun 9, pending 8, active source 7, local sink 6, backup 5, selected image 4, busy 3 and lane 2–0. Track pause, routes and ownership separately. A stopped source still owns its port.

## Setting a deadline

Use `deadline(lane, D)` while the lane is drained and unowned, before arming a listener or enabling a service. Drain all linked lanes if the target is linked. D must be 8–1016 in steps of eight. The data byte is `0x7F + D // 8`. Use `deadline(lane)` to disable the bound (`FF`, the reset default). Assembly `.deadline` checks a schedule separately.

**D is the last legal busy tick after START**, including the initial fetch. A terminal at D succeeds. A still-busy engine at D+1 faults with code 5, releases its outputs and suppresses the late instruction and staged results. The bound excludes queue delay and external signal travel.

In a two-byte test on A, `01F01` set D to 8. Cache read `00201` returned `4380`, value `0380`. A store on tick 8 committed. Moving the store to tick 9 yielded one fault POP `060A` and preserved the earlier private byte. With D set to 1016, stalled lanes released on tick 1017.

## Replacing one program

1. Stop ingress, drain the lane, release service, detach routes and pause. A backup blocks another replacement on that lane. An armed listener blocks A and B. Detaching a route requires all ordinary lanes drained and all services released. F in the walkthrough is already unlinked. `extract_bank` requires matching headers, including counts and pin map.
2. Send `replacement(lane, bank)` in one **8,226-bit window**. Use an 18-bit address 7, EXT 1, OP 2 marker with data `A0 + lane`. Append 512 program bytes, their complement, then the big-endian `live_tag`. Collect the marker reply and 512 echo bytes starting at zero-based bit 4,114. Only the final close has an ACK.
3. `Session.replace` calls your transport once. It returns `refused`, `matched` or `hold-for-rollback` on a trusted exchange. ACK high switches banks and reserves the old half. Keep the target paused. Before stepping, resuming or retiring, require an exact echo and check the diagnostic for the expected image and backup bits.
4. With a trusted session and the same pause and drain conditions, send address 7, EXT 1, OP 3 with `B0 + lane` to roll back or `C0 + lane` to retire. Either clears backup and leaves execution paused. Verify the diagnostic again. Rollback restores code only. Private bytes, page, CFG, deadline and prior external effects persist.

**Why compare the echo?** Changing F word 253 and its complement caused refusal with tag `D6AE`. A matching tag `7CFF` for the wrong image passed. The host caught the echo mismatch and held F for rollback. The CRC checks transfer integrity and provides no authentication.

In the counter test A held 2 after two rounds on A–F. Pause `01803` and marker `39941` installed increment 17 with tag `F030`. The marker replied `6201` and ACK was high at tick 232421. Diagnostic `39DA1` returned the flip receipt `1AD0` (`0x1AD0 + lane`). Cache read `00201` returned `6030`, value `0030` for image 1 plus backup. A resumed and returned 19. After pause, rollback `39D61`, verification and resume, A returned 20. A cold boot restored the first result to 1.

## Services and faults

Service modes 1–7 take ownership on a drained, unowned lane. For a linked target drain all linked lanes first. The low two bits select no source (0), falling edge (1), rising edge (2) or periodic (3). Add 4 to consume successful results locally. A source needs count one and a free PUSH port. A sink needs a free POP port. Periodic service needs CFG. E and F reserve their trigger pads as inputs during edge ownership.

Each [event](lanes.md#events) supplies its capture tick modulo 256. One blocked event can wait. Excess sets overrun. Check the diagnostic before releasing the mode.

| Service | Use |
|---:|---|
| 8 | Stop future source events. Pending work may still enter TX. |
| 0 | Release ownership once the source is inactive, pending clear and queues drained, including a stopped lane with empty queues. |
| 10 | Explicitly discard TX and pending work and release ownership. Requires a stopped, idle, unlinked lane, inactive source and empty RX. The fault remains. |
| 9 | Clear a stopped fault once unowned, unlinked, idle and both queues empty. |

A queued fault discards that job’s remaining input and staged results, publishes one error and stops launches. Codes 1–5 indicate timeout, TEST failure, watchdog, illegal execution and deadline. Use trace for an armed listener. In the counter test E returned `4608` on POP with ACK high. Value `0608` means valid fault byte 4. Stop ingress, drain through the error and reconcile effects. Use 10 only if queued work can be discarded, then 9. If a linked path cannot drain, reconcile the chain and cold-load.

## Fetching a trace

With capture stopped, use address 7, EXT 1, OP 0 and data `8*trigger + lane`. Trigger 0 selects fault or A listener abort, 1 busy at a PC, 2 any sample change and 3 falling dedicated output 0. OP 1 sets the PC byte. Address 6 uses EXT 1 and preserves phase and cache.

| Address 6 OP | RW | Action |
|---:|---:|---|
| 0 | 0 | Read status. Bits 12–10 give trigger fault, 9 fetched data valid, 8 triggered, 7 running, 6–0 record count. |
| 0 | 1, 2 | Read low or high byte with index tag once valid. |
| 0 | 3 | Read observed fault in 11–9, busy in 8 and PC in 7–0. Includes a saved lane fault. |
| 1, 2 | 0 | Arm while stopped or halt while running. |
| 3 | 0 | Fetch data index 0 through count−1 while stopped, oldest first. |

The [64-entry ring](../src/diag_trace.v) starts with the sample one tick before arm. It records changes, the first trigger and a heartbeat every 2,047 quiet ticks. Capture stops after eight further records or manual halt. Each word holds elapsed clocks in bits 15–5, trigger in 4 and the sampled nibble in 3–0. From high to low it contains local inputs 0, 1, 3 and dedicated output 0.

For example, select A falling output `39231`, arm `31601` and poll status `31001`. When stopped with at least three entries, fetch index 2 with `31E05`, check valid, then read low `33201` and high `35201`. Strip phase and parity. Low bits 12–8 carry the upper three index bits followed by binary 01. High bits 12–8 carry the lower three followed by 11. The illustrative values `trace_entry(2, 0x01F4, 0x0B00)` decode to seven ticks, trigger set, sample 4.
