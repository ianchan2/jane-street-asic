# SPDX-License-Identifier: Apache-2.0
"""Run the focused Atlas mutation experiment with Icarus and Python 3.10+."""
import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
DESIGN = "8a8d40e8bccc4c30ce5ebae35f0f0a5caf016db4f45c68a515ad948ce0ae57a3"
BENCHES = {
    "lane": ("engine", "word_legal", "codec"),
    "fifo": ("queue",),
    "bridge": ("state_port",),
    "coding": ("codec",),
}


@dataclass(frozen=True)
class Edit:
    bench: str
    source: str
    witness: str
    context: str  # @ marks the only operator changed
    old: str
    new: str


EDITS = (
    Edit("lane", "engine", "late_store", "age[9:0] @ {deadline_code", "==", ">"),
    Edit("lane", "engine", "store_atomic", "done @ private_store", "&&", "||"),
    Edit("lane", "engine", "stale_high", "history[pin] @ levels[pin]", "==", "!="),
    Edit("lane", "engine", "poll_expired", "polling ? timer @ 1'b1", "-", "+"),
    Edit("lane", "engine", "wrong_preset", "pp @ (u_oe", "&", "|"),
    Edit("lane", "word_legal", "stray_data", "(mask & data) @ data", "==", "<="),
    Edit("fifo", "queue", "publish_head", "done && staged @ 0", "==", "!="),
    Edit("fifo", "queue", "exact_room", "space @ count;", ">=", ">"),
    Edit("fifo", "queue", "retain_next_job", "4'd1 @ {1'b0,staged}", "-", "+"),
    Edit("bridge", "state_port", "sticky_reject", "word_a @ 16'hc531", "==", "!="),
    Edit("bridge", "state_port", "both_pending", "tail_valid @ accept", "&&", "^"),
    Edit("coding", "codec", "crc_vector", "crc[15]@b}} & 16'h1021", "^", "|"),
    Edit("coding", "codec", "stuff_pair", "stuff && nrzi @ !first", "&&", "||"),
)


def load(root):
    manifest = (root / "evidence/design.json").read_bytes()
    if sha256(manifest).hexdigest() != DESIGN:
        raise ValueError("unexpected Atlas design manifest")
    hashes = json.loads(manifest)["sources"]
    rtl = {}
    for base in sorted(set().union(*BENCHES.values())):
        name = f"src/{base}.v"
        data = (root / name).read_bytes()
        if sha256(data).hexdigest() != hashes[name]:
            raise ValueError("unexpected RTL in " + name)
        rtl[base] = data.decode("utf-8")
    benches = {b: (HERE / f"{b}.sv").read_text(encoding="utf-8") for b in BENCHES}
    (HERE / "checks.svh").read_text(encoding="utf-8")
    if len({e.witness for e in EDITS}) != len(EDITS):
        raise ValueError("duplicate witness")
    sites = set()
    for e in EDITS:
        if benches[e.bench].count(f'check("{e.witness}"') != 1:
            raise ValueError("missing or ambiguous witness " + e.witness)
        if (e.source not in BENCHES[e.bench] or e.old == e.new or e.context.count("@") != 1
                or rtl[e.source].count(e.context.replace("@", e.old)) != 1):
            raise ValueError("bad mutation site for " + e.witness)
        offset = rtl[e.source].index(e.context.replace("@", e.old)) + e.context.index("@")
        sites.add((e.source, offset))
    if len(sites) != len(EDITS):
        raise ValueError("repeated mutation site")
    return rtl


def parse(output):
    """Require a complete, well-formed run or one explicit, final check failure."""
    lines = output.splitlines()
    if len(lines) < 2 or lines[-1] not in ("PASS", "MISMATCH"):
        raise ValueError("missing verdict")
    checks = []
    for line in lines[:-1]:
        match = re.fullmatch(r"CHECK (\w+) ([0-9a-fA-F]{8}) ([0-9a-fA-FxXzZ]{8})", line)
        if not match:
            raise ValueError("bad measurement")
        label, want, got = match.groups()
        if re.search("[xzXZ]", got):
            raise ValueError("unknown output at " + label)
        if checks and checks[-1][1] != checks[-1][2]:
            raise ValueError("continued after mismatch")
        checks.append((label, int(want, 16), int(got, 16)))
    _, want, got = checks[-1]
    if (lines[-1] == "PASS") != (want == got):
        raise ValueError("inconsistent verdict")
    return checks


def classify(checks, baseline=None, witness=None):
    label, want, got = checks[-1]
    detail = f"{label} expected 0x{want:x} observed 0x{got:x}"
    if baseline is None:
        if want != got:
            return "pristine_failure", detail
        return "pass", f"{len(checks)} checks"
    if [c[:2] for c in checks] != [c[:2] for c in baseline[:len(checks)]]:
        return "invalid_run", "changed assertion sequence"
    if want == got:
        if len(checks) != len(baseline):
            return "invalid_run", "incomplete run"
        return "survivor", f"{len(checks)} checks"
    if label != witness:
        return "unexpected_failure", detail
    return "assertion_kill", detail


def execute(rtl, bench, tools, edit=None, baseline=None):
    # Separate directories also rule out reusing an old compiled executable.
    with TemporaryDirectory(prefix="atlas-mut-") as folder:
        files = []
        for name in BENCHES[bench]:
            source = rtl[name]
            if edit and name == edit.source:
                source = source.replace(edit.context.replace("@", edit.old),
                                        edit.context.replace("@", edit.new), 1)
            files.append(name + ".v")
            (Path(folder) / files[-1]).write_bytes(source.encode("utf-8"))
        commands = (
            ("compile", [tools[0], "-g2012", "-I", str(HERE), "-s", bench,
                         "-o", "sim", *files, str(HERE / f"{bench}.sv")]),
            ("runtime", [tools[1], "sim"]),
        )
        for phase, command in commands:
            try:
                result = subprocess.run(command, cwd=folder, capture_output=True,
                                        text=True, timeout=10, stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                return "timeout", phase, None
            except OSError as exc:
                return "tool_error", str(exc), None
            if result.returncode:
                diagnostic = (result.stderr or result.stdout).strip()
                return phase + "_failure", f"exit {result.returncode} {diagnostic[:500]}", None
        if result.stderr:
            return "invalid_run", result.stderr[:500], None
        try:
            checks = parse(result.stdout)
        except ValueError as exc:
            return "invalid_run", f"{exc} {result.stdout[-200:]}", None
        status, detail = classify(checks, baseline, edit.witness if edit else None)
        return status, detail, checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=HERE.parent.parent, help="Atlas tree")
    parser.add_argument("--bin", type=Path, help="directory with iverilog and vvp")
    parser.add_argument("--check", action="store_true", help="verify sources and sites only")
    opts = parser.parse_args()
    rtl = load(opts.root)
    if opts.check:
        print(f"{len(rtl)} frozen sources, {len(EDITS)} unique sites. No HDL run.")
        return 0
    tools = [str(opts.bin.resolve() / t) if opts.bin else t for t in ("iverilog", "vvp")]
    baseline = {}
    for bench in BENCHES:
        status, detail, checks = execute(rtl, bench, tools)
        print("pristine", bench, status, detail, flush=True)
        if status != "pass":
            return 2
        for edit in EDITS:
            if edit.bench == bench and sum(c[0] == edit.witness for c in checks) != 1:
                raise ValueError("missing or repeated pristine witness " + edit.witness)
        baseline[bench] = checks
    counts = Counter()
    for edit in EDITS:
        status, detail, _ = execute(rtl, edit.bench, tools, edit, baseline[edit.bench])
        counts[status] += 1
        location = rtl[edit.source].index(edit.context.replace("@", edit.old))
        line = rtl[edit.source].count("\n", 0, location) + 1
        print(f"{edit.witness} {edit.source}.v:{line} {edit.old}->{edit.new} {status} {detail}",
              flush=True)
    print(f"edits={len(EDITS)} trace_kills=0", *(f"{k}={counts[k]}" for k in sorted(counts)))
    return 0 if counts["assertion_kill"] == len(EDITS) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"input error: {error}")
