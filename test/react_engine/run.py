#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check the REACT instruction at the engine ports with Icarus Verilog."""

import argparse
from pathlib import Path
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "src"
PASS = "PASS REACT engine A-F"
STALE = ("lane 0 job 2058 tick 2 busy/dout/rx/x/oe/data "
         "1 4 01 00 0 0 expected 1 1 00 00 0 0")


def simulate(tool_dir, work, engine):
    def tool(name):
        return str(tool_dir.resolve() / name) if tool_dir else name

    subprocess.run(
        [tool("iverilog"), "-g2012", "-s", "react_test", "-o", "test.vvp",
         SRC / "codec.v", SRC / "word_legal.v", engine, HERE / "bench.sv"],
        cwd=work, check=True, timeout=60,
    )
    return subprocess.run(
        [tool("vvp"), "test.vvp"], cwd=work, timeout=60, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", type=Path, help="directory containing iverilog and vvp")
    parser.add_argument("--engine", type=Path, default=SRC / "engine.v",
                        help="substitute this engine source in the simulation")
    parser.add_argument("--control", action="store_true",
                        help="also require a specific failure on an injected edge bug")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        engine = args.engine.resolve()
        baseline = simulate(args.bin, work, engine)
        print(baseline.stdout, end="")
        if baseline.returncode != 0 or PASS not in baseline.stdout.splitlines():
            raise SystemExit("REACT engine checks failed")
        if args.control:
            source = engine.read_text()
            old = "(pins[0] && !prev_pins[0])"
            if source.count(old) != 1:
                raise SystemExit("expected one REACT rising-edge check")
            mutant = work / "stale.v"
            mutant.write_text(source.replace(old, "(pins[0])"))
            run = simulate(args.bin, work, mutant)
            lines = run.stdout.splitlines()
            if (run.returncode != 1 or not lines or not lines[0].startswith("FATAL:")
                    or not lines[0].endswith(STALE) or PASS in lines):
                print(run.stdout, end="")
                raise SystemExit("missing expected stale-high failure")
            print("PASS control: level-sensitive mutant captured on a stale high at tick 2")


if __name__ == "__main__":
    main()
