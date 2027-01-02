"""Cross-check the measured reply clear with a separate sum of typical falling delays."""
from decimal import Decimal
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROUTES = {
    "ena": [
        "input1.A",
        "_34867_.A",
        "fanout4032.A",
        "max_length4041.A",
        "wire4039.A",
        "fanout4018.A",
        "fanout4016.A",
        "fanout4012.A",
        "fanout4011.A",
        "_35210_.B",
        "wire1896.A",
        "wire1895.A"
    ],
    "rst_n": [
        "input2.A",
        "_34867_.B",
        "fanout4032.A",
        "max_length4041.A",
        "wire4039.A",
        "fanout4018.A",
        "fanout4016.A",
        "fanout4012.A",
        "fanout4011.A",
        "_35210_.B",
        "wire1896.A",
        "wire1895.A"
    ]
}


def falling(last):
    ps = Decimal(last.split(':')[1])*1000
    assert ps == int(ps)
    return int(ps)


def measure():
    selected = set(ROUTES['ena'] + ROUTES['rst_n'])
    arcs, nets = {}, {}
    with gzip.open(HERE/'routed.sdf.gz', 'rt') as stream:
        for line in stream:
            fields = line.split()
            if len(fields) < 2:
                continue
            if fields[0] == '(INSTANCE':
                cell = fields[1].rstrip(')')
            elif fields[0] == '(INTERCONNECT':
                src, sink = fields[1:3]
                if sink in selected or sink == 'uo_out[0]':
                    assert sink not in nets
                    nets[sink] = src, falling(fields[-1])
            elif fields[0] == '(IOPATH':
                sink = cell + '.' + fields[1]
                if sink in selected:
                    assert sink not in arcs
                    arcs[sink] = cell + '.' + fields[2], falling(fields[-1])
    times = {}
    for port, route in ROUTES.items():
        source, delay = port, 0
        for sink in route:
            assert nets[sink][0] == source
            source, arc = arcs[sink]
            delay += nets[sink][1] + arc
        assert nets['uo_out[0]'][0] == source
        times[port] = delay + nets['uo_out[0]'][1]
    assert times == {'ena': 1522, 'rst_n': 1533}
    return min(times.values())


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable Python assertions')
    delay = measure()
    for name in ('mixed', 'live_memory'):
        data = json.loads((HERE/'capture'/(name+'.json')).read_bytes())
        event = data['clear_event']
        assert event['after_fall_ps'] == delay
        print(name, 'tick', event['tick'], 'terminal reply clear after', delay, 'ps')
