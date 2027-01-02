# Does the routed logic take the same next step?

Run with Python 3.10+ and Yosys on PATH. The optional second check uses the [pinned IHP models](../examples/extensions/README.md#fresh-simulations). Choose a new directory under the temporary folder.

```sh
work=$(mktemp -d "${TMPDIR:-/tmp}/atlas-step.XXXXXX")
python3 -IB test/equiv.py --logs "$work/full"
python3 -IB test/cells.py "$KIT" "$work/full"
```

[The first check](equiv.py) reads the eight RTL files and the [repaired gate netlist](../physical/gates.v) directly. It turns the clocked registers and SRAM returns into inputs for one step. Both sides get the same binary input pins, paired current state and 112 arbitrary, shared SRAM output bits. The solver must find **no difference** in 3,715 comparisons.

| Compared | Bits |
|---|---:|
| Wrapper outputs, including enables | 24 |
| Address, data in and controls of all seven SRAMs, even while idle | 193 |
| Next values at every routed D pin | 3,420 |
| Next values of omitted RTL bits, required to stay zero | 78 |

The RTL exposes 3,462 state bits. Of these, 3,382 match by name. There are two aliases. The first maps `trace.valid` to `diag_hi[8]`. The second maps `ui_sync[4]` to the routed register named `bank[0].engine.index[0]`. In every REACT mode, that address bit is the same synchronized UI4. The proof checks the RTL multiplexer arms and their selectors. A second checker follows the D pin in the netlist. The implementation duplicates 36 bits of instruction and queue address state. Each pair shares one input and must agree again after the step. The checker verifies the matching D logic, clock connectivity, inactive asynchronous resets, memory ties and 21 noninverting repairs.

The relation requires masked outputs, modes and status bits omitted by synthesis to be zero. Trace lane must be below six, and the serial index at most 17 in FRAME. Two more solver checks establish these RTL conditions after synchronous clear and preserve them on every allowed step. They do **not** establish convergence of two independently powered-up machines. Storage such as unused queue bytes can start arbitrary. Assuming corresponding state and identical memory responses, the comparison can be repeated on each clock.

The single expected counterexample compares C’s required write enable with B’s implemented enable during a live C write while pad 5 is enabled. This deliberately wrong connection must fail. The witness is local. Its complete history may be unreachable. Look for three successes and that one deliberate failure in `solver.log`. The smaller `--boundary` diagnostic compares only 459 bits.

[The second check](cells.py) reads the pinned cell Verilog and primitive tables. It checks 416 binary cases across 53 masters, independently reconstructs 17,523 equations and the 3,715 comparison pairs, and checks the state restrictions. This checks the translation into logic. It does not rerun SAT.

These checks cover the specific routed export. They leave memory implementation and latency, independently arbitrary reset histories, electrical behavior, delays, layout correspondence and any intermediate synthesis export outside the claim.
