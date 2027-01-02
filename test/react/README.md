# Can a new wire rule answer on time?

The device on the other end samples our reply three clocks after a strobe. The first implementation gets the byte right. Watch what happens on the wire.

![Five consecutive zeros at six clocks per bit. Branch responses miss all five deadlines. Table responses meet them.](reply.svg)

[Rebuild the plot](figure.py) from two windows of the same boot. Each column is a core clock. A rising UI3 marks the incoming UI4 bit. The dots show when the peer reads UO1. The peer and chip use a shared clock in this digital test. Pad delay, jitter and setup time would consume some of the one-clock margin.

## A rule neither implementation gets for free

Start high. Remember the run of preceding ones. Toggle the reply on a zero unless it follows exactly one 1. On a one, toggle only if it follows exactly one 1. Three consecutive ones end the message and force the reply high. The sender inserts a zero after each pair of ones in the payload and ends with 0111.

[The branch version](baseline.asm) uses six states in 30 words. CAP samples on a rising edge. J1 chooses a path. The zero path writes and jumps, the one path writes and falls through to the next CAP. Counting from the input sample, the reply arrives at +4 or +5, including two ticks of input synchronization.

[The table version](case.py) remembers the same six states on the three output bits. The low bit is the reply. The top two bits count consecutive ones. The incoming bit selects one of two actions for that state. All three outputs change together at +2. The [table compiler](../../tools/atlas_react.py) builds the eight private bytes, their setup code and the run page. The table version spends extra words and eight jobs on setup. It also needs a fixed listening window. The delimiter returns it to the initial state. The branch program halts as soon as it sees the delimiter.

## Find the first failure

The test uses eight messages per setting, including odd and even lengths. Together they cover all twelve reachable state and input pairs. Each group contains 136 symbols and 72 expected output changes.

| Lane A program | Clocks per symbol | What the peer sees |
|---|---|---|
| Branch | 8, 6, 5 | All messages complete. At each setting all 72 changes are still late at +3. |
| Branch after rollback | 4 | A zero can take five clocks to rearm. The second zero is missed. POP still returns the expected 07 for this message. |
| REACT on rising UI3 | 8, 6, 5, 4, 3, 2 | All 816 replies match at +2. At two clocks the peer reads the previous reply while the next sample is in flight. |
| Same edge rule | 1 | The high ticks merge into one strobe. The chip sees just one bit. |
| REACT each clock | 1 | Eight bursts of 2,048 bits. All 16,384 replies match at +2, including the seven word boundaries per burst. |

The final mode drops the strobe and needs a shared bit clock and known start. At 60 MHz it consumes one new bit every 16.7 ns. A round trip still takes two clocks. This mode cannot replace an asynchronous receiver. The checks use an independent string-history oracle for the reply and state, with no feedback from the simulator to the stimulus.

## Keep five neighbors busy

The host pauses A, transfers and checks a 512-byte replacement, runs setup and later restores the original code. The eight-byte table survives rollback. The original program ignores those bytes. During the transfer the other lanes complete eight groups of UART, I²C, Manchester and two pulse exchanges. Those services run during the trials too.

Across **539,656 clocks**, 18 neighboring data and enable bits match the control with A idle. A separate schedule checks each expected peer response. The host checks the reply headers, program echo, result bytes and rollback. A correct POP alone would miss the four-clock failure.

## Reproduce

Run from the project root with Python 3.10 or newer. The first two commands use saved digital captures. The third checks the engine against a separate synchronous model in [Icarus](../react_engine/README.md). The last command builds both full-wrapper simulations using the [IHP model directory](../../examples/extensions/README.md#fresh-simulations) and a fresh output path.

```sh
python3 -IB test/react/case.py
python3 -IB test/react/figure.py --check
python3 -IB test/react_engine/run.py --control
python3 -IB test/react/case.py --kit "$KIT" --out "$(mktemp -d)/react"
```

The silicon interface, the setup jobs and the peer protocol are distinct. [Try the same instruction on a wheel encoder](../../Atlas.html#table) or [write another rule](../../docs/react.md).

## Does the old chip behave that way too?

The main comparison runs both programs on the new design. To check the starting point separately, use the [previous release](https://github.com/ianchan2/atlas/tree/946a542570e711d1edc2cf3977e4ec5d98d8ece3) as the first argument to [earlier.py](earlier.py).

```sh
python3 -IB test/react/earlier.py /path/to/previous/atlas --kit "$KIT"
```

The script verifies the old source and gate digests, regenerates the input up to the replacement and compares every sampled pin. **286,100 clocks** match on the old RTL and gates, including the late replies. This checks the old branch program on the old chip. A different program might do better. The next program uses an instruction that the old chip cannot execute.
