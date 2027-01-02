# Inspecting the conditional Magic result

Use the two fresh sibling run directories created by [handoff.py](../../hardening/repair/handoff.py). Keep the original directories and PDK mounted at their exact absolute paths. Record each uncolored LibreLane log as `route.log` and its decimal exit code with a newline as `route.exit`.

```sh
# Immediately after stock stages 66–76, before staging the continuation.
python3 -IB ci/hosted/qualify.py stock "$M" > stock.json
# Only after that check succeeds, stage and run 67–76 per the rebuild recipe.
python3 -IB ci/hosted/qualify.py conditional "$M" "$C" > conditional.json
python3 -IB ci/hosted/test_qualify.py "$M" "$C"
```

Both manufacturability reports must say **DRC failed**. Exit 2 must come from the sole deferred Magic error. One scan assigns all 355,406 raw rectangles to DEF placements sized by vendor LEF. A second parser derives SRAM boxes from GDS references, reflection and layer 189/4 boundaries, excluding the extra 225 nm below the trace LEF origin. Every marker must lie strictly inside exactly one SRAM. The minimum inset is 40 nm. The XML retains 355,268 entries because two descriptions share `Cnt.c`. Both files must match the [recorded hashes](../../evidence/flow-exits.json), including 138 raw-only rectangles.

The second command rechecks the first run, then verifies the copied failure, state transitions, final views and sole configuration change `ERROR_ON_MAGIC_DRC=false`. Normalized configurations, invocations and environments bind the qualified deck and Netgen scope. The input comparison omits only the same 14 elapsed durations as [repair.py](../../hardening/repair/repair.py). Only GDS date payloads may differ from the release, and no bytes may change in transit.

Netgen must match 35,168 nets and 35,063 reduced devices using DEF/LEF extraction and powered Verilog. The seven SRAMs have abstract stubs. No transistor-level SRAM comparison is implied. KLayout DRC is unreported in this flow. [Tiny Tapeout precheck](../../hardening/repair/REBUILD.md#check-the-digital-submission-geometry) remains separate.

The last command injects 16 in-memory errors, including a boundary-touching rectangle, a lost failure, a wrong extraction environment and a truncated XML report. None may pass.
