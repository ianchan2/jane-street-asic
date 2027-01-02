# The experiments behind Atlas

[The two-clock reply](../test/react/README.md) · [Architecture](guide.md) · [Verification](verification.md) · [Layout](physical.md)

## The driver said it worked. Did it?

I had an Analog Devices driver write **D6** to a register over SPI. The call succeeded. I read the register back and got **72**.

That’s exactly what I wanted. A write has to update the register on A and tell B to send a UART event. I had blocked B and filled both event slots. Atlas refused to change the register if it couldn’t also report the change. I let B catch up and tried again. This time I got **D6**.

[Follow the six transfers](../test/adc/README.md) or [read the assembly](../test/adc/A.asm). The unmodified driver routines exercise four AD7124 registers with fixed upper bytes. Changing one address bit [fooled the original CRC check](../test/adc/README.md#a-write-that-fooled-the-crc). The corrected program checks the clock as well. In the same simulation the host changed lane F while the other five stayed on duty.

## Teach it a device by showing it one read

I played a recording of an I²C sensor answering **3A** hex. Then I took the sensor away and asked for the same address. Atlas answered **3A**. I rebooted with the exact same program, showed it a different recording and got **54** instead.

[Compare the two runs](../Atlas.html#shadow). Lane C learns addresses and lane F learns answers. Eight devices fit. Both lanes run while the host is idle. Every query after the lesson is identical in the two runs. Only one signal changes, the output enable that pulls SDA low. This [one-byte experiment](../test/shadow/README.md) uses recorded digital inputs and simulated chips.

## Change one service with five others running

Two separate AI sessions programmed Atlas using an instruction manual, an assembler and [eight new wire specifications](../test/round/spec.md). Neither saw the test traffic. The first eight programs passed all 64 interactions, then 64 more from a [second implementation](../test/round/rematch.py).

One lane changed programs eight times in a single boot. Meanwhile the other five kept answering SPI, UART, I²C, Manchester and pulse-width requests. I left the sixth lane idle in a control run. **All 19 neighboring output and enable bits matched for 714,400 clocks.** [Three external decoders](../test/round/decoder.md) checked the first run's SPI, UART and I²C exchanges.

[Try a program of your own](../test/round/README.md#how-to-try-it) or choose from [330 worked examples](./catalogue.md). The examples include individual messages, paired programs and device interactions. Several use the same protocol.

```sh
python3 -IB test/shadow/case.py
python3 -IB test/round/case.py
```

These commands replay saved results from the project root. See [verification](./verification.md#further-matched-simulations) for fresh simulations.

## One byte, two protocols

An Analog Devices driver writes **41** hex to a simulated stepper register. I change the program on lane F. It takes a request on UIO3, writes **44** and answers on the original pin, UIO5. Then I roll back the code and ask the original driver to set bit 3.

**What does it write?** If the chip kept the new byte, the answer is **4C**. If the old value survived, it’s **49**. If it started at zero and nobody wrote to it, it’s **08**.

[All three cases](../test/bridge/README.md) run on the same circuit. The live run gives **4C**. Changing one bit in the replacement program gives **49**. Starting with an untouched register gives **08**. The first two programs even return the same immediate reply. You have to ask the driver again to catch the mistake.

Use the Python client to replay the recorded pins from the project root with Python 3.10 or later.

```sh
python3 -IB test/bridge/case.py
```

The [C driver](../test/interop/README.md#put-the-vendor-driver-in-the-loop) also ran against live simulations. Each lane has a sequencer and [two 256-word program banks](./guide.md). The host [pauses and replaces](./host.md#replacing-one-program) an unlinked lane between jobs. Rollback restores its code. The eight private bytes stay put.

## What did the other five do?

They answered **40 requests** while the host was busy loading the replacement. All 19 of their output and enable bits matched the quiet run for 305,164 clocks. The five programs each measure an incoming pulse to choose one of twelve possible bit rates. The host queues the jobs in advance.

Give that same [rate detector](../test/pace/README.md) to all six lanes. Start the slower requests earlier and every reply begins on the same tick. With [routed delays](../test/pace/README.md#after-routing) the six edges were 1.293 ns apart from first to last. [Inspect the six traces](../Atlas.html#pace) or [edit a lane](../Atlas.html#bench) in the offline guide.

![Six different input bit periods in green. All six replies in orange start at clock 310290.](./rates.svg)

## What if the host leaves?

[Connect two copies](../test/ring/README.md) of the chip and run them on different clocks. Three pairs of lanes per chip translate between Manchester, UART and pulse widths. After setup both hosts stay quiet. Two injected bytes travel 254 and 170 hops. Flip one bit of the next message and it stops after one hop. Send it again and it completes all six.

[Follow the last byte](../Atlas.html#ring) in the viewer. Each transmitter adds 37. When the next addition gives zero, the conversation ends.

![Six transmissions from two simulated chips. Each row begins at its own strobe.](./relay.svg)

## Try something Atlas was never built for

- [Turn a recording into an I²C target](../test/learn/README.md). One 243-word program handles 11 recorded requests from seven device families. Queue a new answer without changing the program, then read it at a different speed.
- [Teach a format from two examples](../test/infer/README.md). The host compiler gets only the chosen bytes and edge times. With a known family and clean examples it recovers the parameters and compiles a program. Give it an ambiguous recording and it refuses.
- [Listen to six rangefinders](../test/field/README.md). Six receivers run concurrently. The test covers six packet formats sharing UART. It includes 39 accepted samples and 15 rejected ones.

- [Change the wire format](../test/draw/README.md). A programmer who never saw the requests wrote a compiler for one new register protocol family. The first version handled 1,152 profiles in the two-state simulation. One group of six also ran on RTL with IHP SRAMs and on functional gates.
- [Carry a value between real buses](../test/continuity/README.md). Write 35 over I²C, change to HDQ, let an external client compute a new value from the pulses and read F4 back over I²C.
- [Feed it actual recordings](../test/recordings/README.md). Atlas reads a digital caliper and humidity sensors from logic-analyzer samples. Check the answers against independent decoders, including the cases they could not finish.
- [Fill the queue](../test/spill/README.md). A burst loses three events. A three-word program on a spare lane saves all twenty. At 25 events all the bytes come back, but the last response misses its deadline.

## Six different protocols at once

These [six programs](../examples/extensions/mixed/six.asm) run SPI, UART, I²C, quadrature decoding, Manchester transmission and MDIO concurrently.

In the [90 MHz functional gate simulation](./experiment.md), all six output changes fall on [tick **214342**](../Atlas.html#signals). Repeat the test with a bad stop bit and the UART stays silent. The other five lanes [match the control](./experiment.md#take-one-away) for **22,672 clocks**, including their output enables.

![All six pins change in the first trial. B stays high in the second and A stays high in the third.](./simultaneous.svg)

### Change one lane

Lane B [switches protocols on the same pin](../examples/extensions/switch/README.md). It rejects a damaged update and keeps answering UART requests. A valid 31-word program turns it into a Joybus ID responder. The host then restores UART without rebooting.

### Try a new protocol

The [FlySky iBus temperature sensor](./challenge.md) was chosen after the hardware was frozen. The 111-word program and its timing predictions were fixed before the 15 test polls were revealed. In simulation the sensor answered seven and correctly ignored the other eight. When a second lane sent 390 UART frames, every sensor output edge stayed on the same clock.

The [Delta exercise](../test/delta/README.md) changes the job on F while five UARTs run. The programmer saw the rules for a contact bank but none of its 20 requests. A 29-word replacement sent nine changes, suppressed four repeats and rejected seven bad strobes. All 19 neighboring output and enable bits matched the control for 311,491 clocks.

Try it from the extracted folder with Python 3.10 or later. The first command checks recordings from one boot with rejection, replacement and rollback. The second checks the contact bank against an idle control and an earlier host read.

```sh
python3 -IB examples/extensions/run.py switch
python3 -IB test/delta/case.py
```

To change the program yourself, [edit the SPI clock and bit order](./peripherals.md#edit-an-spi-controller), assemble the image and load it into an RTL simulation with Icarus. Then try the [thermocouple reader](../test/max31855/README.md). Changing one instruction can preserve every returned byte while raising a false alarm.

## How to inspect a trace

A pull-up can hide the moment a lane releases a pin. I [checked the output enables](./verification.md) alongside the pin levels. All results come from digital models. No fabricated chip was tested. The [90 MHz timing result](./physical.md#at-90-mhz) applies to the block.

### Compare the three traces

In [Interactive → Protocols](../Atlas.html#signals), find **Six lanes** in the **Capture** menu. Select a trace and press **−1** and **+1** to step across the marked clock. The programs are identical in all three trials.

| Capture | Tick | What changes at the marker |
|---|---:|---|
| Six edges | 214342 | All six pins change. B starts a UART reply by pulling PAD4 low. |
| A bad stop bit | 237686 | After a bad stop bit, B suppresses its reply. PAD4 stays high. |
| Change one bit | 261606 | B replies normally. A different SPI command changes the first reply bit on A, so UO1 stays high. |

The [routed delay model](../timed/README.md) puts 1,369 ps between the first and last transitions at tick 214342.

### Check the result

From the project root, check the saved functional and routed results with Python 3.10 or later.

```sh
python3 -IB examples/extensions/run.py mixed
python3 -IB examples/extensions/run.py switch
python3 -IB timed/extend.py switch --saved
```

- **Six lanes.** Look for `mixed saved 360000`. Under `windows`, the `lanes` entries for `control`, `bad_stop` and `one_bit` should be `ABCDEF`, `ACDEF` and `BCDEF`.
- **Protocol switch.** The second command checks 568,544 clocks of functional gate simulation. The third checks [routed delays](../timed/README.md#did-the-edges-move) and prints `switch PASS 5576 transitions`. During rejection, installation and rollback, all 218 nonserial transitions in each window match the quiet run to the picosecond.

The [isolation proof](../test/isolation/README.md) covers each unlinked target on all eight pin maps. It assumes matching peer state, inputs and memory responses. The received address matters. A [two-bit error](../test/isolation/README.md#a-reachable-check) can preserve parity and pause A instead.

Run `python3 -IB ci/verify.py --replay` in a clean checkout for the [full replay](./verification.md). [Read the pins](./inspection.md) or [compare response times](../Atlas.html#trace).

For a fresh check of instruction timing, [compare a queued lane with a Python model](../test/lockstep/README.md) on every clock. The [verification guide](./verification.md#choose-a-check) distinguishes saved observations, new simulations and formal proofs.
