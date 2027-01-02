# SPDX-License-Identifier: Apache-2.0
"""Run Atlas single-clock induction, witnesses and a required negative control."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
MANIFEST = '8a8d40e8bccc4c30ce5ebae35f0f0a5caf016db4f45c68a515ad948ce0ae57a3'
SUCCESS = 'SAT proof finished - no model found: SUCCESS!'
WITNESS = 'SAT solving finished - model found:'
FAILURE = 'SAT proof finished - model found: FAIL!'
TOPS = {'bridge': ('state_port', 'state_port'), 'queue': ('queue', 'proto_queue'),
        'link': ('link', 'proto_link'), 'engine': ('engine', 'proto_engine')}


def require(condition, why):
    if not condition:
        raise ValueError(why)


def frozen():
    raw = Path('evidence/design.json').read_bytes()
    require(sha256(raw).hexdigest() == MANIFEST, 'unexpected design manifest')
    files = {}
    for name, digest in json.loads(raw)['sources'].items():
        if name.startswith('src/'):
            data = Path(name).read_bytes()
            require(sha256(data).hexdigest() == digest, 'changed ' + name)
            files[Path(name).stem] = data.decode()
    return files


def point(tick, **values):
    return ' '.join(f'-set-at {tick} {key} {value}' for key, value in values.items())


def show(names):
    return ' '.join('-show ' + name for name in names.split())


def bridge_examples():
    seq = point(1, clear=1)
    for t in range(2, 6):
        seq += ' ' + point(t, clear=0, done_a=1, busy_b=0, fault_b=0,
                           allow_b=int(t == 5), word_a=0xc520, x_a=17*(t-1))
    view = show('clear done_a allow_b x_a launch_b payload_b tail f_second rejected f_ok')
    yield 'refill', 6, seq + ' ' + point(6, f_goal=1), view
    yield 'drop', 6, seq, view + ' -show f_lost'


def queue_examples():
    view = show('push data count start stage done fault tx_used rx_used staged tx_head forward_data')
    for fails in (True, False):
        n = 10 if fails else 16
        seq = ['-set f_env 1', point(1, clear=1)]
        for t in range(2, n + 1):
            phase = (t - 6) % 5
            end = t >= 6 and phase == 4
            seq.append(point(t, clear=0, count=4, paused=0, step=0, commit=0, pop=0,
                             push=int(t < 6 or (t == 9 if fails else t in (6,7,8,9,11,12,13,14))),
                             data=0xa5 if t == 9 else t, result=t+10,
                             stage=int(6 < t < n and 1 <= phase <= 3 and not (fails and t == 9)),
                             done=int(end and not fails), fault=5 if fails and t == 9 else 0))
        goal = 'f_fault_goal' if fails else 'f_full_goal'
        seq.append(point(n, **{goal: 1}))
        yield 'fault' if fails else 'full', n, ' '.join(seq), view


def engine_examples():
    seq = [point(1, clear=1), '-set deadline_code 127 -set count 1 -set entry_pc 0']
    for t in range(2, 7):
        seq.append(point(t, clear=0, start=int(t == 2),
                         instruction=0x1600 if t == 3 else 0xffff))
    seq.extend([point(5, f_driving=1), point(6, f_goal=1)])
    yield 'release', 6, ' '.join(seq), show('clear start busy issue_word u_data u_oe dout fault')


def link_examples():
    for header,name in [(0x6ad9,'bad-profile'),(0x6ad8,'good-profile')]:
        seq = [point(1, clear=1)]
        for t in range(2, 38):
            edge = 4 <= t <= 34 and t % 2 == 0
            bit = (header >> ((34-t)//2)) & 1 if edge else 0
            seq.append(point(t, clear=0, cs_n=int(t == 2 or t >= 36), stb=int(edge), din=bit))
        seq.extend([point(34, f_cold=1), point(35, state=int(header==0x6ad8)),
                    point(37, f_denied_boot=1)])
        yield name, 37, ' '.join(seq), show('clear cs_n stb din state bit_index live dout')
    view = show('cs_n stb state live mismatch update_ok commit push image backup dout phase')
    for scenario in ('install', 'prelatched-mismatch', 'revoked', 'grant'):
        seq = ['-set clear 0', point(1, cs_n=0, stb=1, update_ok=1),
               point(2, cs_n=0, stb=0), point(3, cs_n=1, stb=0, update_ok=int(scenario != 'revoked')),
               point(4, cs_n=1, stb=0)]
        if scenario == 'grant':
            seq.extend([point(1, f_at_frame=1), point(3, f_grant=1), point(4, f_ok=1)])
        else:
            seq.append(point(1, f_at_go=1, mismatch=int(scenario == 'prelatched-mismatch')))
            seq.append(point(4, **{'f_installed' if scenario == 'install' else 'f_refused': 1}))
        yield scenario, 4, ' '.join(seq), view


def variants(case):
    if case == 'link':
        yield case, '-set LANES 6'
    elif case == 'engine':
        for lanes, masks in [('A', (3, 7, 1, 1)), ('BD', (1, 1, 1, 1)),
                             ('C', (1, 1, 3, 1)), ('E', (0, 1, 1, 1)),
                             ('F', (0, 0, 3, 0))]:
            yield 'engine-' + lanes, ' '.join(
                f'-set {k} {v}' for k, v in zip(('IN_MASK','OUT_MASK','U_MASK','IDLE'), masks))
    else:
        yield case, ''


def jobs(files, case):
    src, top = TOPS[case]
    monitor = (HERE / (case + '.svh')).read_text(encoding='utf-8')
    require(files[src].count('endmodule') == 1, 'monitor insertion point')
    design = files[src].replace('endmodule', '\n' + monitor + '\nendmodule')
    if case == 'engine':
        design = files['word_legal'] + files['codec'] + design
    for label, params in variants(case):
        cfg = f'chparam {params} {top}\n' if params else ''
        prep = (f'read_verilog -sv dut.sv\n{cfg}hierarchy -check -top {top}\n'
                'proc\nflatten\nopt\nmemory\nopt_clean\ncheck -assert\n')
        sat = prep + 'sat -timeout 15 '
        # One universal implication includes reset establishment and preservation.
        proof = '-seq 2 -set-at 1 f_pre 1 -prove f_ok 1 -prove-skip 1 -verify'
        yield label + '/induction', design, sat + proof, SUCCESS
        examples = {'bridge': bridge_examples, 'queue': queue_examples,
                    'link': link_examples, 'engine': engine_examples}
        for name, n, constraints, view in examples[case]():
            cmd = f'{sat}-seq {n} {constraints} {view}'
            if name == 'drop':
                before = 'if (accept) tail <= x_a;'
                require(design.count(before) == 1, 'mutation site')
                mutant = design.replace(before, 'if (accept) tail <= tail;')
                cmd += f' -prove f_ok 1 -prove-skip {n-1} -falsify'
                yield label + '/drop', mutant, cmd, FAILURE
            else:
                yield label + '/' + name, design, cmd, WITNESS


def check_output(output, expected):
    results = [s.strip() for s in output.splitlines()
               if s.strip().startswith(('SAT proof finished', 'SAT solving finished'))]
    require(results == [expected] and 'timeout' not in output.lower().replace('-timeout', ''),
            'absent, ambiguous or wrong SAT result ' + repr(results))


def execute(job, verbose):
    label, design, script, expected = job
    print(label, end='  ', flush=True)
    with TemporaryDirectory(prefix='atlas-sat-') as temp:
        Path(temp, 'dut.sv').write_text(design, encoding='utf-8')
        Path(temp, 'task.ys').write_text(script + '\n', encoding='utf-8')
        proc = subprocess.run(['yosys', '-Q', '-T', '-s', 'task.ys'], cwd=temp,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, timeout=40)
        try:
            require(proc.returncode == 0, 'yosys exited ' + str(proc.returncode))
            check_output(proc.stdout, expected)
        except ValueError:
            print(proc.stdout[-5000:], file=sys.stderr)
            raise
        print({SUCCESS:'proved', WITNESS:'witness', FAILURE:'expected counterexample'}[expected])
        if verbose:
            print(proc.stdout[proc.stdout.index(expected):].rstrip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--only', choices=TOPS)
    parser.add_argument('--verbose', action='store_true', help='print SAT model tables')
    parser.add_argument('--check', action='store_true', help='prepare in memory only, no SAT')
    opts = parser.parse_args()
    files = frozen()
    tasks = [job for case in ([opts.only] if opts.only else TOPS) for job in jobs(files, case)]
    if opts.check:
        print('Frozen sources match. Prepared', len(tasks), 'tasks. No solver run.')
        return
    for job in tasks:
        execute(job, opts.verbose)
    print('All', len(tasks), 'expected SAT outcomes confirmed.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.TimeoutExpired) as err:
        sys.exit('ERROR ' + str(err))
