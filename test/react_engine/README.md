# Does REACT apply the right action on each clock?

Run from the repository root with Python 3.9+ and Icarus Verilog on PATH.

```sh
python3 -IB test/react_engine/run.py --control
```

The [runner](run.py) needs only the Python standard library, `iverilog` and
`vvp`. Use `--bin DIR` to select a tool directory or `--engine FILE` to test
another engine source. Compilation and the optional mutation use temporary
files. The ordinary run leaves out the mutation.

## A small example that distinguishes edges from levels

Lane A starts at dedicated output value 1 with RX zero. Program the 16
actions as `FEDCBA9889ABCDEF`, with address 0 at the right. Start with UI3
high and issue three adjacent words `0A03 0B00 0A01`. Drive these seven
already synchronized samples in order.

| Tick after START | UI3 | UI4 | Expected action | Output | RX |
|---:|---:|---:|---|---:|---:|
| 2 | 1 | 1 | Hold on stale high | 1 | 0 |
| 3 | 0 | 0 | Hold | 1 | 0 |
| 4 | 1 | 1 | Address 3, action C, capture UI4 | 4 | 1 |
| 5 | 0 | 0 | Hold | 4 | 1 |
| 6 | 1 | 0 | Address 8, action 8, capture reply | 0 | 2 |
| 7 | 1 | 1 | Hold on stale high | 0 | 2 |
| 8 | 0 | 0 | Hold | 0 | 2 |

The one-tick middle word must sample immediately. Under `--control`, the
runner first requires a clean pass. It then changes the rising-edge test to
a high-level test in a temporary copy of [engine.v](../../src/engine.v).
The first mismatch must occur at tick 2 of this example, with output 4
and RX 1. A compiler failure, unknown value or different mismatch fails
the control.

## Coverage and assumptions

The [bench](bench.sv) instantiates the six engine configurations in
[project.v](../../src/project.v). It supplies synchronized samples and a
one-cycle instruction memory. The DUT selects the read addresses. Unrequested
memory responses become unknown. The model uses the programmed words,
unpacked four-bit actions and prior expected outputs. It schedules samples
by counting forward through the requested duration. No internal RTL state
is read or forced.

* Each lane checks HALT with one and two bytes left and rejects words
  `0001`–`07FF`. B through F must also reject every word `0800`–`0FFF`.
* A runs all 2,048 REACT words once in the sweep, covering four modes,
  both capture sources and every duration from 1 to 256. Its 32 jobs
  each contain two runs of 32 adjacent words separated by NEXT.
  The 263,168 ticks include holds. The bench requires each combination
  of mode, capture source, address and action capture-enable to be reached
  on an eligible sample during this sweep. Xorshift32 with seed
  `95D04E61` supplies new table contents per job and new pin levels per tick.
* Each action table is programmed by eight LDX/PSTORE jobs. The bench
  checks private bytes through PLOAD after a local abort and a global park.
  Other programs check WAIT at polls 64 and 65, an eight-tick deadline
  with HALT on either side or REACT still active, fall-through at word 255,
  and the watchdog interrupting the final REACT sample at tick 65,536.
* The bench compares PC and instruction at the expected sample, stage,
  done and fault before the clock, then busy, dedicated outputs, RX, X,
  bidirectional data and enables after the clock. One sweep program
  pattern holds an open-drain output active through both runs.

This is an [engine timing](../../docs/lanes.md#job-timing) test.
It does not exercise the external synchronizers, physical pin mapping,
assembler, queue, host protocol or routed timing. The word sweep covers
the encoding space with selected histories and tables. It cannot prove
behavior for every possible state and input sequence.

## Prove one transition

Run `python3 -IB test/react_engine/prove.py --verbose` from the repository root with Yosys on PATH. The [proof](prove.py) checks one lane A issue for every REACT word, 64-bit table, output state, RX and synchronized input pair. It assumes a busy, valid issue with no clear, park or prior overflow, a first or in-range repeat tick and a consistent deadline counter. An independent calculation checks address selection, capture or hold, UIO drive, table preservation, timer, successor fetch and fault handling. A trace from clear exercises all four modes. Six edited RTL copies must each produce a counterexample at the specified edge. This checks the engine in isolation. It leaves general reachability, SRAM contents, the queue and pad timing outside the proof.
