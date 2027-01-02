# Teach a lane from a recording

I gave the host a bit stream and three output wires. I left out the circuit that produced them. Could the same lane stand in for a thermal warning device, a conveyor and six other machines?

A separate AI session wrote [eight synthetic devices](models.md) without seeing Atlas, its tests or its compiler. I fixed the RTL and the [learning function](../../tools/atlas_react.py) before getting the models. The generator produces both the lessons and the exam. The compiler receives only the lessons and a duration.

## What one example tells us

Suppose the three wires show 001. I send a 1 and the wires change to 011. That gives me one fact. When the state is 1 and the input is 1, the next output is 3. Write that value in row 3 and keep reading.

There are eight possible outputs and two possible inputs. This works only when those three wires expose the entire state. Every lesson begins at 001. Learn one next output for each of the sixteen combinations. Refuse to load anything if a row is missing or two observations disagree. A device with a hidden counter can fool the learner if its lessons never expose the conflict.

## Change the device, keep the hardware

The [test](case.py) starts one chip with five background services and a HALT on A. For each new device the host pauses A, checks a replacement program over the serial interface and runs eight setup jobs. The table is now in the private bytes on A. The host sends the run command and supplies no further instructions during the 2,048-bit burst.

The input is sampled once per clock. Beginning two clocks later, we compare **all three wires on every tick** against the device model, then read the last eight low bits from the result queue. Roll back the program, overwrite all eight table bytes with the next setup and try the next device.

| Observation | Scope |
|---|---|
| 448 lesson ticks per device | Ten synthetic reset-aligned recordings per device. |
| 16,384 exam ticks | Eight unseen sequences of known transitions. All 49,152 output bits match. |
| 32 deliberate errors | Changes in the first tick, the last tick and both sides of an instruction boundary were detected. |
| 16 rejected lessons | One contradictory example per device and the same incomplete one-row example in each trial. |
| 514,374 wrapper clocks | One boot with all eight replacements. The other five services answer a separate set of requests on fixed schedules. |

These recordings are digital examples. The host knows the initial state, sampling clock and pin order. It learns the transition table. It cannot infer the pin map, discover a clock, recover missing states or promise a particular analog input rate.

## Repeat it

The first command replays saved observations. The second uses [IHP models](../../examples/extensions/README.md#fresh-simulations) and Icarus to run the RTL and functional netlist.

```sh
python3 -IB test/observed/case.py
python3 -IB test/observed/case.py --kit "$KIT" --out "$(mktemp -d)/observed"
```

To try your own recordings, pass pairs of binary input strings and corresponding octal output strings to `learn(lessons, 2048)`. Use [the same setup sequence](../../docs/react.md#run-the-bank) as the wheel example. Change the exam inputs as well as the expected responses.

What if you can only see [one wire](../hidden/README.md)? Resetting the device gives the host a second way to learn its behavior.

[When do all three wires settle?](settling.md) With typical routed delays at 90 MHz, the last changing reply bit arrived at most 1,989 ps after its output clock edge. That left at least 3,566 ps before the falling sample.
