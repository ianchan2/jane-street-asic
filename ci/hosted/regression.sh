#!/usr/bin/env bash
# Run a complete group in a fresh directory outside the checkout.
set -euo pipefail
suite=$1
kit=$2
bin=$3
dest=$4
export PATH="$bin:$PATH"
args=(--kit "$kit" --bin "$bin")
case "$suite" in
  pins)
    python3 -IB ci/pins.py "${args[@]}" --jobs 4 --out "$dest"
    ;;
  catalogue|packets|collection|set4)
    python3 -IB simulate.py "$suite" "$dest" "${args[@]}" --model both --jobs 4
    ref="evidence/$suite-receipt.json"
    if [[ "$suite" == collection || "$suite" == set4 ]]; then
      ref="evidence/$suite/receipt.json"
    fi
    python3 -IB - "$ref" "$dest/receipt.json" <<'PY'
from pathlib import Path
import json, sys
reference, fresh = (json.loads(Path(name).read_bytes()) for name in sys.argv[1:])
assert reference == fresh, 'stimulus, program or model mismatch'
print('Matched both captures and stimulus', fresh['test'], fresh['capture'])
PY
    ;;
  programming)
    mkdir "$dest"
    for name in pace draw spill recordings interop round shadow; do
      python3 -IB "test/$name/case.py" --kit "$kit" --out "$dest/$name"
    done
    ;;
  links)
    mkdir "$dest"
    for name in field learn ring adc; do
      python3 -IB "test/$name/case.py" --kit "$kit" --out "$dest/$name"
    done
    ;;
  devices)
    mkdir "$dest"
    python3 -IB test/bridge/case.py --kit "$kit" --out "$dest/bridge" --jobs 2
    python3 -IB test/continuity/case.py "${args[@]}" --out "$dest/continuity"
    ;;
  trials)
    mkdir "$dest"
    python3 -IB test/test_react.py
    python3 -IB test/react_engine/run.py --control
    python3 -IB test/react/case.py --kit "$kit" --out "$dest/react"
    python3 -IB test/observed/case.py --kit "$kit" --out "$dest/observed"
    python3 -IB test/hidden/case.py --kit "$kit" --out "$dest/hidden"
    python3 -IB test/fresh/case.py --kit "$kit" --out "$dest/fresh"
    python3 -IB test/lockstep/run.py --control
    python3 -IB guide/workbench/compare.py
    mkdir "$dest/editor"
    node test/react/browser.js
    python3 -IB test/react/figure.py --check
    node guide/workbench/examples.js "$dest/editor"
    for file in "$dest"/editor/*.asm; do
      python3 -IB guide/workbench/load.py "$file" --out "${file%.asm}"
    done
    python3 -IB test/mutation/run.py
    python3 -IB test/test_first_program.py --rtl
    python3 -IB test/max31855/read.py --kit "$kit" --out "$dest/sensor"
    python3 -IB test/delta/case.py "${args[@]}" --out "$dest/delta"
    ;;
  *) echo "Unknown suite $suite" >&2; exit 2 ;;
esac
