# Atlas

Atlas is a six-lane programmable I/O chip for the [Jane Street ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/). I wanted to change what one wire does while five other devices keep talking.

[Try the offline guide](https://github.com/ianchan2/atlas/archive/refs/heads/main.zip) · [See the seven SRAMs](docs/physical.md) · [Read the instruction set](docs/isa.md) · [Check the evidence](docs/verification.md)

## Right byte. Wrong answer.

I gave Atlas a new wire protocol and three clocks to answer each bit. Reading the result back from the chip, I got exactly what I expected. Then I checked what the other device would have seen.

![For five zeros, the branch program changes the output a clock late. The table program changes it a clock early.](test/react/reply.svg)

The first program waited for an edge, read a bit, branched and wrote the reply. At six clocks per symbol, 44 changes arrived on clock four and 28 on clock five. The other device read on clock three. It missed **all 72 changes**.

So I made the eight bytes on lane A do a second job. A new instruction, **REACT**, treats them as sixteen little rules. The current outputs and a new input pick the next outputs together. On the same chip, this program delivered all 72 changes on clock two. [Read both programs and find the first failure](test/react/README.md).

The table can also take a new bit every clock when the two devices share a clock. I checked 16,384 consecutive bit positions in eight bursts. The reply still takes two clocks. These are digital simulations. I haven't measured a board.

## Give it a device without giving it the design

An independent AI session built eight little machines without seeing Atlas. I gave the compiler their input and output recordings. It had to make the same chip act like a conveyor, a thermal warning device and six others on new input sequences.

[All 49,152 output bits matched](test/observed/README.md). That took all three state bits. So I disconnected two of the wires.

With [one reply wire and a reset button](test/hidden/README.md), the host learned all eight again. But I already knew those devices.

So I froze the learner, compiler and hardware. A fresh AI session wrote [four more devices and a separate answer key](test/fresh/README.md). Same chip. **8,192 replies matched** in both RTL and gate simulation. The host trained each model. Lane A handled each 2,048-bit stream on its own.

The model has to be deterministic and resettable, with a shared clock, a known start and at most eight distinguishable states, up to four per reply. Two spare outputs carry state. [A ninth state can fool it](test/hidden/README.md#two-ways-to-lose). [Try your own device](test/fresh/README.md#try-to-break-a-simpler-one) with one JSON file.

## Change the chip yourself

[Download the ZIP](https://github.com/ianchan2/atlas/archive/refs/heads/main.zip), extract it and open **Atlas.html**. No server or installation needed.

1. Choose **Interactive → Wheel**. Four steps forward and four back give **F0**.
2. Change the first byte from **B0** to **A0** and run it. The first direction bit flips. The result is **70**.
3. Save the bank or [write your own transition rule](docs/react.md). The browser runs a [circuit generated from the RTL](guide/workbench/README.md). You can also [program a lane in assembly](docs/pulse.md).

## What did the other five do?

Each lane has its own sequencer and a 512 × 16 SRAM. One half holds a running program. The host can write the other half while five independent memories keep serving instructions. A seventh SRAM records events.

In the [wire test](test/react/README.md), B through F kept handling UART, I²C, Manchester and two kinds of pulses. Across **539,656 clocks**, all 18 neighboring data and enable bits matched a second run with A idle.

| Try another experiment | What to look for |
|---|---|
| [Eight unfamiliar protocols](test/round/README.md) | Two AI sessions saw the wire rules but no test traffic. A second peer implementation tried their programs again. |
| [A driver says it wrote D6](test/adc/README.md) | A real SPI driver gets 72 back. Making room in a different lane's queue changes the outcome. |
| [Teach it a sensor from one read](test/shadow/README.md) | The same query gets 3A or 54. Only the earlier recording changes. |
| [Disconnect both hosts](test/ring/README.md) | Two simulated chips translate messages for 254 hops on different clocks. Flip a bit and the message stops after one. |
| [Follow six protocols at once](docs/experiment.md) | All six replies start on the same tick. Break one input and identify which lane stays quiet. |

[Tour the experiments](docs/trials.md) · [Browse 330 worked examples](docs/catalogue.md) · [Follow a byte through the chip](docs/guide.md) · [Read the design decisions](docs/method.md)

## Verification

From the extracted folder with Python 3.10 or later, replay the captured pins or check the complete release.

```sh
python3 -IB test/react/case.py
python3 -IB ci/verify.py --replay
```

The [REACT proof](test/react_engine/README.md#prove-one-transition) checks one execution tick for every possible table. Each of six deliberately broken versions must fail it.

For a fresh run, start with the [engine tests](test/react_engine/README.md), [full wrapper simulations](docs/verification.md), [isolation proofs](test/isolation/README.md) or [routed delays](timed/README.md). The [verification guide](docs/verification.md#choose-a-check) distinguishes stored results from fresh checks.

## Physical design

[Open the floorplan](docs/physical.md) or choose **Interactive → Layout** in the extracted guide. Select a memory to follow its wires. Switch to **GDS** to see the routed layers.

[Layout](physical/tt_um_ianchan2_proto.gds) · [LEF](physical/tt_um_ianchan2_proto.lef) · [Netlist](physical/gates.v) · [Rebuild instructions](hardening/repair/REBUILD.md) · [Tool versions](docs/hardening.md)

Check the commit on the [custom GDS precheck](https://github.com/ianchan2/atlas/actions/workflows/gds.yml) and [independent rebuild](https://github.com/ianchan2/atlas/actions/workflows/atlas-rebuild.yml). The [physical report](docs/physical.md) explains the SRAM power connections, timing checks and stock Magic DRC result.

[Host interface](docs/host.md) · [Pin map](docs/lanes.md) · [History](docs/history.md) · [Credits](docs/credits.md) · [Notice](NOTICE) · [Apache 2.0](LICENSE)
