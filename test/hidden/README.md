# What if I disconnect two wires?

[The first experiment](../observed/README.md) gave the compiler the entire state of a machine. I took the same eight models, covered two wires and turned the remaining one into an active-low alarm. It goes low when the original state reaches four or more.

For example, a thermal monitor starts at 1. Each overload adds two. Send one overload and the alarm stays high. Send another and the alarm goes low. Twice the chip sees **high alarm, incoming 1**, yet the correct responses differ. A table indexed by those two bits alone cannot work.

## Ask a different question

I gave the [learner](../../tools/atlas_identify.py) a reset button. It can try a sequence, reset and try another. It knows the clock, which wire to drive, and that the target is deterministic with at most eight reachable states. It reads the alarm at reset and after every bit. It never sees the original state number.

1. Starting from reset, try every six-bit continuation. All shorter continuations appear at the start of those runs.
2. Do it again after a 0 and after a 1. Two histories that always give the same current and future answers share a state. Give each new state a number and repeat for its two successors.
3. Put the alarm in the low bit of the state number. Pack each pair of successors into a single byte. Load those bytes on A, then send a new 2,048-bit stream without any more host instructions.

Six bits suffice under the stated limit. Group states by their current answer. If both alarm values occur, there are already two groups. Each extra step either splits at least one group or leaves every group stable under both inputs. There can be at most six splits before all eight states are separate. If every reachable state has the same answer, one state already suffices.

The [counter test](boundary.py) shows why five bits can miss a difference. Count consecutive ones up to seven and report the parity of that count. Starting at zero or two gives the same answers until six more ones arrive.

The price is up to 1,088 resets and 11,136 input ticks, excluding reset time. This is active probing on a host. The chip executes the learned rule. The replacement uses UO1 for its reply and UO2 and UO3 for its own state. Those two outputs must be free and will toggle.

## Which distinctions mattered?

| Original device | Distinguishable states | Resets | Input clocks in training |
|---|---:|---:|---:|
| Thermal exposure | 8 | 1,088 | 9,600 |
| FIFO warning | 8 | 1,088 | 10,368 |
| Gray encoder | 8 | 1,088 | 9,600 |
| Serial sync | 7 | 960 | 8,832 |
| Contact dwell | 2 | 320 | 2,304 |
| Frame parity | 8 | 1,088 | 9,600 |
| Inspection conveyor | 8 | 1,088 | 9,216 |
| Rotary scales | 8 | 1,088 | 9,472 |

The contact model keeps track of age and level. Once I can see only the level, recording the age buys me nothing. The alarm on the serial detector also hides a distinction.

For each device, a [separate check](case.py) walks the original model and the compiled eight bytes together. It follows both possible inputs from every reachable pair and compares the reply. All eight agree for every input sequence in this model. I flipped the reply bit at each reachable address in turn. All 114 edits failed. One error in the FIFO warning table takes seven inputs to expose. Its shortest witness is **1110000**. This argument covers the tables. It assumes the machine starts in its reset state and gets one bit per tick.

The original devices came from a separate AI session. I designed this follow-up after seeing them. The probes and expected answers use the same models. The [learner](../../tools/atlas_identify.py) receives only query results, in the same Python process.

The RTL and functional gate runs match for all **508,230 clocks**. The wrapper test uses the earlier exam streams in reverse order. It checks each of the 16,384 replies on UO1 two ticks after the corresponding input, checks the last byte through the queue and runs five other lanes during the trials. Changing reply 0, 255, 256 or 2,047 on each exam must fail at that exact position. These are new sequences on known devices. [Four new devices](../fresh/README.md) test the same learner against a fresh set of rules.

## Two ways to lose

**No room.** An alarm that fires after seven consecutive ones has eight states. Seven have the same output. Only four distinct state numbers can end in 0, so the compiler refuses it.

**A convincing wrong answer.** A [nine-state device](boundary.py) first raises its output after eight clocks. Every short probe says 0. The compiler builds a constant-zero machine and gives the wrong answer at tick eight. It has no way to establish the eight-state limit by probing alone.

## Try it

Run from the root. The first command repeats learning and checks the tables, both limits and saved pins. The second uses Icarus and the [IHP models](../../examples/extensions/README.md#fresh-simulations).

```sh
python3 -IB test/hidden/case.py
python3 -IB test/hidden/case.py --kit "$KIT" --out "$(mktemp -d)/hidden"
```

To try a different responder, give `identify` a function that takes a binary string and returns the reset bit followed by one output per input. This one remembers the previous input and reports whether the new bit matches it.

```python
from tools.atlas_identify import identify

def repeat(bits):
    return '1' + ''.join('1' if a == b else '0' for a, b in zip('0' + bits, bits))

program = identify(repeat).compile(2048)
print(program.table.hex())
```

Use the [same loading procedure](../../docs/react.md#run-the-bank) as the wheel example.
