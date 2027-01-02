# One lane in the browser

Open [the editor](../../Atlas.html#bench) from the extracted ZIP. In the first example change MSB to LSB, press Run and inspect UO1 at the first high pulse on UO2. With payload B2 the first bit changes from one to zero. The queue still returns B2. In the timestamp example, the result is 01 02 01. Move the rising edge from 258 to 257 and only the low time byte should change.

The [exporter](build.py) takes the instantiations from the [lockstep bench](../../test/lockstep/lane.sv) and uses Yosys to flatten the [engine](../../src/engine.v), [queue](../../src/queue.v), [codec](../../src/codec.v) and [instruction checker](../../src/word_legal.v). The resulting [circuit](logic.json) has 8,512 two-input AND nodes with complemented edges and 507 flip-flops. The [JavaScript simulator](core.js) evaluates the logic, clocks all registers and evaluates it again. A one-cycle instruction memory uses the circuit's read address. The [editor](program.js) uses the production assembler's opcode table. Its syntax and static checks are a subset. The official [assembler](../../tools/atlas_asm.py) remains the one to use for hardware.

## Load your edit

Change MSB to LSB in the first example, press Run and **Save .asm**. Save the download as lane-a.asm outside the checkout. The export includes the program, five idle lanes and an editable comment with the inputs and expected results. Use Python 3.10+ and Icarus from the project root.

```sh
work=$(mktemp -d)
python3 -IB guide/workbench/load.py /path/to/lane-a.asm --out "$work/edited"
```

The [loader](load.py) runs the production assembler, sends the 3,078-byte image through the serial port, pushes the requested bytes and reads back the results. It checks the first three dedicated lane outputs, UIO0 drive enable and driven data on every clock. After the last result it checks for an empty queue. Add `--kit "$KIT"` for [IHP RTL and functional gates](../../examples/extensions/README.md#fresh-simulations). Only completed jobs export. The full assembler may reject unsafe edits. Re-export after editing so the expected pins update too.

## Check the circuit

From the project root, use Python 3.10+, Node 20+ and Icarus Verilog. The first command generates the same directed and random jobs as the [lockstep test](../../test/lockstep/README.md), checks Icarus against its Python instruction model, then runs the JavaScript circuit against the Icarus trace. The second rebuilds the network in memory with Yosys 0.72+120, revision 792a22c39. The third checks the embedded editor.

```sh
python3 -IB guide/workbench/compare.py
python3 -IB guide/workbench/build.py --check
node guide/workbench/examples.js
```

All 23 recorded fields agreed on 143,422 edges across 226 jobs, including the terminal and POP edges. The interactive examples cap each run at 4,096 clocks. The comparison includes the full watchdog job. A two-state network can hide unknown values. The model initializes unknowns to zero. Queue setup and already synchronized inputs are supplied directly. A program that depends on incoming UIO0 feedback, a host operation or a second lane needs the [full simulator](../../docs/peripherals.md).

The [wheel](../../Atlas.html#table) uses the same circuit. Enter 1 to 64 pairs separated by spaces and edit any of the eight table bytes. Run `node test/react/browser.js` to check the original and modified results, the longest valid input and refusal of a 65th pair.
