# A transition table on lane A

A wheel encoder supplies two Gray-code signals on UI3 and UI4. Keep the previous pair on UO3 and UO2. On a one-bit change, record a 1 for a clockwise step or a 0 for a reverse step. A repeated pair or two-bit jump updates the reference without recording a step.

Run this with `tools/` on the Python path. The compiler calls the rule once for each of the 16 addresses.

```python
from atlas_react import compile_react

def turn(old, a, b):
    pair = (a << 1) | b
    clockwise = (old >> 1) ^ b
    valid = (old ^ pair) in (1, 2)
    return (pair << 1) | clockwise, valid

p = compile_react(turn, 10, initial=0, capture_reply=True)
assert p.table.hex() == "b07c38f429e5a16d"
```

Start at 00. For synchronized pairs **01 11 11 10 00 11 01 00 10 11** the third and sixth samples are ignored for capture. Four forward steps and four reverse steps give RX = **F0**. UO1 shows the direction bit, meaningful only on valid steps.

## Run the bank

1. [Boot](host.md#cold-boot) `p.image` with `atlas_host.boot_stream` and verify the receipt. This image uses the default pin map and one-byte jobs. B–F each start at HALT. To use your own peers, put `p.bank` in bytes 6 through 517 of an image with a one-byte A. Keep A unlinked and under host control.
2. On page 0, PUSH each payload in `p.setup` (0 through 7) to A. POP its result before the next PUSH. Require ACK, the requested grant, no fault and the corresponding byte of `p.table`. Each job copies an immediate to X and RX, then commits one PSTORE at START + 7 + twice the payload. The echo comes from X. It does not read memory back. Other payloads fault.
3. With both queues empty, send `atlas_host.page("A", 1)` and require ACK. PUSH `p.run` and POP the result when ready. An acknowledged empty POP has no result. Check the grant on each new request and [stop on uncertainty](host.md#reading-a-frame). Repeat the run job as needed. `p.jobs` lists the nine (page, payload) pairs.

All eight private bytes belong to the table. After a cold boot, replacement or rollback, run setup for the selected code before using it. Page changes and rollback preserve private bytes. A partial setup can leave a mixture of tables.

### Starting with an exported file

The [wheel](../Atlas.html#table) and the [one-wire exercise](../test/fresh/README.md) both export 512 bytes. Put those bytes in `image[6:518]` before boot with A set to one byte, or [replace A](host.md#replacing-one-program) and check the receipt. Replacement and rollback preserve the selected page and leave A paused.

Drain A, select page 0 explicitly and resume A for setup. Send payloads 0 through 7 as above, checking each result against the corresponding table byte. Drain A again, select page 1 and send 0 to run. Leave the deadline disabled for the 2,048-bit exercise. Supply the input sequence externally. The bank holds the program and the table.

## Write a different rule

Return `(next_dout, capture_enable)` with a three-bit integer and a Boolean or 0/1. Bits 2 through 0 of `dout` drive UO3 through UO1. A capture shifts RX left, keeping eight bits and inserting UI4 at bit 0. Set `capture_reply=True` to insert the new UO1 instead.

| Mode | Arguments passed to the rule | When to update |
|---|---|---|
| 0 | `dout >> 1, ui3, ui4` | Every tick |
| 1 | `dout, ui4` | Synchronized UI3 rising edges |
| 2 | `dout, ui4` | Every tick |
| 3 | `(dout >> 1) & 1, uio0, ui3, ui4` | Every tick |

Mode 1 holds both outputs and RX between edges. Its clock budget keeps counting. UI inputs arrive two clocks after package sampling and UIO three in the digital model. Mode 3 reads A's mapped UIO, which is UIO0 by default. Account for the [pin map and input skew](lanes.md#pin-map).

The default run sets `initial` (all three output bits, default 0) at START + 2, reacts at +3 through +(`ticks` + 2) and halts at +(`ticks` + 3). The HALT returns the pins to idle. Longer runs use adjacent words of up to 256 ticks each without a gap. PC 64 through 255 leave 190 reaction words, up to 48,640 clocks. The hardware deadline applies separately to each job. The last setup ends at +21. The smallest usable [enabled deadline](host.md#setting-a-deadline) for setup is 24 clocks. Budget at least `ticks + 3` for the default run. Above 1,013 ticks, disable the deadline. Its largest setting is 1,016 clocks.

For composition, pass tuples of encoded 16-bit words as `prefix` after the initial MASK and `suffix` before HALT. For example, `prefix=(atlas_asm.encode("DELAY", 5),)` shifts the window five clocks later. `payload` sets the run byte for your code. Check extra instructions, absolute targets, timing and the watchdog yourself. `pack_table(rule, mode)` and `react_words(ticks, mode, capture_reply)` also work separately. The low nibble of private byte `n` is address `2*n` and the high nibble is address `2*n + 1`. Bit 3 enables capture.

Run `python3 -IB test/test_react.py` for the software checks. Python 3.10 or later also runs setup in the independent lane model. These checks do not exercise RTL or pad timing.


## Two ways to teach a lane

If all three wires expose the device state, [read a set of traces](../test/observed/README.md) and look up the next answer directly. If only the reply wire is visible, try [resetting and probing the device](../test/hidden/README.md). The second method uses the two spare output pins for state and has a strict limit of four distinct states per reply value. [Try a device of your own](../test/fresh/README.md#try-to-break-a-simpler-one), [edit the wheel](../Atlas.html#table) or [inspect the two-clock replies](../test/react/README.md).
