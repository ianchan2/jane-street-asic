# What appears on the pins?

A pull-up can make a released pin and a pin driven high look identical. To check when another device could take over the bus, I inspected the output enables alongside the decoded bytes.

Each wrapper pin test supplies a reset, a serial program load, host commands and external inputs. The standard bench saves three bytes in order on every falling clock edge. They record the dedicated outputs, the bidirectional output enables and the bidirectional output data.

## What changed on lane A

[The engine sweep](../test/react_engine/README.md) exercises all 2,048 REACT encodings, including edges that do nothing, and rejects them on B through F. [The wrapper comparison](../test/react/README.md) checks reply timing, other lanes and code rollback. [Eight recorded devices](../test/observed/README.md) test what an independent source can teach the same circuit. [Removing two wires](../test/hidden/README.md) forces the host to probe for hidden state. A [second author](../test/fresh/README.md) then wrote new devices for the frozen learner. The [formal check](../test/react_engine/README.md#prove-one-transition) covers one eligible step with arbitrary contents in the eight bytes. The experiments are digital. They share the chip design but use different reference models.

## Choose a check

Start at the repository root with Python 3.10 or later. Use a clean checkout or an extracted ZIP. Keep generated files outside it. The [manual workflows](https://github.com/ianchan2/atlas/actions) take the full commit SHA in `revision`. Select the matching main revision and check that each job actually ran.

| Question | Run locally | Hosted check |
|---|---|---|
| Do the saved observations still support the examples? | `python3 -IB ci/verify.py --replay` | [Verify Atlas](../.github/workflows/verify.yml) |
| Can an edited program change the pins? | [Run the SPI exercise](peripherals.md#edit-an-spi-controller) or `python3 -IB test/max31855/read.py --rtl --out /tmp/atlas-sensor` with Icarus and a new path | [Fresh simulations](../.github/workflows/simulate.yml) include the sensor with IHP models |
| Do the queue and engine agree with an instruction model at every edge? | `python3 -IB test/lockstep/run.py --control` with Icarus | [Fresh simulations](../.github/workflows/simulate.yml), trials job |
| Can the stated properties be proved again? | [Run the five Yosys commands](#formal-checks-and-deliberate-faults) | [Solve Atlas properties](../.github/workflows/formal.yml) |
| Does the layout pass Tiny Tapeout? | [Review the physical evidence](hardening.md#hosted-rebuild-result) | [Packaged layout](../.github/workflows/gds.yml) and [rebuild from RTL](../.github/workflows/atlas-rebuild.yml) |

## A comparison, then a counterexample

In [the experiment that replaces F](inspect.html), all 23 nonserial output and enable bits match the host-idle run for 41,000 clocks. Two mistakes could give the same result. The other lanes might ignore their inputs, or F might still be running its old program. I checked for both and looked for ways the decoders could miss a fault.

| Observation | What could pass unnoticed? | How to check |
|---|---|---|
| A through E match the quiet run. | A fixed schedule could ignore every input. | Delay the five inputs by 17, 19, 21, 23 and 25 clocks. Each output edge moves by the corresponding amount. |
| F completes a job after replacement. | The old program could still be running. | Give F the same input twice. Both the host result and the byte on UIO5 change from `96` to `69`. |
| A [UART reply](peripherals.md) decodes correctly. | A lane could still be driving a line it should have released. | Compare the enable bit against the expected drive interval on every clock. |
| A [USB host reply](#after-the-hardware-freeze) decodes correctly. | The parser could skip a field. | Flip a leading zero in the saved reply and require the checker to reject it. |

For the first two rows, run `python3 -IB replay.py --details` to check the replacement and see the first failing sample for each deliberate error. The checker rejects a displaced edge, drift on an unrelated pin, an incorrect F bit, a changed memory echo and a missing acknowledgement. These tests alter the saved observations in memory to check the decoder.

## What survives a reset?

[The first program](../examples/cold-0.asm) sends `96` and saves it in private byte 3. Deselect the chip. The host tries a command from the old session. After reset, it tries to load a complete image but stops one bit before the end of the tag. Both transactions close without acknowledgement. Neither starts a job.

The host resets and loads [a different program](../examples/cold-1.asm). For this test we chose a mask after layout by taking the first byte of the netlist digest and setting its high bit. The job XORs the same input with private byte 3 and this mask, `91`. If the old state leaked through, the result would equal the mask. We get `07`. We also change the bit width from 4 clocks to 6. The program runs only after an explicit step.

Use `python3 -IB check_cold.py` to repeat the checks over 593,676 samples. The [test](../test/cold.py) observes the boot echoes and external pins on every clock. It models logical deselection and reset. No supply voltage is switched in the simulator.

## The regression set

The [capture index](../evidence/regression.json) records input and output digests per test. A gate match means exact equality over the entire capture with a functional netlist. No cell or wire delay is applied in this simulation.

| Test | Clocks | RTL and gates | Distinguishing check |
|---|---:|---|---|
| system | 434,728 | Match | Six independent counters, retained state across replacement and rollback, local purge and reset. |
| deadline | 253,048 | Match | An eight-clock store succeeds, a nine-clock store fails. Polling and held outputs also expire. |
| edges | 209,685 | Match | Receive six Manchester frames, record edges and exercise two fault exits. |
| pins | 1,796,676 | Match | Check eight legal maps and reject an invalid map with an otherwise valid checksum. |
| peers | 325,966 | Match | Replace F under five independently timed inputs. |
| service | 212,670 | Match | Trigger work, transfer results and stall one of three paths. |
| replace | 1,718,818 | Match | Distinguish refusal, acceptance and a bad echo after a successful close. |
| crc | 204,360 | Match | Compare fixed and programmable polynomials, including widths 8, 12 and 16. |

These eight core tests account for 5,155,951 clock samples. The five [serial port tests](peripherals.md) bring the total to 6,243,803 samples across 13 tests.

## After the hardware freeze

These trials began on [the earlier hardware](history.md#after-the-freeze). The programs keep their original test conditions. The current RTL and gate simulations test them again after the addition of REACT.

The [22 additional experiments](protocols.md) use the same wrapper and routed netlist. The retry ledger, Ethernet clock recovery, USB endpoint zero, the FSI tag relay and the competing deadlines test account for 3,202,740 clocks per model. Each replay regenerates the host inputs, checks both capture hashes and decodes the pins.

Two more experiments cover 2,779,237 clocks. In [Curtain Call](../examples/extensions/curtain/README.md), a one-clock change in an interrupted reply exposed a gap in the first checker. During [USB enumeration](../examples/extensions/usb_enum/README.md), the original wrong-address polls could all pass with a six-bit comparison. The revised peer tries every one-bit change with a correct token CRC. It also swaps the active sink on a recorded low bit. The wire stays low but the driver check fails.

For the [iBus and FSI trials](method.md#protocol-trials), the firmware and timing predictions were recorded before simulation. The iBus test withheld the polls. The FSI test supplied the requests in advance, so it also checks whether changing the incoming tag changes the outgoing data at the predicted time.

The [retry ledger](../examples/extensions/ledger/README.md) adds a check on what happens after a silent rejection. A later success could hide a premature write, so the peer immediately requests the previous receipt.

The USB test still passed after a leading zero in the host reply at tick 197,118 changed to a one. The parser read only the last 15 bits of the 18-bit frame. The [runner](../examples/extensions/run.py) now checks all three prefix bits on every ordinary reply.

To examine a timeout that coincides with a transmission, run `python3 -IB examples/extensions/run.py stress`. At tick 457,657 the I²C lane releases the wire just as the UART starts a reply. The [test](../examples/extensions/stress/README.md) checks 23 bus windows and 29 UART attempts.

Run `python3 -IB ci/verify.py --replay` in a clean checkout before creating tutorial files. It verifies the inventory, local links and saved experiments without a PDK. Extra files cause an inventory mismatch. To run simulations from source, see the [individual examples](../examples/extensions/README.md) or the [full suite](#run-the-simulator).

## Formal checks and deliberate faults

Run `python3 -IB test/formal/run.py` with Yosys and `python3 -IB test/mutation/run.py` with Icarus Verilog. Neither uses the PDK. The [unit results](../evidence/units.txt) list the outcomes for those two suites and the values observed on each edited copy.

- [Module safety](../test/formal/README.md) covers the bridge, queue, loader and execution engine. Eight induction checks passed, 14 witnesses reached their targets and a deliberately broken refill yielded a counterexample. Some short witnesses start from explicitly assumed states. The proofs cover local safety, with stated assumptions on the interfaces. Whole-chip progress remains outside their scope.
- [Completion and recovery](../test/formal/limits.md) bound a running job with a fixed deadline setting and show how to drain an unlinked stopped queue in at most ten accepted actions. They also check for missing loader writes.
- [Two copies of the wrapper](../test/isolation/README.md) agree on the other five lanes’ outputs and enables during management of any one unlinked lane on all eight maps, under stated wiring, state and SRAM assumptions. Six edited faults break the checks. The separate boot-to-replacement replay exercises B. A parity-preserving change that addresses A shows why the received command matters.
- [RTL and routed gates](../test/equivalence.md) agree at 3,715 comparisons for one step with matched state and equal SRAM returns. This leaves independent power-up, memory behavior and timing outside the proof.
- [Directed mutations](../test/mutation/README.md) change one RTL operator at a time. The four pristine benches passed 166 checks. Each of the 13 edits triggered the intended assertion. A compile error or simulator failure did not count as a detection. These targeted checks give no estimate of overall mutation coverage.

To solve the five SAT suites locally, put Yosys on PATH and run these commands. The [manual workflow](../.github/workflows/formal.yml) pins a tool release and requires the full main commit ID. Offline replay uses `--check` to prepare the unit tasks only. It does not run a solver.

```sh
python3 -IB test/react_engine/prove.py
python3 -IB test/formal/run.py
python3 -IB test/formal/progress.py
python3 -IB test/isolation/run.py --all-lanes
python3 -IB test/equiv.py
```

## Check one engine at every edge

The [cycle comparison](../test/lockstep/README.md) uses a different implementation of the instruction timeline. It examines the issued word, working state, output enables, staged results, faults and published queue head. The default sample includes the long watchdog boundary. The [bench](../test/lockstep/lane.sv) uses one engine, a synchronous instruction store and a queue. It omits the host and the other five lanes. A passing sample leaves untested programs and input histories.

## Between samples

The new [three-wire experiment](../test/observed/settling.md) checks 514,386 clocks at 90 MHz with typical routed delays. The last bit of each changing reply had at least 3,566 ps to spare before the falling sample. A test pulse lasting 1 ps between samples must fail the event check even though the sampled values still agree.

We repeated the six-lane experiment, a live EEPROM read, a UART to Joybus change and a fault recovery test with [routed delays](../timed/README.md). All 1,661,294 falling samples matched the functional captures. Late sampling exposed five reply clears, one at each reset with deselection. Each occurred 1,522 ps after the falling edge. On an earlier layout the first two clears exposed a bad assumption in the checker. For this layout we predicted the five delays from the new routes and compared them to the captured events. Rejecting, installing and rolling back B each matched a quiet comparison over 32,928 clocks, including 218 transitions with no change in modeled delay.

Run `python3 -IB timed/extend.py both --saved` for the switch and recovery, and `python3 -IB timed/pairs.py` for the earlier mixed experiment. These checks inspect recorded transitions and regenerate expected samples. The model uses typical interconnect and cell delays. Inertial filtering can suppress narrow pulses. Use [static timing](physical.md) for setup and hold.

The [first USB enumeration](../timed/README.md#usb-enumeration) adds 774,440 clocks of typical delay simulation. Run `python3 -IB timed/enum_bus.py` to check whether the data sink or the transmit enable changed first at each reply.

Run `python3 -IB timed/turns.py` to check [bus turnaround](../timed/README.md#bus-turnaround). It must reproduce two overlapping low drives under the original CAN ownership rule. A separate shared-wire run rejects an illegal drive even when the bus level never changes. USB retries pass with brief intermediate line states. These checks add no clocks to the paired totals below.

## Count each capture once

| Workload | Paired clock samples | How to repeat it |
|---|---:|---|
| 13 core and port tests | 6,243,803 | `ci/pins.py` |
| Cold reload | 593,676 | `ci/pins.py` |
| 22 additional programs | 13,980,671 | `ci/pins.py` |
| Original catalogue | 38,397,748 | `simulate.py catalogue` |
| Supplement | 6,001,515 | `simulate.py packets` |
| Set 3 | 7,301,036 | `simulate.py collection` |
| Set 4 | 4,594,523 | `simulate.py set4` |
| Total | **77,112,972** | One count per matched pair |

The response on F is already in the core tests. The table omits interpreter sweeps, deliberate corruptions of saved traces, earlier versions and repeated runs. A million clocks spent waiting for a slow input say little about the number of states covered. The fault examples show what each test can distinguish.

The offline workflow checks stored observations and file digests without recompiling hardware. Of these clocks, 72,282,987 have saved pin streams. For seven of the core tests we ship inputs and digests instead. With the kit below, the [pin runner](../ci/pins.py) rebuilds the RTL and gate simulations of the first three rows and checks every trace against its original digest. Use `--list` to see the 36 cases without running them.

A separate [Delta strobe trial](../test/delta/README.md) adds three 311,491-clock pairs outside this table. One replaces F, one leaves it idle during the transfer window and one probes job completion earlier. All use the same 20 requests. Run `python3 -IB test/delta/case.py` for the saved checks.

The [MAX31855 trial](../test/max31855/README.md) adds another 304,896 pairs outside the table. It also checks the returned bytes with a separately maintained device driver. Seven inconsistent test words distinguish the chip’s D16 alert from the driver’s detail-bit checks.

The [fresh simulation workflow](../.github/workflows/simulate.yml) splits the table into five groups. Its sixth job covers Delta, MAX31855, the tutorial regression, directed RTL faults and the cycle comparison. The [script](../ci/hosted/regression.sh) treats trace differences as failures, including cases where the final decoded byte still matches.

## Further matched simulations

The [four-wire register test](../test/adc/README.md) uses an outside SPI driver and a UART consumer. After truncated or corrupted writes, the test reads the value again before assigning credit for a successful call. An [address corruption](../test/adc/README.md#a-write-that-fooled-the-crc) exposed a limitation of using the CRC by itself to detect a truncated frame.

Start with the [eight-program trial](../test/round/README.md). Its [first set](../test/round/peer.py) and [second set](../test/round/rematch.py) were written separately. Only the specifications went to the programmers. An RTL probe records the clock of every successful terminal instruction. The gate comparison covers the wrapper outputs. Three [upstream decoders](../test/round/decoder.md) also read the first set of SPI, UART and I²C neighbors.

The [sensor experiment](../test/shadow/README.md) holds the program fixed, changes one real instrument recording and checks which output bits can tell the difference.

Each row counts a matching RTL and functional gate observation once. The three preceding groups total 78,352,341 clocks, including Delta and MAX31855. These seventeen experiments add 15,726,722, bringing the combined count to **94,079,063**. The two-board test sums the clocks observed on each wrapper. Equal sample counts say nothing about protocol coverage.

| Fresh job | Experiment | Clocks per model |
|---|---|---:|
| trials | [Branch and table, active and idle](../test/react/README.md) | 1,079,312 |
| trials | [Learn from three wires](../test/observed/README.md) | 514,374 |
| trials | [Infer state from one wire](../test/hidden/README.md) | 508,230 |
| trials | [Four devices after the learner freeze](../test/fresh/README.md) | 352,934 |
| programming | [Hidden wire tests, two sets and idle control](../test/round/README.md) | 2,143,200 |
| programming | [Learning a sensor reply, two recordings](../test/shadow/README.md) | 613,152 |
| programming | [Six changing rates](../test/pace/README.md) | 372,984 |
| programming | [Draw group zero](../test/draw/README.md) | 245,344 |
| programming | [Buffering through another lane](../test/spill/README.md) | 933,404 |
| programming | [Recorded instruments](../test/recordings/README.md) | 402,440 |
| programming | [TMC2209 transactions](../test/interop/README.md) | 562,976 |
| devices | [I²C and HDQ, five runs](../test/continuity/README.md) | 2,343,150 |
| devices | [Driver across rollback, three runs](../test/bridge/README.md) | 915,492 |
| links | [AD7124 register client, two runs](../test/adc/README.md) | 927,776 |
| links | [Six range receivers](../test/field/README.md) | 769,592 |
| links | [Compiled I²C target](../test/learn/README.md) | 1,062,360 |
| links | [Two boards, two runs](../test/ring/README.md) | 1,980,002 |

The [simulation workflow](../.github/workflows/simulate.yml) runs the four new table experiments in trials and the remaining thirteen in programming, devices and links. Its trials job also compares the [browser netlist](../guide/workbench/README.md) against Icarus and loads the five original editor examples plus one edit through the RTL wrapper. Hosted client tests use Python. For the live C checks use the pinned upstream sources for [AD7124](../test/adc/driver.md) and [TMC2209](../test/interop/README.md). The instrument tests use archived excerpts. They can be regenerated from the cited original recordings.

The 192-group Draw sweep and the all-byte rate sweep use Verilator with a two-state lab memory. Only the smaller IHP runs count here. The [two-example learner](../test/infer/README.md) reuses Draw images and checks an independent prediction against existing digests. It adds no new hardware samples. The [alternative link](../experiments/loader/README.md) is a separate RTL experiment. Its observations are excluded.

## A limit worth reproducing

The [Manchester receiver](../examples/receiver.asm) assumes a 24-clock symbol. It samples the first half 18 clocks after the last center and waits for the next center transition. An adjacent STAMP records the observed time. Each symbol supplies a fresh phase reference.

Run `python3 -IB test/phase.py` to reproduce the [timing sweep](../test/phase.py). The instruction model tries all 256 bytes, symbol periods of 23 to 25 clocks in half-clock steps, eight initial phases and five deterministic jitter patterns. Resynchronizing at the center decoded all 51,200 cases. Sampling at a fixed cadence after the same initial sync gave 16,576 payload errors. The sweep is larger than the pin test. It assumes ordered edges, a known symbol rate and bounded jitter. At a period of 20, one clean input byte `07` decoded as `06` with no fault. Check frame integrity separately.

## Run the simulator

Use Python 3.10 or newer and Icarus Verilog. Set `PDK_ROOT` to the directory containing `ihp-sg13cmos5l`. The tested IHP PDK revision is `e73adb4045731ddec21634146d536380057f6a26`. Each run takes a fresh output directory. The [input manifest](../evidence/design.json) lists the exact RTL, kit models and functional netlist expected by the runner.

```sh
export KIT="$PDK_ROOT/ihp-sg13cmos5l/libs.ref"
python3 -IB ci/pins.py --kit "$KIT" --out /tmp/atlas-pins --jobs 4
python3 -IB simulate.py cold /tmp/atlas-cold --kit "$KIT"
python3 -IB simulate.py peers /tmp/atlas-peers --kit "$KIT" --model both
python3 -IB simulate.py catalogue /tmp/atlas-token --kit "$KIT" --cards usb
python3 -IB simulate.py packets /tmp/atlas-packets --kit "$KIT" --model both
python3 -IB simulate.py collection /tmp/atlas-set3 --kit "$KIT" --model both
python3 -IB simulate.py set4 /tmp/atlas-set4 --kit "$KIT" --model both
python3 -IB simulate.py suite /tmp/atlas-deadline --kit "$KIT" --case deadline
```

Use `--bin` to specify the directory containing iverilog and vvp. Use `--model rtl` for RTL alone. Omit `--cards` for all 246 original examples. The `packets` command covers the next 26 entries. Use `collection` for Set 3 and `set4` for Set 4. The result directory holds the stimulus, expected outputs or decoded observations and per-model hashes. The suite compares a fresh run against the matching frozen output digest.

For [Set 3](../examples/collection/README.md), `python3 -IB collection.py build /tmp/atlas-inputs` writes the assembly listings and complete stimulus without a PDK. The simulator builds the same stream internally. Supply `--lock /tmp/atlas-inputs/lock.json` to check the stimuli, assembly listings and programs before simulation. The [receipt](../evidence/collection/receipt.json) binds both captures to the source modules, design manifest and input bytes. `python3 -IB collection.py verify` replays the shared capture and checks the report, example counts and every plotted pin against the saved samples and applied inputs.

[What ran in the catalogue](catalogue.md) · [Physical timing](physical.md) · [Development and review](method.md)
