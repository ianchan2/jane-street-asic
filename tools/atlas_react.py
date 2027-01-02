# SPDX-License-Identifier: Apache-2.0
"""Compile a Python transition rule into a lane A bank. See docs/react.md."""
from dataclasses import dataclass
from struct import pack

if __package__:
    from . import atlas_asm as asm
else:
    import atlas_asm as asm


def _check(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in {low}..{high}")


def _bit(value, name):
    if type(value) not in (bool, int) or value not in (0, 1):
        raise ValueError(f"{name} must be 0 or 1")
    return int(value)


def pack_table(rule, mode=0):
    """Call rule once per address, in order. Return eight private bytes.

    Mode 0 takes (dout >> 1, ui3, ui4), 1 and 2 take (dout, ui4),
    and 3 takes ((dout >> 1) & 1, uio0, ui3, ui4). Return a pair
    (next_dout, capture_enable). The low bit of dout drives UO1.
    """
    _check(mode, 0, 3, "mode")
    width = (2, 1, 1, 3)[mode]
    table = bytearray(8)
    for address in range(16):
        pins = [(address >> k) & 1 for k in reversed(range(width))]
        try:
            dout, capture = rule(address >> width, *pins)
            _check(dout, 0, 7, "next_dout")
            row = dout | (_bit(capture, "capture_enable") << 3)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"rule at address {address}: {exc}") from exc
        table[address // 2] |= row << (4 * (address % 2))
    return bytes(table)


def react_words(ticks, mode=0, capture_reply=False):
    """A contiguous run, split into instructions of at most 256 clocks each."""
    _check(ticks, 1, 256 * 256, "ticks")
    _check(mode, 0, 3, "mode")
    base = 0x0800 | (mode << 9) | (_bit(capture_reply, "capture_reply") << 8)
    return tuple(base | min(255, ticks - start - 1) for start in range(0, ticks, 256))


@dataclass(frozen=True)
class Program:
    table: bytes
    words: tuple[int, ...]
    run: int
    setup = bytes(range(8))

    @property
    def jobs(self):
        """(entry page, payload) pairs. Drain and check setup before page 1."""
        return tuple((0, i) for i in self.setup) + ((1, self.run),)

    @property
    def bank(self):
        return pack(">256H", *self.words)

    @property
    def image(self):
        """Cold image, default map, one-byte jobs, B through F each HALT."""
        idle = pack(">256H", asm.encode("HALT"), *([asm.PAD] * 255))
        return pack(">HHH", asm.PROFILE, 0x1111, 0x1100) + self.bank + idle * 5


def _loader(table):
    # X_PAYLOAD, eight JXZs separated by decrements, then a fault for
    # every other payload. Each branch loads, echoes and commits one byte.
    select = [asm.encode("X_PAYLOAD")]
    stores = []
    first_store = 2 * len(table) + 1
    for index, value in enumerate(table):
        if index:
            select.append(asm.encode("ADDI", 255))
        select.append(asm.encode("JXZ", first_store + len(stores)))
        stores.extend((asm.encode("LDX", value), asm.encode("RX_X"),
                       asm.encode("PSTORE", index)))
    return select + [asm.encode(".BAD_COMMAND")] + stores


def compile_react(rule, ticks, *, mode=0, capture_reply=False, initial=0,
                  prefix=(), suffix=(), payload=0):
    """Build page 0 setup and page 1 execution for one-byte jobs on A.

    Page 1 sets all three outputs to initial, executes prefix, reacts for
    ticks clocks, executes suffix and halts. Extra words are raw encodings.
    The caller owns their legality, branch addresses and timing.
    """
    _check(initial, 0, 7, "initial")
    _check(payload, 0, 255, "payload")
    body = react_words(ticks, mode, capture_reply)
    run = (asm.encode("MASK", 0, 7, initial, 1), *prefix, *body, *suffix, asm.encode("HALT"))
    if len(run) > 192:
        raise ValueError("run exceeds the 192 words available from PC 64")
    for pc, word in enumerate(run, 64):
        _check(word, 0, 65535, f"word at A[{pc}]")
    table = pack_table(rule, mode)
    loader = _loader(table)
    words = [asm.PAD] * 256
    words[:len(loader)] = loader
    words[64:64+len(run)] = run
    return Program(table, tuple(words), payload)


def learn(lessons, ticks):
    """Compile a fully observed one-bit device from reset-aligned examples.

    A lesson is a pair of strings. Input digits are binary. Each octal
    digit gives the three outputs after that sample. Each recording starts
    at 001. Require every transition and reject inconsistent observations.
    """
    observed = {}
    for inputs, outputs in lessons:
        if not inputs or len(inputs) != len(outputs):
            raise ValueError("need one response per input")
        old = 1
        for bit, digit in zip(inputs, outputs):
            if bit not in "01" or digit not in "01234567":
                raise ValueError("expected binary inputs and octal outputs")
            key = old, int(bit)
            old = int(digit)
            if observed.setdefault(key, old) != old:
                raise ValueError(f"conflicting observations for {key}")
    if len(observed) != 16:
        raise ValueError(f"only {len(observed)} of 16 transitions observed")

    def reply(state, bit):
        return observed[state, bit], True

    return compile_react(reply, ticks, mode=2, capture_reply=True, initial=1)
