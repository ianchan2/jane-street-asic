# Six listeners, twelve rates, one reply edge

Give each lane a different clock to follow. Change those rates on the next message, without changing any host parameter. The first shared reply starts at tick **199208**. Five dedicated outputs fall and F starts driving its open-drain pin low.

At 60 MHz each peer picks a bit time W of 24, 32, …, 112 clocks. It starts at t with one low training pulse W ± 3 clocks wide. At t + 2W the peer sends eight data cells and returns high. A, C and E take the high bit first. The other lanes take the low bit first.

Each lane returns the received byte to the host. At t + 12W it starts a one-cell low pulse and sends the byte XOR a lane constant in the opposite bit order. Inputs use UI3, UI5, UI7, UI6, UIO1 and UIO3, respectively. Outputs use UO1, UO4, UO6, UO7, UO5 and UIO5.

## Where the timing comes from

[The compiler](rates.py) emits a row of two-instruction tests. TAKE holds seven clocks and a branch that falls through costs one. Each pair therefore tests a different opening, eight clocks apart. The first high lands in the receiver for the corresponding W. A taken branch pays an extra clock. The compiler includes that clock and the different synchronizer depths on UI and UIO. The first data sample sees the middle of cell zero. Even an all-zero byte needs no further transitions to recover the reply period.

The fixture offsets the six input starts to align the replies. They are independent clocks in the sense of different incoming bit periods. There is one chip clock. The external intervals are integer multiples of that clock. Intermediate unsupported widths can map to a nearby rate. The two refusal tests use widths 16 and 120. Refusal returns zero and leaves the output idle.

## Reproduce

Run from the repository root. The first command uses the saved capture. The second emits the exact programs. The other commands require [the simulator setup](../../examples/extensions/README.md#fresh-simulations).

```sh
python3 -IB test/pace/case.py
python3 -IB test/pace/rates.py
work=$(mktemp -d)
python3 -IB test/pace/case.py --kit "$KIT" --out "$work/paired"
python3 -IB test/pace/case.py --rtl --seed 1203 --out "$work/new"
```

The [pin checker](case.py) scores 216 replies across 36 rounds, including uniform bytes and up to three ticks of input boundary displacement. It checks all 23 nonserial output bits every clock, reads each result and polls again for duplicates. Removing the first reply edge on any lane must fail. The saved 372,984 samples match RTL and functional gates.

### Sweep all byte values

With Verilator 5, Make and a C++ compiler, run `python3 -IB test/pace/sweep.py`. The [independent C++ driver](sweep.cpp) loads the same image through the serial pins and checks all 256 values × 12 rates × 7 training offsets on each lane. The data cells in this sweep are regular. The other lanes use correlated values and cyclic rates. This covers each lane's marginal combinations, leaving combinations across lanes open.

The two-state wrapper with the [lab memory](../../examples/lab_memory.sv) returned 129,024 replies in 99,717,620 clocks. Count that separately from IHP and gate measurements.

## After routing

A common clock does not make the outputs change at the same instant. I replayed the 372,984 clocks on the committed gates with the [routed delay model](../../timed/README.md). All 36 groups started on their predicted tick. The following delays in picoseconds were the same in each group.

| A | B | C | D | E | F output enable |
|---:|---:|---:|---:|---:|---:|
| 1,943 | 1,882 | 2,946 | 3,018 | 2,547 | 2,536 |

B moved first and D last, **1,136 ps apart**. Over the whole capture the widest spread within any tick was 1,136 ps. The output edges here are at the block boundary. Package, board and pull-up delays are outside the model.

Run `python3 -IB test/pace/propagation.py` to check the [transition log](edges.gz) and [measurements](timing.json) against the saved pins. With the same IHP models and Icarus on PATH, add `--kit "$KIT" --out "$work/delayed"` to regenerate the delay simulation. The hosted replay uses the saved log.
