# When did the pins settle?

A falling-edge sample can miss a short pulse. Here we record each change visible to the simulator, alongside a second sample late in the same clock. The falling-edge reference is the archived functional gate capture of exactly the same reset, load and peer inputs. The second sample sees any response to the next input, including the final assertion of reset.

## Recorded samples

| Input | MHz | Clocks | Late sample after rise | Bit transitions | Latest high-phase change | Least time before fall |
|---|---:|---:|---:|---:|---:|---:|
| [Six protocols](capture/mixed.json) | 90 | 360,000 | 11,000 ps | 3,176 | 3,312 ps | 2,243 ps |
| [Live read](capture/live_memory.json) | 60 | 293,882 | 16,550 ps | 2,056 | 3,063 ps | 5,270 ps |
| [UART to Joybus](capture/switch.json) | 90 | 568,544 | 11,000 ps | 5,576 | 3,312 ps | 2,243 ps |
| [Recovery](capture/recovery.json) | 90 | 438,868 | 11,000 ps | 1,150 | 2,587 ps | 2,968 ps |
| [Six changing rates](../test/pace/timing.json) | 60 | 372,984 | 16,550 ps | 13,132 | 3,018 ps | 5,315 ps |

Across 36 [aligned starts](../test/pace/README.md#after-routing) the first and last signals were 1,136 ps apart.

The [three-wire responder](../test/observed/settling.md) adds a separate check at 90 MHz. The latest changing reply bit arrived 1,989 ps after the output clock edge. This leaves 3,566 ps before the falling sample. Output arrival and the two-clock pipeline latency are different quantities.

## Did the edges move?

We ran the entire [protocol switch](../examples/extensions/switch/README.md) and [recovery schedule](../examples/extensions/recovery/README.md) again at 90 MHz. The switch uses one cold boot. Recovery uses two, with one continuous simulation clock. The 1,007,412 falling samples matched the recorded functional gates. We predicted the three reset effects below before these two runs.

During each switch comparison one 32,928-clock window contains a host operation and the other is quiet. Pair every transition by relative tick, bit and direction across all 23 nonserial bits, including enables. Compare its delay after the rising edge.

| Transfer | Matched transitions | Different delays | Maximum difference in ps |
|---|---:|---:|---:|
| Reject | 218 | 0 | 0 |
| Install | 218 | 0 | 0 |
| Rollback | 218 | 0 | 0 |

The earlier mixed trace also has three comparisons. Alter the UART stop bit, change one SPI bit or replace B under load. All 218 unaffected transitions per pair match in tick, direction and delay. On UIO4 the enable assertions occur 1,999 ps after a rise and releases occur at 1,903 ps. No UART reply appears on the bad stop trial. The next valid request gets `96`. After replacement the reply is `18` at twice the rate.

## Why the late sample matters

For the live read, compare windows starting at ticks 216,191 and 250,847. All 142 non-host bit changes occur on the same relative clock and in the same direction. Of these, 0 have different simulated delays. Maximum absolute difference is 0 ps. These are matched digital events under one timing model.

All four records reuse the original functional workloads. The counts do not add new stimuli to the functional regression. All falling samples match. On an earlier layout we expected late samples to match too. That prediction failed once per trace in the first two runs. For this layout we calculated the clear time from the new routing. The [bench](../test/pins.sv) asserts reset and deselect after the last active falling sample in each boot interval. The [wrapper](../src/project.v) combinationally clears the host reply when either takes effect. In both traces the pins go from `f30000` to `f20000` before the next rise.

| Reset and deselect | Tick | Delay from rising edge | Delay from falling edge |
|---|---:|---:|---:|
| Six protocols | 359,987 | 7,078 ps | 1,522 ps |
| Live read | 293,869 | 9,855 ps | 1,522 ps |
| Switch | 568,531 | 7,077 ps | 1,522 ps |
| Recovery | 201,139 | 7,078 ps | 1,522 ps |
| Recovery | 438,855 | 7,078 ps | 1,522 ps |

The raw simulation outputs were retained. The prediction accounts for the input change. In recovery the first clear occurs between the two loads. No other low-phase changes are accepted. The additional check on [all recorded events](edges.py) compares single-bit transitions even when the bus is changing several bits.

### Why 1,522 ps?

An [independent path sum](terminal.py) follows 12 cell arcs and 13 connections from enable to UO0, reading typical falling delays directly from the SDF. With the reply initially high, enable reaches the first AND output in 157 ps. The rest of the path takes 1,365 ps. The reset path totals 1,533 ps. When both controls fall together, the earlier input clears the reply. This case starts with the bidirectional enables already low. It does not characterize independent reset or the release time of a driven bus.

## Bus turnaround

Run `python3 -IB timed/turns.py` to check all three [recorded results](capture/turns.json) at 60 MHz. This offline check succeeds only when it reproduces the failure as well as both digital passes.

**CAN exclusive drive fails.** At 500 kbit/s the [original peer](../examples/extensions/arbitration/README.md) takes over at the first differing identifier bit. At tick 204464 it pulls low while Atlas still sinks the wire. The observer stops at 3,407,733,333 ps. A diagnostic counts both overlaps (10.397 ns at ID10 and 10.396 ns at ID1), then stops fatally. Its first 204,464 falling samples, 204,463 late samples and 1,520 output events match the stopped run.

**CAN shared drive passes.** In a second fixture the peer sends its full frame from SOF. Neither side may drive high. The image and bit boundaries stay fixed. Both transmitters sink 46 shared zeros. All 222 wire changes match the two drivers. All 528 bits agree at exactly 75% of the peer period and at the tick-90 rising edge 8.33 ns later. Atlas releases before sampling each loss and alone acknowledges the three valid winners. Those ACKs extend up to 10.397 ns into the delimiter. Bad CRC, stuffing and delimiter get none.

The ownership check rejects an inserted full bit and a 1 ns pulse after loss, both hidden under the winner’s low. The pulse also leaves every falling sample unchanged. A false ACK for the bad CRC must fail separately. The shared run and diagnostic have identical Atlas output events over 262,838 clocks. They differ in the peer drive.

**USB control passes.** At 1.5 Mbit/s the [address change](../examples/extensions/usb_ep0/README.md) waits for a valid ACK after a missing and then a damaged one. Across 44 transactions the separate TX enable leads the last data edge at the start of 25 replies by at most 15 ps. All 926 paired transitions, including those starts, pass through both-low for up to 46 ps while enabled. None pass through both-high. The checker rejects a 10 ps enable gap and a reply to the old address. RX parks at J during TX.

The runner stores output event rows with tick increments and the shared wire as absolute ps and level. It reuses identical captures. Only fresh runs measure new pins. These are synchronous digital fixtures without transceivers.

For a fresh run add `--fresh CASE --kit "$KIT" --bin "$BIN" --out NEW` with a separate directory each time. Use `usb_ep0` or `shared` for a passing run. The `exclusive` and `diagnostic` commands must exit 1 with `dual drive at 3407733333` and `deferred ownership failures 2` respectively. Look for `VERIFIED EXPECTED FAILURE` on the last line. The checker requires the exact log, timestamps and trace digests. A different fatal or an unexpected success exits 2.

## USB enumeration

The [first boot](../examples/extensions/usb_enum/README.md) uses feedback wires between lanes. On each reply C enables the transmitter while D or F pulls D− low. Which arrives first?

We ran the full 774,440 clocks for address 73 with typical delays, including reset, boot and all 51 transactions. At all 34 packet starts the D− sink led enable by 46–410 ps. The [record](capture/enum.json) accounts for 14,486 output bit changes from tick 11 onward. Every falling sample matched. The late samples also matched the predicted reset clear 1,522 ps after the fall at tick 774,427.

The external jumpers are ideal. This small lead at the wrapper does not establish a margin at a physical driver. The two other boots have functional gate results only.

## Replay

From the project root, use Python 3.10 or later. These checks use only the standard library.

```sh
python3 -IB timed/check.py
python3 -IB timed/pairs.py
python3 -IB timed/extend.py both --saved
python3 -IB timed/test_extend.py
python3 -IB timed/test_edges.py
python3 -IB timed/terminal.py
python3 -IB timed/enum_bus.py
python3 -IB timed/turns.py
```

The last command prints `CAN exclusive FAIL reproduced` between the USB and shared CAN passes. Seeing the [two drivers overlap](#bus-turnaround) is part of the test.

For a fresh run point `KIT` to the matching IHP `libs.ref` directory and `BIN` to Icarus Verilog and vvp. Use a new output directory. The tested Icarus build reports 14.0 (devel) s20260301-1737-g2ddf78877-dirty. With two jobs the programs run in separate processes from a single compilation. For less memory use `--jobs 1`.

```sh
python3 -IB timed/enum_bus.py --kit "$KIT" --bin "$BIN" --out /tmp/atlas-enum
python3 -IB timed/run.py both --kit "$KIT" --bin "$BIN" --out /tmp/atlas-delay --jobs 2
python3 -IB timed/check.py --run /tmp/atlas-delay
python3 -IB timed/extend.py both --kit "$KIT" --bin "$BIN" --out /tmp/atlas-next --jobs 2
python3 -IB timed/extend.py both --out /tmp/atlas-next --check
cmp /tmp/atlas-next/switch/summary.json timed/capture/switch.json
cmp /tmp/atlas-next/recovery/summary.json timed/capture/recovery.json
```

For switch and recovery, `--check` rechecks the raw samples, events and verdict against the new run's own summary. Both `cmp` commands must succeed to reproduce the archived timing, including the exact event stream hashes and measured delays. A matching functional verdict alone is insufficient.

The saved check regenerates each [program and peer schedule](../examples/extensions/run.py), verifies the functional pin stream and decoder verdict and checks the recorded transitions against every predicted bit change. Each compressed edge row is a zero-based clock, an integer delay in ps after its rising edge and the resulting hexadecimal UO, UIO enable and UIO data. Clock 10 seeds the edge comparison. The recorder starts at clock 11 to omit startup transients. Every synchronous change must occur once during the high phase. The checker separately requires the single falling reply at terminal clear, after the bench changes its inputs and before the late sample. Distinct bits may switch at different times. Unknowns, missing changes, early or late edges and extra toggles fail the check.

Each saved JSON records the SHA-256 of the falling and late samples. The shared capture stores the falling-edge bytes once. The [late reference](edges.py) derives the clear tick from the regenerated stimuli and applies the combinational park value. The fresh check requires both newly simulated files to match their respective predictions, compares the edge records and checks the clock and SRAM probes. The saved check alone cannot establish that the late samples came from a new simulation.

## What is delayed?

The [runner](run.py) compiles the [original gate netlist](../physical/gates.v) with functional PDK models pinned by the [freeze profile](../examples/extensions/profile.json). The timing source is the accompanying `routed.sdf.gz`, an OpenSTA export at the nominal RC corner, typical silicon, 1.2 V and 25 °C. Direct Icarus SDF annotation did not support the required interconnect paths in this setup. The [converter](delays.py) reads the routed SDF before compilation and creates Verilog wrappers. It renames functional library modules in a temporary copy, preserves logic and binds delay parameters by exact instance name. The netlist stays byte-for-byte unchanged.

- The model uses the middle rise and fall values at 1 ps resolution. Of 68,534 interconnect entries, 68,517 reach modeled sinks, including 24 wrapper output pins. The other 17 terminate at passive antenna loads.
- All 31,243 named timing instances are bound across 48 cell types. The 97,571 IOPATH entries include 32,965 conditional arcs. Standard cells use `specify` paths with `-gspecify -Ttyp`. Where conditional and unconditional paths share endpoints the converter treats the unconditional arc as `ifnone`. Blank reset-rise fields on tied-high resets map to zero.
- The seven synchronous SRAMs use their functional models with a separate clock-to-output delay on each of 112 data bits. Probe logs sample the first clock buffer and early SRAM data transitions. A clock rising at the wrapper reaches this buffer's input 14 ps later and its output after another 107 ps.

## Limits

This is a propagation experiment. It omits 3,427 SDF timing-check groups. The 6,840 zero-window setup/hold warnings from the functional library mean those checks cannot fire. Use the separate [extracted timing results](../docs/physical.md) for setup and hold across operating corners. Digital resolution, inertial filtering and event coalescing limit the pulse test. Ideal external levels, clock sources and pull-ups omit pad and board behavior, analog I/O and metastability.
