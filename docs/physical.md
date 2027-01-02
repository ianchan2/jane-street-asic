# Fitting the memories

A lane can fetch its next word while the host writes a different lane's memory. Each lane has a 512 × 16 SRAM with room for two programs. A separate 64 × 16 memory records events. All seven need connections to the same supply grid.

![Program memories and shared trace on the routed floorplan](die.svg)

The map comes from the [placed cells](../evidence/placement.json) in an 8 × 4 IHP SG13CMOS5L Tiny Tapeout block. Memories occupy 23.76% of the core. The other cells, excluding spacers, occupy 42.62%. The total is 66.38%.

## A route that missed timing

The [old chip](https://github.com/ianchan2/atlas/tree/946a542570e711d1edc2cf3977e4ec5d98d8ece3) has the same outline, pin locations and seven memory sites. For this layout I added [REACT](react.md) to lane A and ran synthesis, placement and routing again. The table reuses the eight private bytes. The new selection logic has to reach the output in a single execution tick.

On the first route, OpenROAD reported no routing violations. OpenSTA still found 106 failing setup endpoints and 14 hold violations. I tried to keep every existing placement and change just the branches that needed it.

| At 90 MHz | First route | First repair | Final route |
|---|---:|---:|---:|
| Setup endpoints that missed | 106 | 60 | 0 |
| Worst setup slack | −769 ps | −464 ps | +143 ps |
| Hold violations | 14 | 0 | 0 |
| Worst hold slack | −102 ps | +30 ps | +31 ps |
| Cells added | 0 | 19 | 21 |

The first repair added 16 delay cells to the inputs, including two with little margin, and three data buffers. All 60 remaining setup failures passed through one slow gate driving a wire that spans about 210 µm. I buffered that connection and one other path with just 17 ps to spare, then rerouted the design.

The [repair driver](../hardening/repair/repair.py) checks all 35,028 retained placements. It undoes the 21 edits in memory and compares the logical and powered netlists byte for byte with the originals. The [rebuild](hardening.md#what-reproduced) goes directly from the first route to the final edit. It skips the intermediate experiment.

## Follow a memory into the layout

In [Interactive → Layout](../Atlas.html#placement), select **B**, zoom in and switch from **Map** to **Blend**. The labels stay put. Choose **GDS** to see the original raster without the lane colors. One pixel represents about 0.10 µm. Extra zoom enlarges the pixels.

I rendered the [GDS](../physical/tt_um_ianchan2_proto.gds) with Tiny Tapeout’s [rendering code](https://github.com/TinyTapeout/tt-support-tools/blob/18d837117bb87eb958fb0bd8702b498aed1652f7/render_utils.py). It hides text labels and scrambles standard cell detail. I used CairoSVG and an indexed palette of 256 colors to keep the full resolution in a smaller file. The viewer loads the 17,242 × 7,106 image only on request. Use the GDS itself in KLayout to inspect a layer or measure a spacing. Choose **REACT** to trace one path from a stored bit to an output register. The 16 entries and three output choices give 48 views. The map shows structural connections. A program can select different paths on successive clocks.

## At 90 MHz

Each pair below is the least setup and hold slack in nanoseconds. The first budget reserves 20% of the period on each interface. The second keeps a longer absolute delay on the inputs and outputs. Both use 250 ps clock uncertainty, early and late derates of 0.95 and 1.05, and nominal interconnect extraction.

| Cell corner | [2.222 ns I/O](../physical/main90.sdc) | [2.857 ns I/O](../physical/fixed90.sdc) |
|---|---|---|
| Slow, 1.08 V, 125 °C | +0.143 / +0.195 | +0.143 / +0.363 |
| Typical, 1.20 V, 25 °C | +3.543 / +0.131 | +2.273 / +0.131 |
| Fast, 1.32 V, −40 °C | +4.537 / +0.031 | +3.267 / +0.031 |

The temperatures in the table describe the standard cells. In the fast corner, both SRAM timing libraries use −55 °C. The [library selection](../hardening/portability/flow-eco1/src/config_merged.json) records the mixed corner.

The [timing record](../evidence/layout.json) ties 35,143 extracted nets and 103,677 connections to this layout. The six checks have zero slew, fanout and capacitance violations. They cover the block. An external clock, chip multiplexer, pads, board and peripheral all have their own requirements. The [board guidance](https://blog.janestreet.com/protocol-emulator-asic-competition/) discusses a 60 MHz clock. Programs for another clock need a suitable source or timing changes.

## Checking the memories

The Metal4 supply extensions follow [Ken Pettit's SRAM walkthrough](https://kdp1965.github.io/ihp-um-janestreet-prism/ihp_sram_macro.html). The power-grid adapter builds on [PRISM](https://github.com/kdp1965/ihp-um-janestreet-prism). After routing and fill, both supply nets were connected. A check of all 392 SRAM supply rectangles found no overlap with signal metal. The voltage drops in the timing record are estimates based on assumed sources, without measured current or a package model.

### Magic DRC

Magic reported **355,406 markers**. Two independent checks placed every raw marker inside one of the seven SRAMs, at least 40 nm from its edge. The [XML report omitted 138 contact markers](../evidence/markers.json), so the containment check uses the raw report. Run `python3 -IB evidence/check_markers.py` to reconstruct it, verify its digest and repeat the check against the recorded placements.

Magic DRC was the only deferred error when [LibreLane exited 2](../evidence/flow-exits.json) after stages 66–76. Following the [SRAM guidance](https://blog.janestreet.com/protocol-emulator-asic-competition/#faq), we reused stage 66 and repeated stages 67–76 with only `ERROR_ON_MAGIC_DRC=false` changed. LibreLane exited 0 and still reported **DRC failed**.

### Connectivity and precheck

Netgen matched the DEF/LEF extraction to powered Verilog using abstract cells and SRAMs. This checks connectivity without comparing transistors.

Both LibreLane runs skipped KLayout DRC. The separate stock Tiny Tapeout precheck ran KLayout on the [original export](../evidence/precheck.json). [All ten checks](../evidence/precheck.xml) passed and all three KLayout reports were empty.

A comparison outside the precheck matched both SRAM masters to the PDK, including the SRAM marker layer. Each master uses 27 layer/datatype pairs in the GDS. Of these, 22 contain geometry and five contain only text. See the [check summary](../evidence/checks.json) and the separate [pin tests](verification.md).

[Reconstruct the flow inputs](hardening.md) · [Verification](verification.md)
