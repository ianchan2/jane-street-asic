# Rebuild the Atlas block

Use a disposable checkout and run the commands from its root in one Bash shell. Compare the resulting files with the release. The [offline check](verified.json) tested the checkpoint scripts on saved views. A fresh physical run still needs independent review.

## Dependencies

Use Python 3.10 or later and a local Linux arm64 Docker environment with six CPUs. The [input lock](../portability/flow-eco1/lock.json) records each toolchain revision. Prepare the dependencies before starting.

- Set `IMAGE` to a local tag for LibreLane 3.1.0 at `ghcr.io/librelane/librelane@sha256:ba8fb4d80f3139dc02d0034c0f0f34b9cdcab6fc1db4bb0d6c87543b864b6a66`. The check uses the platform manifest digest.
- Set `TT_SUPPORT` to the root of [tt-support-tools](https://github.com/TinyTapeout/tt-support-tools/tree/18d837117bb87eb958fb0bd8702b498aed1652f7).
- Set `PDK_ROOT` to the parent of `ihp-sg13cmos5l` at `e73adb4045731ddec21634146d536380057f6a26`. All symlinks must resolve inside that mount.

Use canonical absolute paths with only letters, digits, slash, underscore, hyphen and dot. Mount each path at the same location inside the image. Start with fresh output directories.

## Route from RTL

```bash
set -euo pipefail
umask 077
export PDK_ROOT PDK=ihp-sg13cmos5l
H="$PWD/hardening/repair"
W="$PWD/hardening/portability"
G="$W/guide"; B="$W/before"; E="$W/edit"; S="$W/screens"
X="$W/export"; M="$W/magic"; C="$W/continued"
T=tt_um_ianchan2_proto
RUN=src/runs/compare
image_id=$(python3 -IB -c 'import json,sys; print(json.load(open(sys.argv[1]))["linux_arm64_digest"])' "$W/flow-eco1/lock.json")
test "$(docker image inspect -f '{{.Descriptor.digest}} {{.Os}}/{{.Architecture}}' "$IMAGE")" = "sha256:$image_id linux/arm64"
cad=(docker run --rm --network=none --pull=never --platform=linux/arm64
     -v "$PDK_ROOT:$PDK_ROOT:ro" -e PDK_ROOT)
atlas_lane() (
    cd "$1" || exit 1
    local_args=()
    while IFS= read -r arg; do local_args+=("$arg"); done < args
    "${cad[@]}" -v "$PWD:$PWD" -w "$PWD" "$IMAGE" python3 -m librelane "${local_args[@]}" > route.log 2>&1
)
atlas_handoff() { python3 -IB "$H/handoff.py" "$@" "$PDK_ROOT"; }
atlas_repair() { python3 -IB "$H/repair.py" "$1" "$B" "$E" "$PDK_ROOT" --fresh; }
python3 -IB "$W/audit.py" "$W/flow-eco1" . "$PDK_ROOT/$PDK" "$TT_SUPPORT" --stage "$G"
printf '%s\n' --pdk-root "$PDK_ROOT" --pdk "$PDK" --run-tag compare \
    --to OpenROAD.GlobalRouting src/config_merged.json > "$G/args"
atlas_lane "$G"
atlas_handoff finish "$G" "$B"
atlas_lane "$B"
```

Review both rails after stripe extension, all seven memory placements and final global congestion. The guide ends at step 40. The continuation runs from 41 through 60. Check the extracted timing metrics even when the command exits successfully.

## Apply the recorded leaf edits

Before the edit, step 60 recorded setup slack of -0.769012 ns and hold slack of -0.102036 ns with 14 hold violations. Keep steps 05, 12, 30 and 45–47 intact. Verify the stage 47 database before applying the recorded changes.

```bash
atlas_repair prepare
"${cad[@]}" -v "$E:$E" -w "$E" -e HOME=/tmp "$IMAGE" \
    openroad -no_init -no_splash -exit -threads 4 add.tcl > "$E/add.log" 2>&1
atlas_repair resume
atlas_lane "$E"
atlas_repair check
```

The checks preserve 35,028 original placements and reverse 21 insertions to recover the original logical and powered netlists. Resume from the step 46 state with four edited views. Stop on any mismatch.

The `--fresh` comparison accepts differences in elapsed time. For a generated output Liberty file, any alternate default capacitance index must be explicitly present. Every table must define its own index, and restoring the recorded default must recover the complete file hash. Timing inputs remain pinned.

## Check both I/O budgets at three corners

```bash
python3 -IB "$H/screens.py" "$E" "$S" "$PDK_ROOT"
for d in "$S"/atlas_nom_*; do
    "${cad[@]}" -v "$E:$E:ro" -v "$d:$d" -w "$d" -e HOME="$d" \
        "$IMAGE" sta -no_splash -exit run.tcl > "$d/sta.log" 2>&1
done
(cd "$S" && shasum -a 256 -c "$H/reports.sha256")
```

Check 3,637 endpoints each for setup and hold in every report. Require a propagated clock, zero negative slack totals, valid pulse widths and zero electrical violations. Inspect annotation and constraints. Both budgets use nominal extracted parasitics. Investigate any report mismatch.

## Export and compare

```bash
atlas_handoff export "$E" "$X"
atlas_lane "$X"
F="$X/$RUN/final"
cmp "$F/lef/$T.lef" "physical/$T.lef"
cmp "$F/nl/$T.nl.v" physical/gates.v
python3 -IB "$H/compare.py" "$F/gds/$T.gds" > "$X/comparison.json"
python3 -IB -c 'import json,sys; s=json.load(open(sys.argv[1])); print(s["status"]); sys.exit(s["status"] not in ("identical","dates_only"))' "$X/comparison.json"
python3 -IB "$H/handoff.py" signoff "$X" "$M" "$PDK_ROOT" --dates
```

The comparator accepts identical streams or changes limited to the date fields of BGNLIB and BGNSTR records. Reordering fails this check. The final command stages the full physical checks without launching them.

## Inspect the unfiltered physical checks

```bash
rc=0
atlas_lane "$M" || rc=$?
test "$rc" = 2
```

The saved run reported 355,406 Magic markers. Keep the failing result. Stop unless independent review confirms that these are the only deferred errors, every relevant marker is covered by the documented exception and the exception applies to this exact stream. The next command checks the raw and XML reports and the step 66 state before staging a conditional continuation.

```bash
python3 -IB "$H/handoff.py" conditional "$M" "$C" "$PDK_ROOT" --dates
atlas_lane "$C"
F="$C/$RUN/final"
cmp "$F/gds/$T.gds" "$X/$RUN/final/gds/$T.gds"
cmp "$F/lef/$T.lef" "physical/$T.lef"
cmp "$F/nl/$T.nl.v" physical/gates.v
```

Only `ERROR_ON_MAGIC_DRC=false` changes for steps 67–76. A successful conditional exit leaves the original DRC failure in place. Verify Netgen connectivity, supply integrity, antenna checks and routing independently.

## Check the digital submission geometry

Set `TT_CHECK` to a clean writable copy of the pinned support tree with its precheck and technology directories. Use the support requirements in `TT_PY` with Python 3.11, KLayout 0.30.14 and yowasp-yosys 0.63.0.0.post1107. Keep KLayout and the Python environment on PATH.

```bash
Q="$W/qualification"
mkdir "$Q" "$Q/tt_submission"
cp "$F/gds/$T.gds" "$F/lef/$T.lef" "$Q/tt_submission/"
cp "$F/nl/$T.nl.v" "$Q/tt_submission/$T.v"
cat > "$Q/info.yaml" <<'YAML'
project:
  top_module: tt_um_ianchan2_proto
  tiles: "8x4"
  clock_hz: 90000000
  analog_pins: 0
  uses_vapwr: false
YAML
(cd "$TT_CHECK/precheck" && "$TT_PY" -B precheck.py \
    --gds "$Q/tt_submission/$T.gds" --tech "$PDK" > "$Q/precheck.log" 2>&1)
```

Inspect the resulting XML and rule logs. Require the complete set of checks with no errors, failures, skipped cases or remaining rule markers. Check the SRAM masters separately against the PDK.
