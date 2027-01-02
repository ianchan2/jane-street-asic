"""Check both nominal post-repair rails against the frozen Atlas replay."""
import csv
import json
from pathlib import Path
import re
import sys

CORNER = 'nom_typ_1p20V_25C'
MACROS = {'trace.events'} | {rf'bank\[{i}\].program_store' for i in range(6)}
# Ordinary pin, macro pins, source voltage and worst drop in volts.
RAILS = {'VPWR': ('VDD', ('VDD!', 'VDDARRAY!'), 1.2, 0.000673861),
         'VGND': ('VSS', ('VSS!',), 0.0, 0.00043985)}


def require(test, what):
    if not test:
        raise ValueError(what)


def terminals(rows, rail):
    pin, pins, supply, worst = RAILS[rail]
    require(next(rows) == 'Instance,Terminal,Layer,X location,Y location,Voltage'.split(','),
            rail + ' header')
    remaining = {(name, p) for name in MACROS for p in pins}
    ordinary = set()
    peak = 0.0
    for name, term, layer, x, y, v in rows:
        voltage = float(v)
        require(name and layer == 'Metal1' and re.fullmatch(r'\d\.\d{6}', v)
                and 0 <= voltage <= 1.2 and
                all(re.fullmatch(r'\d+\.\d{4}', c) for c in (x, y)), rail + ' row')
        if name in MACROS:
            require((name, term) in remaining, rail + ' invalid or duplicate SRAM terminal')
            remaining.remove((name, term))
        else:
            require(term == pin and name not in ordinary, rail + ' invalid or duplicate cell')
            ordinary.add(name)
        peak = max(peak, abs(voltage - supply))
    require(not remaining and len(ordinary) == 82432, rail + ' inventory')
    require(round(peak, 6) == round(worst, 6), rail + ' terminal worst drop')
    return ordinary


def check(report, metrics, tables):
    blocks = report.split('+ analyze_power_grid -net ')
    require(len(blocks) == 3 and not blocks[0] and report.count('PSM-0040') == 2,
            'expected two rail analyses')
    result = {}
    cells = None
    for block, rail in zip(blocks[1:], RAILS):
        _, pins, supply, expected = RAILS[rail]
        drop = metrics[f'design_powergrid__drop__worst__net:{rail}__corner:{CORNER}']
        require(drop == expected, rail + ' worst drop changed')
        cmd, info, banner, *lines, footer = block.splitlines()
        require(cmd.startswith(rail + ' -voltage_file ') and cmd.endswith('/net-' + rail + '.csv')
                and info == f'[INFO PSM-0040] All shapes on net {rail} are connected.'
                and banner == '########## IR report #################' and footer == '#' * 38,
                rail + ' connectivity')
        fields = dict(line.split(':', 1) for line in lines)
        require(len(fields) == len(lines) == 9, rail + ' report structure')
        values = {k.strip(): v.strip() for k, v in fields.items()}
        require(values == {'Net': rail, 'Corner': CORNER, 'Total power': '2.54e-02 W',
                           'Supply voltage': f'{supply:.2e} V',
                           'Worstcase voltage': f'{abs(supply-drop):.2e} V',
                           'Average voltage': '1.20e+00 V' if supply else '7.91e-05 V',
                           'Average IR drop': '1.14e-04 V' if supply else '7.91e-05 V',
                           'Worstcase IR drop': f'{drop:.2e} V',
                           'Percentage drop': f'{100*drop/1.2:.2f} %'}, rail + ' report values')
        names = terminals(csv.reader(tables[rail], strict=True), rail)
        require(cells is None or cells == names, 'ordinary cell sets differ')
        cells = names
        result[rail] = dict(connected=True, worst_drop_V=drop, cell_terminals=len(cells),
                            sram_terminals=len(MACROS)*len(pins), sram_pins=pins)
    return dict(corner=CORNER, srams=sorted(MACROS), rails=result)


if __name__ == '__main__':
    root = Path(sys.argv[1])
    with (root/'net-VPWR.csv').open() as p, (root/'net-VGND.csv').open() as g:
        print(json.dumps(check((root/'irdrop.rpt').read_text(),
                               json.loads((root/'or_metrics_out.json').read_bytes()),
                               dict(VPWR=p, VGND=g)), indent=2))
