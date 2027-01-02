# SPDX-License-Identifier: Apache-2.0
"""Assemble and check one six-lane 6AD8 SRAM image. Python 3.9+."""
import argparse
from graphlib import CycleError, TopologicalSorter
from hashlib import sha256
import json
from pathlib import Path
import re
import struct


LANES = "ABCDEF"
PROFILE = 0x6AD8
PAD = 0xFFFF
# In selector order. UIO starts at local selector 3. C assumes unflipped pads.
PADS = {
    "A": (("UI3", "UI4"), ("UO1", "UO2", "UO3"), ("UIO0",)),
    "B": (("UI5",), ("UO4",), ("UIO4",)),
    "C": (("UI7",), ("UO6",), ("UIO6", "UIO7")),
    "D": (("UI6",), ("UO7",), ("UIO2",)),
    "E": ((), ("UO5",), ("UIO1",)),
    "F": ((), (), ("UIO3", "UIO5")),
}
SCALAR = ("PIN", "SEND", "TAKE", "TEST", "WAIT")
BRANCH = ("J1", "JMP", "JLAST", "JRXZ", "JXZ")
TARGET = BRANCH + ("CALL", "LOOP")
MODES = ("Z", "OD", "PP0", "PP1")
IMMEDIATE = ("LDX", "XORI", "ANDI", "ADDI")
PORT = ("SLOT_LOAD", "SLOT_STORE", "SLOT_SEND")
ARMED = PORT + ("STATUS_LOAD", "STATUS_CLEAR")
PRIVATE = ("PLOAD", "PSTORE")
TERMINAL = ("HALT", "PSTORE", "SLOT_STORE", "SLOT_SEND", "STATUS_CLEAR")
STEP = ("CRC8", "CRC16", "NRZI", "MANCHESTER", "STUFF", "STUFF_NRZI")
FIXED = {
    0: "HALT", 0xA000: "RET", 0xC000: "PAYLOAD", 0xC001: "NEXT",
    0xC010: "TX_RX", 0xC011: "TX_X", 0xC012: "X_RX", 0xC013: "RX_X",
    0xC014: "X_XOR_RX", 0xC015: "X_PAYLOAD", 0xC0D0: "DLYREG",
    0xC530: "STATUS_LOAD", 0xC531: "STATUS_CLEAR", 0xC5FF: ".BAD_COMMAND",
    0xC600: "RESET_CODEC", 0xC601: "CRC_LO_X", 0xC602: "CRC_HI_X",
    0xC603: "X_CRC_LO", 0xC604: "X_CRC_HI", 0xC605: "LINE_X",
    0xC606: "POLY_LO_X", 0xC607: "POLY_HI_X",
    0xC720: "STAMP", 0xC721: "X_TLO", 0xC722: "X_THI",
}
# Base words and positions. Counts are encoded as N-1.
FIELDS = {
    "CRCP": (0xC608, (0,)),
    "REACT": (0x0800, (9, 8, 0)),
    "DELAY": (0x6000, (0,)), "BYTE": (0x7000, (0,)),
    "LOOP": (0x8000, (8, 0)), "CALL": (0x9000, (0,)),
    "MODE": (0xD000, (9, 7)), "MASK": (0xE000, (11, 7, 3, 0)),
    "CAP": (0xF000, (9, 8, 5, 4, 0)),
    **{name: (word, ()) for word, name in FIXED.items()},
    **{name: (i << 12, (9, 8, 0)) for i, name in enumerate(SCALAR, 1)},
    **{name: (0xB000 + i*256, (0,)) for i, name in enumerate(BRANCH)},
    **{name: (0xC100 + i*256, (0,)) for i, name in enumerate(IMMEDIATE)},
    **{name: (0xC500 + i*16, (0,)) for i, name in enumerate(PORT)},
    **{name: (0xC610 + i*8, (0,)) for i, name in enumerate(STEP)},
    **{name: (0xC700 + i*16, (0,)) for i, name in enumerate(PRIVATE)},
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def decode(word):
    """Decode spelling only. C5FF is an intentional fault pseudo-instruction."""
    require(type(word) is int and 0 <= word <= 65535, "expected 16-bit word")
    if word in FIXED:
        return (FIXED[word],)
    op, sub, lo = word >> 12, (word >> 8) & 15, word & 255
    pin, flag = sub >> 1, sub & 1
    if 0x0800 <= word <= 0x0fff:
        return "REACT", pin & 3, flag, lo+1
    if 1 <= op <= 5 and pin < 7:
        return SCALAR[op-1], pin, flag, lo+1
    if op == 6:
        return "DELAY", (word & 4095)+1
    if op == 7 and sub == 0:
        return "BYTE", lo
    if op == 8 and sub:
        return "LOOP", sub+1, lo
    if op == 9 and sub == 0:
        return "CALL", lo
    if op == 11 and sub < len(BRANCH):
        return BRANCH[sub], lo
    if op == 12:
        if 1 <= sub <= 4:
            return IMMEDIATE[sub-1], lo
        if sub == 5 and (lo >> 4) < 3 and (lo & 15) <= 3:
            return PORT[lo >> 4], lo & 3
        if sub == 6 and 8 <= lo < 16:
            return "CRCP", lo & 7
        if sub == 6 and 0x10 <= lo < 0x40:
            return STEP[(lo-0x10) >> 3], lo & 7
        if sub == 7 and (lo >> 4) <= 1 and (lo & 15) <= 7:
            return PRIVATE[lo >> 4], lo & 7
    if op == 13 and 3 <= pin <= 6 and lo & 127 == 0:
        return "MODE", pin, MODES[(word >> 7) & 3]
    if op == 14:
        group, mask, levels = sub >> 3, (word >> 7) & 15, (word >> 3) & 15
        if mask and not levels & ~mask and (group or mask < 8):
            return "MASK", group, mask, levels, (word & 7)+1
    if op == 15:
        src = lo >> 5
        if pin < 7 and src < 7 and (pin < 3) == (src < 3):
            return "CAP", pin, flag, src, (lo >> 4) & 1, (lo & 15)+1
    raise ValueError(f"reserved word {word:04X}")


def encode(op, *args):
    """Require exact operand preservation, including fields adjoining the opcode."""
    require(op in FIELDS, f"unknown instruction {op}")
    word, shifts = FIELDS[op]
    require(len(args) == len(shifts), f"{op} expects {len(shifts)} operands")
    values = list(args)
    if op == "MODE":
        require(values[1] in MODES, "MODE requires Z, OD, PP0 or PP1")
        values[1] = MODES.index(values[1])
    require(all(type(x) is int for x in values), "expected integer operand")
    if op in SCALAR + ("DELAY", "MASK", "CAP", "REACT"):
        values[-1] -= 1
    if op == "LOOP":
        values[0] -= 1
    for val, shift in zip(values, shifts):
        word |= val << shift
    require(decode(word) == (op, *args), f"{op} operand outside field range")
    return word


def number(token, limit=65535):
    require(re.fullmatch(r"(?:[0-9]+|0X[0-9A-F]+|0B[01]+)", token),
            f"unknown name or number {token}")
    value = int(token, 0 if token.startswith(("0X", "0B")) else 10)
    require(value <= limit, f"{token} exceeds {limit}")
    return value


def pads(pinmap=0):
    """Physical names at reset C orientation, in local selector order."""
    require(type(pinmap) is int and 0<=pinmap<8, "pinmap 0..7")
    p=list(range(8))
    for i,(a,b) in enumerate(((0,4),(2,1),(3,5))):
        if pinmap >> i & 1:p[a],p[b]=b,a
    return {lane:(ui,uo,tuple('UIO'+str(p[int(n[-1])]) for n in uio))
            for lane,(ui,uo,uio) in PADS.items()}

def parse(source):
    mapping = None
    banks = {}
    lane = None
    for line, raw in enumerate(source.splitlines(), 1):
        code = raw.partition("#")[0].strip()
        if not code:
            continue
        op, *args = code.upper().split()
        try:
            if op == ".PINMAP":
                require(lane is None and mapping is None and len(args)==1, "one .pinmap 0..7 before lanes")
                mapping = number(args[0],7)
                continue
            if op == ".LANE":
                require(len(args) in (1, 2) and args[0] in PADS, "use .lane A..F [COUNT]")
                lane = args[0]
                require(lane not in banks, f"duplicate lane {lane}")
                count = number(args[1], 8) if len(args) == 2 else 1
                require(count, "count must be 1..8")
                bank = banks[lane] = dict(count=count, cfg=None, labels={}, entries={},
                                          aliases={}, source={}, pinmap=mapping or 0)
                page = pc = 0
                continue
            require(lane is not None, "start with .lane A..F [COUNT]")
            if op == ".PAGE":
                require(len(args) == 1, "use .page 0..3")
                page = number(args[0], 3)
                pc = page * 64
                require(page not in bank["entries"], f"duplicate page {page}")
                bank["entries"][page] = None
            elif op == ".ORG":
                require(len(args) == 1, "use .org PC")
                pc = number(args[0], 255)
            elif op == ".DEADLINE":
                require(len(args) == 1 and bank["entries"].get(page) is None,
                        "use .deadline TICKS once per entry")
                bank["entries"][page] = number(args[0], 65535)
            elif op == ".CFG":
                require(len(args) == 1 and bank["cfg"] is None, "use .cfg 0..511 once per lane")
                bank["cfg"] = number(args[0], 511)
            elif op == ".PIN":
                require(len(args) == 2 and re.fullmatch(r"[A-Z_][A-Z0-9_]*", args[0]),
                        "use .pin ALIAS PAD")
                name, pad = args
                require(name not in bank["aliases"] and not re.fullmatch(r"(UIO?|UO)[0-9]+", name),
                        f"reserved or duplicate pin alias {name}")
                require(any(pad in group for group in pads(bank["pinmap"])[lane]), f"{lane} does not own {pad}")
                bank["aliases"][name] = pad
            elif op.endswith(":"):
                label = op[:-1]
                require(not args and re.fullmatch(r"[A-Z_][A-Z0-9_]*", label),
                        "put NAME: on its own line")
                require(label not in bank["labels"], f"duplicate label {label}")
                bank["labels"][label] = pc
            else:
                require(pc < 256, f"lane {lane} exceeds 256 words")
                require(pc not in bank["source"], f"overlapping word {lane}[{pc}]")
                if pc == 0:
                    bank["entries"].setdefault(0, None)
                bank["source"][pc] = (line, code, op, args)
                pc += 1
        except ValueError as exc:
            raise ValueError(f"line {line} {exc}") from None
    for lane in LANES:
        require(lane in banks and banks[lane]["source"], f"missing or empty lane {lane}")
        bank = banks[lane]
        require(bank["entries"], f"{lane} needs code at 0 or a .page declaration")
        for page in bank["entries"]:
            require(page*64 in bank["source"], f"{lane} entry {page*64} is empty")
        for label, pc in bank["labels"].items():
            require(pc in bank["source"], f"{lane} label {label} points into padding")
    return banks


def instruction(lane, bank, pc, op, args, armed):
    require(op in FIELDS, f"unknown instruction {op}")
    n = len(FIELDS[op][1])
    require(len(args) == n, f"{op} expects {n} operands")
    require(op not in ARMED or (lane == "A" and armed), f"{op} requires armed A")
    ins, outs, uio = pads(bank["pinmap"])[lane]
    used_pads = []

    def selector(token, write=False):
        dedicated = outs if write else ins
        name = bank["aliases"].get(token, token)
        if name in uio:
            p = 3 + uio.index(name)
        elif name in dedicated:
            p = dedicated.index(name)
        else:
            p = number(name, 6)
        require(p < len(dedicated) or 3 <= p < 3+len(uio),
                f"selector {p} unavailable for {op} on {lane}")
        if write and lane == "A" and armed:
            require(p < 3, "armed A reserves its UIO as input")
        used_pads.append(dedicated[p] if p < 3 else uio[p-3])
        return p

    def choice(token, names):
        return names.index(token) if token in names else number(token, len(names)-1)

    values = ()
    low = high = 1
    if op in SCALAR:
        p = selector(args[0], op in ("PIN", "SEND"))
        flag = choice(args[1], ("MSB", "LSB") if op in ("SEND", "TAKE") else ("LOW", "HIGH"))
        ticks = number(args[2], 256)
        values = p, flag, ticks
        high = 64*ticks if op == "WAIT" else ticks
        low = 1 if op == "WAIT" else ticks
    elif op == "REACT":
        require(lane == "A", "REACT requires lane A")
        mode = number(args[0], 3)
        low = high = number(args[2], 256)
        values = mode, choice(args[1], ("INPUT", "REPLY")), high
        used_pads.extend(ins[1:] if mode == 2 else ins)
        if mode == 3:
            used_pads.append(uio[0])
        used_pads.extend(outs)
    elif op == "CAP":
        p, src = selector(args[0]), selector(args[2])
        require((p < 3) == (src < 3), "CAP must use a single synchronization group")
        values = p, choice(args[1], ("LOW", "HIGH")), src, choice(args[3], ("LEVEL", "EDGE")), number(args[4], 16)
        high = 64*values[-1]
    elif op == "MODE":
        p = selector(args[0], True)
        require(p >= 3, "MODE requires a UIO")
        values = p, args[1]
    elif op == "MASK":
        group = choice(args[0], ("UO", "UIO"))
        width = len(uio if group else outs)
        mask, levels = number(args[1], (1 << width)-1), number(args[2], (1 << width)-1)
        for i in range(width):
            if mask & (1 << i):
                selector(str(3*group + i), True)
        low = high = number(args[3], 8)
        values = group, mask, levels, high
    elif op in TARGET:
        name = args[-1]
        target = bank["labels"][name] if name in bank["labels"] else number(name, 255)
        require(target in bank["source"], f"target {target} in padding")
        values = (target,)
        if op == "LOOP":
            require(target < pc, "LOOP must go backward")
            values = number(args[0], 16), target
        if op == "CALL":
            require(pc+1 in bank["source"], "CALL lacks return address")
    elif op == "DLYREG":
        high = 512
        if bank["cfg"] is not None:
            low = high = bank["cfg"]+1
    elif op == "DELAY":
        low = high = number(args[0], 4096)
        values = (high,)
    elif op in PRIVATE:
        values = (number(args[0], 7),)
    elif args:
        values = (number(args[0], 255),)
    word = encode(op, *values)
    return dict(pc=pc, op=op, operands=values, word=f"{word:04X}", pins=used_pads,
                image_offset=6+512*LANES.index(lane)+2*pc,
                ticks_min=low, ticks_max=high)


def drive_modes(modes, op, args):
    """Follow reachable UIO modes and enables. Treat an unknown SEND as possibly low."""
    state = list(modes)
    if op == "MODE":
        i, mode = args[0]-3, args[1]
        require(mode == "Z" or state[i] not in ("OD_ON", "PP_ON"),
                "select Z before changing a possibly enabled UIO")
        state[i] = mode
    writes = []
    if op in ("PIN", "SEND") and args[0] >= 3:
        writes = [(args[0]-3, args[1] if op == "PIN" else None)]
    if op == "MASK" and args[0]:
        writes = [(i, (args[2] >> i) & 1) for i in range(len(modes)) if args[1] & (1 << i)]
    for i, bit in writes:
        old = state[i]
        require(old != "Z", "cannot write a UIO in Z")
        if old in ("PP0", "PP1"):
            require(bit == int(old[-1]), "first push-pull write must explicitly match preset")
        state[i] = ("OD" if bit == 1 else "OD_ON") if old.startswith("OD") else "PP_ON"
    return tuple(state)


def analyze(lane, bank, rows, page, deadline):
    """Explore the engine's one return, one active loop and reserved byte count."""
    entry = page*64
    start = (entry, bank["count"], None, None, ("OD",)*len(PADS[lane][2]))
    graph, pending, reasons = {}, [start], set()
    while pending:
        state = pending.pop()
        if state in graph:
            continue
        require(len(graph) < 32768, "analysis exceeds 32768 states, split the program")
        graph[state] = []
        pc, left, ret, loop, modes = state
        where = f"{lane}[{pc}]"
        require(pc in rows, f"{where} execution reaches padding or overflows")
        row = rows[pc]
        op, args = row["op"], row["operands"]
        try:
            next_modes = drive_modes(modes, op, args)
        except ValueError as exc:
            raise ValueError(f"{where} {exc}") from None

        def go(dest, *, redirect=False, remaining=left, back=ret, repeat=loop):
            child = (dest, remaining, back, repeat, next_modes)
            graph[state].append((child, int(redirect)))
            pending.append(child)

        if op in TERMINAL:
            require(left == 1, f"{where} {op} with {left} bytes remaining")
        elif op == ".BAD_COMMAND":
            reasons.add("deliberate fault 4")
        elif op == "NEXT":
            require(left > 1, f"{where} NEXT on final byte")
            go(pc+1, remaining=left-1)
        elif op == "CALL":
            require(ret is None, f"{where} nested CALL")
            go(args[0], redirect=True, back=pc+1)
        elif op == "RET":
            require(ret is not None, f"{where} RET without CALL")
            go(ret, redirect=True, back=None)
        elif op == "LOOP":
            passes, target = args
            require(loop is None or loop[1] == pc, f"{where} nested LOOP")
            if loop is not None and loop[2] == 0:
                go(pc+1, repeat=None)
            else:
                remaining = passes-2 if loop is None else loop[2]-1
                go(target, redirect=True, repeat=(target, pc, remaining))
        elif op in BRANCH:
            if op not in ("JMP", "JLAST"):
                reasons.add("data-dependent branch")
            if op != "JLAST" or left == 1:
                dest = args[0]
                keep = loop if loop and loop[0] <= dest <= loop[1] else None
                go(dest, redirect=True, repeat=keep)
            if op != "JMP" and (op != "JLAST" or left != 1):
                go(pc+1)
        else:
            if op in ("WAIT", "CAP"):
                reasons.add("input-dependent polling or timeout")
            if op == "TEST":
                reasons.add("possible TEST fault")
            if op == "DLYREG" and bank["cfg"] is None:
                reasons.add("unbound or invalid CFG")
            go(pc+1)

    # Costs include the terminal issue. Only successful continuations contribute.
    # A cycle has no statically proven duration, even if another path can HALT.
    low = high = None
    try:
        order = TopologicalSorter({s: [child for child, _ in edges]
                                   for s, edges in graph.items()}).static_order()
        costs = {}
        for s in order:
            row = rows[s[0]]
            if row["op"] in TERMINAL:
                costs[s] = (1, 1)
            else:
                successors = [(costs[c], bubble) for c, bubble in graph[s] if c in costs]
                if successors:
                    costs[s] = (row["ticks_min"] + min(a+b for (a, _), b in successors),
                                row["ticks_max"] + max(z+b for (_, z), b in successors))
        if start in costs:
            low, high = (v+1 for v in costs[start])  # first issue at START + 2
            require(low < 65536, f"earliest finish {low} reaches watchdog 65536")
            if high >= 65536:
                reasons.add("possible watchdog at 65536")
        else:
            reasons.add("no successful terminal")
    except CycleError:
        reasons.add("possible cycle and watchdog at 65536")

    exact = None if reasons else high
    if deadline is not None:
        require(exact is not None, "deadline unproven: " + ", ".join(sorted(reasons)))
        require(exact <= deadline, f"finish at {exact} misses deadline {deadline}")
    issues = []
    if exact is not None:
        s, tick = start, 2
        while True:
            issues.append((s[0], tick))
            if not graph[s]:
                break
            ((child, bubble),) = graph[s]
            tick += rows[s[0]]["ticks_min"] + bubble
            s = child
        require(tick == exact, "timing walk disagrees with graph")
    return dict(entry=entry, states=len(graph), first_issue=2, deadline=deadline,
                path_min=low, path_max=high, exact_ticks=exact,
                warnings=sorted(reasons), issue_pc_tick=issues)


def compile_source(source, *, armed=False):
    """Return the load bytes and a JSON-compatible listing with entry timing."""
    require(type(armed) is bool, "armed must be boolean")
    banks = parse(source)
    counts = [banks[k]["count"] for k in LANES]
    require(not armed or counts[:2] == [1, 1], "ARM requires single-byte A and B")
    image = bytearray.fromhex(f"{PROFILE:04X}" + "".join(map(str, counts)) + format(banks["A"]["pinmap"],"02x"))
    for lane in LANES:
        bank = banks[lane]
        rows, words = {}, [PAD]*256
        for pc, (line, code, op, args) in sorted(bank["source"].items()):
            try:
                row = instruction(lane, bank, pc, op, args, armed)
            except ValueError as exc:
                raise ValueError(f"line {line} {lane}[{pc}] {exc}") from None
            rows[pc] = dict(row, line=line, source=code)
            words[pc] = int(row["word"], 16)
        del bank["source"]
        bank.update(rows=list(rows.values()), used=len(rows), free=256-len(rows))
        if bank["cfg"] is not None:
            require(any(r["op"] == "DLYREG" for r in rows.values()), f"{lane} unused CFG")
        timings = {}
        for page, deadline in sorted(bank["entries"].items()):
            try:
                timings[page] = analyze(lane, bank, rows, page, deadline)
            except ValueError as exc:
                raise ValueError(f"{lane} page {page} {exc}") from None
        bank["entries"] = timings
        image.extend(struct.pack(">256H", *words))
    return bytes(image), dict(profile=f"{PROFILE:04X}", bytes=len(image),
                              header=image[:6].hex().upper(), pinmap=image[5], pads=pads(image[5]), sha256=sha256(image).hexdigest(),
                              armed=armed, banks=banks,
                              timing="Ticks since START. Path bounds ignore faults and watchdog. "
                                     "Only exact_ticks checks deadlines. Assume requested page, "
                                     "verified CFG, no reset, abort or deselection.")


def assemble(source, *, armed=False):
    return compile_source(source, armed=armed)[0]


def disassemble(image, *, armed=False, pages=None):
    """Check and reconstruct a listing. Additional host entries need side information."""
    require(len(image) == 3078 and image[:2] == PROFILE.to_bytes(2, "big") and image[5] < 8,
            "expected 3078-byte 6AD8 image with pinmap 0..7")
    counts = image[2:5].hex()
    require(all(c in "12345678" for c in counts), "invalid count header")
    pages = {} if pages is None else pages
    require(set(pages) <= set(LANES), "unknown lane in pages")
    lines = [f".pinmap {image[5]}"]
    for i, lane in enumerate(LANES):
        words = struct.unpack_from(">256H", image, 6+512*i)
        entries = set(pages.get(lane, [0]))
        require(entries and all(type(p) is int and 0 <= p <= 3 and words[p*64] != PAD
                                for p in entries), f"{lane} invalid or empty entry page")
        lines.append(f".lane {lane} {counts[i]}")
        cursor = 0
        for pc, word in enumerate(words):
            if word == PAD:
                continue
            if pc % 64 == 0 and pc//64 in entries:
                lines.append(f".page {pc//64}")
            elif pc != cursor:
                lines.append(f".org {pc}")
            try:
                text = " ".join(map(str, decode(word)))
            except ValueError as exc:
                raise ValueError(f"{lane}[{pc}] {exc}") from None
            lines.append(f"  {text:<24} # {lane}[{pc:03d}] {word:04X}")
            cursor = pc+1
    source = "\n".join(lines)+"\n"
    require(assemble(source, armed=armed) == image, "reassembly mismatch")
    return source


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("--armed", action="store_true", help="require the single-byte A/B listener contract")
    cli.add_argument("--image", type=Path, help="create a new load image")
    cli.add_argument("--check", type=Path, help="require identical bytes before writing")
    view = cli.add_mutually_exclusive_group()
    view.add_argument("--json", action="store_true", help="print source map and timing per entry")
    view.add_argument("--list", action="store_true", help="print a reassembled numeric listing")
    args = cli.parse_args()
    try:
        image, report = compile_source(args.source.read_text(encoding="utf8"), armed=args.armed)
        if args.check:
            require(args.check.read_bytes() == image, "image bytes differ")
        if args.image:
            with args.image.open("xb") as output:
                output.write(image)
        if args.json:
            print(json.dumps(report, indent=2))
        elif args.list:
            print(disassemble(image, armed=args.armed, pages={
                lane: list(bank["entries"]) for lane, bank in report["banks"].items()}), end="")
        else:
            print(report["header"], len(image), "bytes", report["sha256"])
            for lane, bank in report["banks"].items():
                for page, entry in bank["entries"].items():
                    when = f"{entry['exact_ticks']} ticks" if entry["exact_ticks"] is not None else (
                        "unproven, " + ", ".join(entry["warnings"]))
                    cfg = "" if bank["cfg"] is None else f", verify CFG={bank['cfg']}"
                    print(f"{lane} page {page} ({bank['used']}/256 bank words) {when}{cfg}")
    except (OSError, ValueError) as exc:
        cli.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
