"""Independent Classical CAN schedule and routed OE audit. Times in ps from bench start."""


from bisect import bisect_left
from turn_wire import case
from edges import inspect
from terminal import measure


def analyze(stim, pins, edges):
    if not __debug__:
        raise ValueError('enable assertions')
    peer, starts = bytearray(), []
    for row in stim.splitlines():
        n, w = row.split()
        n, w = int(n), int(w, 16)
        assert n > 0 and w >> 16 in (0, 3)
        peer.extend([1 - (w & 1)] * n)
        if w == 0x3f4ff:
            assert n == 6
            starts.append(len(peer))
    assert len(peer) == 262838 and len(starts) == 9
    # Compute whole frame codewords by GF(2) division before stuffing.

    def frame(identifier, octet, fault=''):
        body = (identifier << 15) | 256 | octet
        r = body << 15
        for i in reversed(range(27)):
            if r & (0x8000 << i):
                r ^= 0xc599 << i
        result = ''
        for b in f'{body:027b}{r ^ (fault == "crc"):015b}':
            result += b
            if result.endswith(5*b):
                result += str(1-int(b))
        if fault == 'stuff':
            assert result[12:18] == '000001'
            result = result[:17] + '0' + result[18:]
        return result

    jobs = [('control',0x403,165), ('lost10',0x123,0), ('lost1',0x401,255),
            *((f,0x402,54) for f in ('lost0','crc','stuff','delimiter')),
            ('no-ack',0x403,165), ('fresh',0x403,16)]
    drive, outside, trials = bytearray(len(peer)), bytearray(len(peer)), {}
    for start, (name, ident, data) in zip(starts, jobs):
        word = frame(ident, data, name)
        cut = next((i for i,(a,b) in enumerate(zip(frame(0x403,165),word)) if a!=b), None)
        loss = ident != 0x403
        if loss:
            assert cut in (1,11,12) and word[cut]=='0'
        ack = start + (len(word)+1)*120
        trials[name] = dict(ack_tick=ack, loss_tick=start+cut*120 if loss else None)
        for i, b in enumerate(word+'11'):
            target = outside if loss and i>=cut else drive
            if b=='0':
                target[start+i*120:start+(i+1)*120] = bytes([1])*120
        if name=='delimiter':
            outside[ack-120:ack] = bytes([1])*120
        if name=='no-ack':
            drive[ack+120:ack+840] = bytes([1])*720
        elif not loss or name.startswith('lost'):
            (drive if loss else outside)[ack:ack+120] = bytes([1])*120
    assert outside == peer
    samples = [int(p,16) for p in pins.splitlines()]
    assert len(samples)==len(peer) and all(p & 0xfeffff == 0xf20000 | d<<8 for p,d in zip(samples,drive))
    # Each changing tick has exactly one bit transition in this fixture.

    def fall(t):
        return (t*1000000+30)//60

    events, oe = iter(edges.splitlines()), {}
    for t in range(11,len(samples)-12):
        if samples[t]==samples[t-1]:
            continue
        event = next(events, None)
        assert event is not None, ('missing edge', t)
        a,d,p = event.split()
        rise = (t*1000000+500030)//60
        ps = rise + int(d)
        assert int(a)==t and int(p,16)==samples[t] and rise<ps<fall(t+1)
        if drive[t]!=drive[t-1]:
            oe[t] = ps
    # The host reply drops asynchronously upon the terminal reset.
    assert next(events,None)==b"262825 9855 f20000" and next(events,None) is None
    overlaps = {t:oe[t]-fall(t) for t in oe if peer[t] and drive[t-1]}
    assert set(overlaps)=={204464,212886}
    for row in trials.values():
        loss, ack = row['loss_tick'], row['ack_tick']
        if loss:
            row['release_margin_ps'] = fall(loss)-oe[max(t for t in oe if t<=loss)]
            if drive[ack]:
                row.update(sink_ps=oe[ack], release_ps=oe[ack+120], width_ps=oe[ack+120]-oe[ack])
    margin = min(((t+90)*1000000+500030)//60-ps for t,ps in oe.items())
    return dict(kbit_s=500, oe_edges=len(oe), strict_exclusion=not overlaps,
                min_oe_to_75pct_ps=margin,
                same_low_overlap_ps={str(t):w for t,w in overlaps.items()}, jobs=trials)


def rise(tick):
    return ((2*tick+1)*500000 + 30)//60  # pins.sv carry at 60 MHz


def decode(stim, pins, edges, bus):
    peer, starts = bytearray(), []
    for row in stim.splitlines():
        count, value = row.split()
        n, w = int(count), int(value, 16)
        assert n > 0 and w < 0x40000
        if not w & 0x800:  # six clocks of UI3 low, then SOF
            assert n == 6
            starts.append(len(peer)+n)
        peer.extend(bytes([w & 1])*n)
    fall = pins.splitlines()
    assert len(fall) == len(peer) == 262838 and len(starts) == len(case.CASES) == 9
    wire = [(0, 1)]
    for row in bus.splitlines():
        when, bit = map(int, row.split())
        assert when >= wire[-1][0] and bit == 1-wire[-1][1]
        wire.append((when, bit))
    outputs = [(0, int(fall[10], 16))]
    for row in edges.splitlines():
        tick, offset, word = row.split()
        outputs.append((rise(int(tick))+int(offset), int(word, 16)))

    def sample(events, t):
        i = bisect_left(events, (t,))
        assert i == len(events) or events[i][0] > t, ('sampling race', t)
        return events[i-1][1]

    # Frame widths, including intermission, from the frozen nine-job schedule.
    results = {}
    for job, start, width in zip(case.CASES, starts, (57,58,60,58,57,58,58,63,59)):
        name, _, ident, data, loss, status = job
        line = outside = local = ''
        for i in range(width):
            tick = start + 120*i + 90
            t = rise(tick)
            level, word = sample(wire, t), sample(outputs, t)
            assert not word & 1 and word == int(fall[tick], 16), ('output', name, i)
            released = 1-(word >> 8 & 1)
            assert level == (peer[tick] & released), ('resolved wire', name, i)
            line += str(level)
            outside += str(peer[tick])
            local += str(released)
        ack = width - (18 if status == 1 else 12)
        if loss is None:
            assert [i for i,b in enumerate(outside) if b == '0'] == ([ack] if status == 0 else [])
            assert local[ack] == '1', 'self ACK'
        else:
            assert outside[:ack] == line[:ack] and outside[ack:] == '1'*(width-ack)
            assert local[:loss] == outside[:loss] == control[:loss] and outside[loss] == '0'
            assert [i for i in range(loss, width) if local[i] == '0'] == (
                [ack] if status == 2 else []), ('withdrawal', name)
        if name == 'control':
            control = line
        if name == 'lost0':
            clean = line
        if status == 3:
            try:
                case.decode(line)
            except AssertionError as exc:
                assert str(exc) == name
            else:
                raise AssertionError(('accepted invalid', name))
            # Require exactly the intended fault relative to the observed 402/36
            # and an empty ACK. Flipping CRC bit 0 removes its final stuff bit.
            silent = clean[:46] + '1' + clean[47:]
            k = {'crc': 43, 'stuff': 17, 'delimiter': 45}[name]
            assert line == silent[:k] + '0' + silent[k+1+(name == 'crc'):]
        else:
            decoded = case.decode(line, status == 1)
            assert decoded[:2] == (ident, data) and decoded[4] == ack, name
        results[name] = dict(sof=start, samples=line, loss=loss,
                             ack_owner=('peer','none','Atlas','none')[status])
    return results


def boundary(i):
    return (i*1000000+30)//60


def verify(stim,pins,edges,bus):
    peer,events,starts=bytearray(),[],[]
    for line in stim.splitlines():
        n,v=line.split()
        n,v=int(n),int(v,16)
        assert v&254==254 and n>0
        if v==0x3f4ff and n==6:
            starts.append(len(peer)+6)
        if (peer[-1] if peer else 1)!=v&1:
            events.append((boundary(len(peer)),0,v&1))
        peer.extend(bytes([v&1])*n)
    assert len(peer)==262838 and len(starts)==9
    drives,old={},1
    for row in edges.splitlines():
        t,d,w=row.split()
        t,d,w=int(t),int(d),int(w,16)
        assert (w & 0xfefeff)==0xf20000,'high drive or wrong pad'
        level=1-((w>>8)&1)
        if level!=old:
            when=rise(t)+d
            drives.setdefault(t,[]).append((when,level))
            events.append((when,1,level))
            old=level
    # Track the two releases independently. A low bus alone cannot prove withdrawal.
    levels=[1,1]
    expected=bytearray()
    overlaps=[]
    previous=0
    for when,source,level in sorted(events):
        assert when>previous and levels[source]!=level
        previous=when
        before=sum(levels)
        levels[source]=level
        after=sum(levels)
        if not after:
            overlaps.append([when,None])
        if not before:
            overlaps[-1][1]=when
        if (before==2)!=(after==2):
            expected.extend(f'{when} {int(after==2)}\n'.encode())
    assert levels==[1,1] and bus==expected,'resolved event stream'
    words=[int(w,16) for w in pins.splitlines()]
    assert len(words)==len(peer) and all(w&0xfefeff==0xf20000 for w in words)
    local=bytes(1-((w>>8)&1) for w in words)
    # Recognize only legal ACK windows, before any hash or golden-pin comparison.
    idle=0
    losses={}
    for job,a in zip(case.CASES,starts):
        name,_,_,_,cut,status=job
        width=len(case.peer(job)[0])
        end=a+120*width
        assert all(local[idle:a]) and all(peer[idle:a])
        idle=end
        if cut is None:
            continue
        loss=a+cut*120
        ack=end-12*120
        assert peer[a:loss]==local[a:loss] and peer[loss]==0
        assert all(peer[ack:ack+121])
        for t,changes in drives.items():
            if loss<=t<end:
                for _,level in changes:
                    if not level:
                        if t==ack and status!=2:
                            raise ValueError('false ACK')
                        if t!=ack or status!=2:
                            raise ValueError('forbidden sink after arbitration loss')
        assert all(local[loss:ack]) and all(local[ack+120:end])
        assert local[ack:ack+120]==bytes([int(status!=2)])*120
        last=max(when for t,changes in drives.items() if t<=loss for when,l in changes if l)
        assert last<rise(loss+90)
        row=dict(loss_tick=loss, released_before_sample_ps=rise(loss+90)-last)
        if status==2:
            start,stop=drives[ack][0][0],drives[ack+120][0][0]
            assert boundary(ack)<start<rise(ack+90)<stop<rise(ack+210)
            row.update(ack_tick=ack, assertion_ps=start-boundary(ack), width_ps=stop-start,
                       release_in_delimiter_ps=stop-boundary(ack+120))
        losses[name]=row
    assert all(local[idle:]) and all(peer[idle:])
    timings=inspect(edges,pins,60,len(peer)-13)
    assert timings['clear_event']['after_fall_ps']==measure(),'terminal clear'
    samples=decode(stim,pins,edges,bus)
    wire=[(0,1)]+[tuple(map(int,l.split())) for l in bus.splitlines()]
    # Exactly one transition where consecutive resolved falling levels differ,
    # none where they agree. This includes gaps, delimiter tails and reset.
    index=0
    for t,(p,q) in enumerate(zip(peer,local)):
        if p&q!=wire[index][1]:
            index+=1
            when,value=wire[index]
            assert value==p&q and boundary(t)<=when<boundary(t+1)
    assert index+1==len(wire)
    bits=shared=0
    prior=following=10**12
    for name,row in samples.items():
        for i,s in enumerate(row['samples']):
            t=row['sof']+120*i
            assert local[t:t+120]==local[t:t+1]*120 and peer[t:t+120]==peer[t:t+1]*120
            assert local[t]&peer[t]==int(s)
            # Also evaluate exact 75% of the peer period, half a clock before
            # the firmware fixture's tick +90 rising edge.
            center=boundary(t)+1500000
            ix=bisect_left(wire,(center,))
            assert wire[ix-1][1]==int(s)
            prior=min(prior,center-wire[ix-1][0])
            if ix<len(wire):
                following=min(following,wire[ix][0]-rise(t+90))
            assert prior>0 and following>0
            if local[t]==peer[t]==0:
                assert row['loss'] is not None and i<row['loss'],'shared zero outside common prefix'
                shared+=1
            bits+=1
    assert bits==528 and shared==46
    return dict(bits=bits,shared_zeros=shared,wire_edges=len(expected.splitlines()),
                overlapping_low_intervals=len(overlaps),losses=losses,
                before_peer_sample_ps=prior,after_chip_sample_ps=following,
                output_transitions=timings['bit_transitions'])


def rising(bus):
    result=bytearray()
    changes=iter(tuple(map(int,row.split())) for row in bus.splitlines())
    nxt=next(changes,None)
    level=1
    for tick in range(262838):
        when=rise(tick)
        while nxt and nxt[0]<when:
            level=nxt[1]
            nxt=next(changes,None)
        assert not nxt or nxt[0]>when
        result+=b'1\n' if level else b'0\n'
    assert level and not nxt
    return bytes(result)


def attack(check, stim, pins, edges, bus):
    """Run before any receipt comparison. Return the actual checker failures."""
    if not __debug__:
        raise ValueError("enable assertions")
    positive = check(stim, pins, edges, bus)
    peer = bytearray()
    for row in stim.splitlines():
        count, word = row.split()
        peer.extend(bytes([int(word, 16) & 1]) * int(count))
    assert len(peer) == 262838 and len(pins) == 7*len(peer)
    # Copy the good ID10-loss ACK's measured sink and release delays.
    assert b'209864 2166 f30100\n209984 2063 f30000\n' in edges
    failures = {}
    # ID10 lost at 204464. Winner drives bits 12..16 low. Bit 14
    # lies well inside, even with port delays. CRC-fault ACK is bit 45.
    for name, start, width in [('hidden', 204344+14*120, 120),
                               ('edge-only', 204344+14*120, 0),
                               ('false-ack', 226250+45*120, 120)]:
        end = start + width
        outside = int(name == 'false-ack')
        assert peer[start-1:end+2] == bytes([outside]) * (width+3)
        assert pins[7*(start-1):7*(end+2)] == b'f30000\n' * (width+3)
        altered = pins[:7*start] + b'f30100\n'*width + pins[7*end:]
        outputs, wire = edges.splitlines(), bus.splitlines()
        assert not any(start <= int(row.split()[0]) <= end for row in outputs)
        lo = (start*1000000 + 500030)//60 + 2166
        hi = (end*1000000 + 500030)//60 + (2063 if width else 3166)
        # No other wire transitions during the injection. With the peer
        # sinking, either Atlas state resolves low for the entire interval.
        before = [row for row in wire if int(row.split()[0]) < lo]
        assert int(before[-1].split()[1]) == outside
        assert not any(lo <= int(row.split()[0]) <= hi for row in wire)
        outputs += [f'{start} 2166 f30100'.encode(),
                    f'{end} {2063 if width else 3166} f30000'.encode()]
        if outside:
            wire += [f'{lo} 0'.encode(), f'{hi} 1'.encode()]

        def pack(rows):
            return b''.join(s+b'\n' for s in sorted(rows,key=lambda r:int(r.split()[0])))

        resolved = pack(wire)
        assert (resolved == bus) == (outside == 0)
        assert (altered == pins) == (width == 0)
        try:
            check(stim, altered, pack(outputs), resolved)
        except (AssertionError, ValueError) as err:
            failures[name] = str(err)
        else:
            raise AssertionError(f'{name} survived')
    return positive, failures
