# SPDX-License-Identifier: Apache-2.0
"""Rerun the part before the first swap on the previous implementation."""
import argparse
import gzip
import json
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import case
from examples.extensions import run

PROFILE = 'c1347fef2b2a35d79dfddc55289ac7d518a4f667750df79ca8cff4afdc9f5f7f'
EXPECTED = '41c645520d844766ef119720755a893a290126cdbefc41017ba385ec9363c6e6'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('--kit', required=True, type=Path)
    args = parser.parse_args()
    old = args.previous.resolve()
    kit = args.kit.resolve()
    manifest = old/'examples/extensions/profile.json'
    if run.sha(manifest) != PROFILE:
        parser.error('expected the Atlas 946a5425 release')
    original = json.loads(manifest.read_bytes())
    run.verify(old, original['files'])
    run.verify(kit, original['models'])
    bench = old/'test/pins.sv'
    assert run.sha(bench) == run.sha(case.ROOT/'test/pins.sv')
    binary = Path(shutil.which('iverilog')).resolve().parent
    reference = gzip.decompress((case.HERE/'live.hex.gz').read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        full = directory/'full'
        full.mkdir()
        stim, _, _ = case.plan(full, True)
        calls = json.loads((full/'calls.json').read_bytes())['calls']
        swap = next(i for i, c in enumerate(calls) if c['op'] == 'swap')
        trial = case.Bench(60)
        trial.calls = calls[:swap - 3]
        trial.stim = stim[:trial.calls[-1]['close'] + 11]
        assert len(trial) == 286100
        trial.save(directory)
        run.ROOT, run.PROFILE = old, original
        for model in ('rtl', 'gate'):
            trace = run.simulate(model, directory, kit, binary, directory/'stim.txt', bench)
            case.receive(directory, trace)
            assert run.sha(trace) == EXPECTED and reference.startswith(trace.read_bytes())
            print(model, len(trial), 'clocks matched', EXPECTED)


if __name__ == '__main__':
    main()
