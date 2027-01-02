# When are all three reply wires ready?

[Replay the eight exams](README.md) with the [routed timing model](../../timed/README.md). Every input keeps its original clock index. We change the bench clock from 60 to 90 MHz and append 12 reset clocks. This also speeds up the five peer schedules in real time.

The functional reference contains 16,384 three-bit replies. Of these, 14,023 change at least one wire and 1,383 change all three. For a changing reply, measure the last change on UO[3:1] after its rising edge and the time left before its falling sample. The input was sampled two rising edges earlier. Skew measures the time between the first and last change in the same reply. Repeated digits have no edge to time.

At 90 MHz the last changing reply bit arrived **1,989 ps after the output clock edge**. That left at least **3,566 ps before the falling sample**. Including the two-clock pipeline, the longest observed interval from the input rising edge to the last changing reply bit was 24,212 ps. The latest transition among all 24 wrapper outputs during a high phase came at 3,063 ps. The final deselect cleared the serial reply 1,522 ps after the falling edge.

The [results](settle.json) give those extrema by device, with zero-based ticks. The full check compares all 24 outputs at every fall and 11,000 ps after each rise. After the fall at tick 514,373, reset and deselect clear UO0 before that late sample. The checker compares this delay to an independent path sum. From tick 11 onward it checks every logged change. Two controls insert a 1 ps pulse or delay a reply to the falling edge while preserving both sample files. Both must fail.

Run the offline check first. The [archive](settle.gz) holds the two sample streams, output transitions and simulator log. The other commands run Icarus with the same IHP models and recheck the raw files.

```sh
python3 -IB test/observed/settle.py
OUT="$(mktemp -d)/observed"
python3 -IB test/observed/settle.py --kit "$KIT" --bin "$BIN" --out "$OUT"
python3 -IB test/observed/settle.py --check "$OUT"
```

These times describe typical digital propagation at the wrapper. The test excludes pads, board effects, metastability and setup or hold checks. Event coalescing and inertial filtering can hide narrow pulses.
