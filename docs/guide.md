# A lane of its own

One way to handle a serial port is to ask a CPU to return to it every few microseconds. Add a second port and the scheduler has to honour both appointments. What if two edges need a response on the same clock?

Atlas gives each port its own instruction stream. All six can issue instructions on the same rising edge. The host chooses the programs and supplies work. It can leave the timing to the lanes.

![One lane, from its two sources of work to the pins and the next consumer](lane.svg)

## A second use for the private bytes

On A, [REACT](isa.md#transition-table) uses the same eight bytes as a 16-entry table. Read the old state from the output registers. Join it with the synchronized input bits to address the table. One nibble selects all three next outputs and whether to record a bit. The input synchronizers still cost two clocks. The branch and refill delay disappears. The timer and deadline circuitry bound the listening window.

You give up ordinary use of those eight bytes while the table is resident. State bits appear on the dedicated output wires. [Follow a reply](../test/react/README.md) or [teach the chip eight behaviors](../test/observed/README.md).

## Follow one byte

Here is the [sender on F](F-old.asm), taken from the [six-lane image](../examples/before.asm). Its job takes one byte. The host pauses F and queues `96` hex. F needs one input and room for one result. Each queue holds eight entries. Here the host steps F explicitly, both before and after the swap. That lets it check the new code before F drives a pin.

The first word issues two clocks after launch. `X_PAYLOAD` copies the input into X. `XORI 0` leaves it alone. `RX_X` copies X to the result register and `TX_X` copies it to the shifter. The two copies serve different readers.

| Clock from launch | What changes |
|---:|---|
| 2–5 | The lane prepares the result and the shifter. |
| 6 | F pulls UIO3 low to frame the byte. |
| 10, 14, …, 38 | Eight SENDs put the high bit on UIO5, then shift left. |
| 42, 43 | F releases the data line and then the frame line. |
| 44 | HALT makes the result available to the host. |

Both pins use open drain. The first bit of `96` is one, so the receiver sees the pull-up. Change the operand to 255 and the first bit is zero. F now drives the line low. The host reads `69` and a pin observer decodes the same byte.

## Change the program

Each lane owns a 512 × 16 SRAM with two halves. It executes from 256 words. In this experiment F is already isolated. Its queues are empty and the host has paused it. If F were linked to a neighbour, disconnecting the route would first require draining the ordinary lanes and releasing service ownership. See the [replacement conditions](host.md#replacing-one-program). The host serially fills the other half and checks every word on readback. The device checks the complementary stream and a checksum of what it read. A successful close selects the new half. F stays paused while its former program remains available for rollback.

There is a reason to check both the checksum and the echo. A test flipped one bit in a program and its matching complement. The device refused the pair. Recompute the checksum for that wrong program and the device accepts it. The host still sees a different image. It must keep F paused and roll back.

Changing banks restores code alone. The eight private bytes in F survive the switch. A new program must either understand them or initialize the locations it uses. A cold reset or Tiny Tapeout deselection ends the session and requires a fresh load.

## Keep the other appointments

During the change, A through E each send a series of pulses, wait for a different input and resume. We arranged for the five responses to land on the first write bit, the midpoint of writing, the first readback bit, the midpoint of readback and the first checksum bit.

In the [recorded experiment](inspect.html), UI7 rises at clock 16,459 of the transfer. The synchronized input reaches C two clocks later. Its WAIT succeeds. At 16,462 the next instruction pulls UO6 low. We see that edge at precisely the same clock when the host stays quiet.

This works because F owns the memory being written. The host never borrows C's fetch port. The tradeoff is six separate memories and a fixed maximum program size per lane. F cannot lend its spare words to C.

## Connect the lanes

A successful job publishes its bytes together. A route can move them into another lane as its queue drains. A lane can also wake on a pin edge or a periodic event. A local sink can discard ordinary results while preserving errors for inspection. This makes a small pipeline possible without a host transaction at every stage.

Queues have limits. If an event arrives while its pending slot is blocked, Atlas keeps the old event and records an overrun. A stopped downstream consumer can stall an entire chain. Route equal-sized jobs unless the receiver deliberately regroups bytes.

A job can have a deadline. With a limit of eight clocks a terminal at eight succeeds. At nine, the lane idles its outputs, discards staged results and reports fault 5. A pin transition that already reached a peripheral cannot be recalled. After an uncertain write, check the peripheral before retrying.

## Choose the timing mechanism

- Use a counted PIN or SEND for a known interval. A branch that redirects fetch costs one extra clock.
- Use CAP when the value and its triggering edge belong to the same sample. STAMP immediately afterwards saves the match time. A Manchester receiver can use each transition to schedule its next sample.
- Use a codec operation when bits determine the next symbol. The [USB example](usb.md) combines a programmed polynomial with a software rule for inserting bits.
- Use the 64-entry [trace recorder](host.md#fetching-a-trace) to find the first point at which a lane saw something unexpected. It records changes and elapsed clocks on selected signals.

The clock sets the size of one step. The program determines how many steps a bit takes. The host link, queue depth, available pins and external line interface can each limit the sustainable rate.

## Which part belongs in hardware?

Suppose a peripheral uses the CRC-8 polynomial `D5` and we have a one-bit step for `07`. We can still get the right answer. When the outgoing bit differs from the input bit, the step needs to XOR the register with `D5` instead of `07`. Do the fixed step, then correct it by XORing `D2` on that branch.

The correction works. It makes the number of clocks depend on the data, which is inconvenient in the middle of a bit stream. We added a programmable step, CRCP. Load `D5` into the high byte of the polynomial register and issue eight steps, one for each bit.

Run `python3 -IB test/checksum.py` for a [one-byte comparison](../test/checksum.py). The instruction model assembles both programs and compares all 256 answers with polynomial division.

| Program on A | Words | Busy clocks |
|---|---:|---:|
| Fixed step with a conditional correction | 139 | 84–126 |
| Programmed step | 14 | 15 |

The longer program is one implementation. The point is that the short one takes the same time on every input. That makes it easy to put a checksum step between two transitions.

For clock recovery we made the opposite choice. [A 30-word receiver](verification.md#a-limit-worth-reproducing) finds a fresh reference on each Manchester symbol using ordinary input and timing instructions. We kept that policy in the program so the next receiver can have a different one.

[Assembly and pin map](lanes.md) · [Encoding and timing](isa.md) · [Host commands](host.md) · [Test cases](verification.md)
