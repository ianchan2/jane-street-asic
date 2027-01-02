"""Summarize the six matched raw reports and the two physical checkpoints."""
import hashlib
import json
from pathlib import Path
import sys

work = Path(sys.argv[1])
report = {}
zero = ('design__power_grid_violation__count design__violations antenna__violating__nets '
        'antenna__violating__pins route__antenna_violation__count design__disconnected_pin__count '
        'design__critical_disconnected_pin__count timing__unannotated_net_filtered__count '
        'design__max_slew_violation__count design__max_cap_violation__count '
        'design__max_fanout_violation__count').split()
for stage in ['before', 'edit']:
    state = work / stage / 'src/runs/compare/60-openroad-irdropreport/state_out.json'
    m = json.loads(state.read_bytes())['metrics']
    keys = 'timing__setup__ws timing__hold__ws timing__setup_vio__count timing__hold_vio__count'.split()
    values = [m[k] for k in keys]
    if stage == 'before':
        assert values == [-0.7690115428780911, -0.10203593814236812, 106, 14], values
    else:
        assert min(values[:2]) > 0 and values[2:] == [0, 0], values
        assert all(m[k] == 0 for k in zero)
    report[stage] = {k: m[k] for k in keys + zero +
                     ['ir__drop__worst', 'timing__unannotated_net__count']}

for line in Path('hardening/repair/reports.sha256').read_text().splitlines():
    expected, name = line.split()
    data = (work / 'screens' / name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == expected, name
    text = data.decode()
    assert text.startswith('CLOCK85 1 clk 11.111112 1\n')  # historical label, period in ns
    assert 'F4_COVER_SETUP\nF4_COVER_END\nF4_FLOW_ELEC 0 0 0\n' in text
    case = report[name] = dict(sha256=expected, slew_cap_fanout_violations=0)
    for mode, check in [('max', 'setup'), ('min', 'hold')]:
        rows = [l.split() for l in text.splitlines() if l.startswith('F4_FLOW_PATH '+mode+' ')]
        assert len(rows) == 3637
        summary, = [l for l in text.splitlines() if l.startswith('F4_FLOW_WS '+mode+' ')]
        ws, tns = map(float, summary.split()[2:])
        assert ws > 0 and tns == 0 and min(float(r[-1]) for r in rows) > 0
        case[check] = dict(paths=len(rows), ws_ns=ws, tns_ns=tns)
assert len(report) == 8
print(json.dumps(report, indent=2))
