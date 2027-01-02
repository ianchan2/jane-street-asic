# SPDX-License-Identifier: Apache-2.0
"""Offline REACT compiler checks. The lane model only runs existing setup words."""
from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "test")]
import atlas_asm as asm
import atlas_host as host
from atlas_react import compile_react, pack_table, react_words


def example():
    source = (ROOT / "docs" / "react.md").read_text(encoding="utf-8")
    scope = {}
    exec(source.split("```python\n", 1)[1].split("```", 1)[0], scope)
    return scope["p"]


class React(unittest.TestCase):
    def test_listing(self):
        for word in range(0x800, 0x1000):
            self.assertEqual(asm.encode(*asm.decode(word)), word)
        image = example().image
        self.assertEqual(asm.assemble(asm.disassemble(image, pages={"A":[0,1]})), image)
        template = "".join(f".lane {k}\nHALT\n" for k in "ABCDEF")
        for k in "BCDEF":
            with self.assertRaisesRegex(ValueError, "requires lane A"):
                asm.assemble(template.replace(f".lane {k}\n", f".lane {k}\nREACT 2 INPUT 8\n"))
        for command in ["REACT 0 INPUT 0", "REACT 1 REPLY 257", "REACT 4 INPUT 10"]:
            with self.assertRaises(ValueError):
                asm.assemble(template.replace(".lane A\n", ".lane A\n"+command+"\n"))

    def test_row_order(self):
        def two(state, a, b):
            return (state % 2) * 4 + a * 2 + b, state >= 2

        def one(state, data):
            return (state % 4) * 2 + data, state >= 4

        def three(state, enable, a, b):
            return enable * 4 + a * 2 + b, state

        for mode, rule in enumerate((two, one, one, three)):
            self.assertEqual(pack_table(rule, mode), bytes.fromhex("1032547698badcfe"))

    def test_words(self):
        for mode in range(4):
            for reply in (0, 1):
                base = 0x800 + 512 * mode + 256 * reply
                for n in range(256):
                    self.assertEqual(react_words(n + 1, mode, reply), (base + n,))
                self.assertEqual(react_words(513, mode, reply),
                                 (base + 255, base + 255, base))

    def test_example(self):
        p = example()
        self.assertEqual(p.table.hex(), "b07c38f429e5a16d")
        self.assertEqual(p.jobs, tuple((0, i) for i in range(8)) + ((1, 0),))
        self.assertEqual(p.words[64:67], (0xE380, 0x0909, 0))
        self.assertEqual(p.image[6:518], p.bank)
        self.assertEqual(len(host.boot_stream(p.image)), 6158)
        self.assertEqual(len(host.replacement("A", p.bank)), 8226)
        # Independent walk of the packed rows for the synchronized example.
        dout = rx = 0
        for pair in (1, 3, 3, 2, 0, 3, 1, 0, 2, 3):
            index = (dout // 2) * 4 + pair
            row = (p.table[index // 2] >> (4 if index % 2 else 0)) & 15
            dout = row & 7
            if row & 8:
                rx = (2 * rx + (dout & 1)) % 256
        self.assertEqual((dout, rx), (6, 0xF0))

    @unittest.skipUnless(sys.version_info >= (3, 10), "lane model requires Python 3.10")
    def test_setup(self):
        from lockstep.run import Job, Lane
        p = example()
        code = [("BAD", word) if word in (asm.PAD, 0xC5FF) else asm.decode(word)
                for word in p.words[:64]]
        memory = bytearray(8)

        def setup(payload, deadline=0):
            job = Job("setup", code, (payload,), deadline=deadline)
            lane = Lane(job, memory, Counter())
            for tick in range(32):
                lane.edge(tick)
                if not lane.busy:
                    return tick, lane.published
            self.fail("setup did not terminate")

        self.assertEqual(setup(1, deadline=8), (9, [0x105]))
        self.assertEqual(memory, bytes(8))
        for i in p.setup:
            self.assertEqual(setup(i), (7 + 2*i, [p.table[i]]))
            self.assertEqual(memory, p.table[:i+1] + bytes(7-i))
        for i in range(8, 256):
            self.assertEqual(setup(i), (18, [0x104]))
            self.assertEqual(memory, p.table)

    def test_composition_and_limits(self):
        def hold(state, bit):
            return state, False

        p = compile_react(hold, 257, mode=1, initial=5, prefix=(asm.encode("DELAY", 5),),
                          suffix=(asm.encode("X_RX"),), payload=193)
        self.assertEqual(p.words[64:70], (0xE3A8, 0x6004, 0x0AFF, 0x0A00, 0xC012, 0))
        self.assertEqual(p.jobs[-1], (1, 193))
        self.assertEqual(compile_react(hold, 48640, mode=2).words[254:], (0x0CFF, 0))
        for ticks in (0, -1, 1.5, True, 48641):
            with self.assertRaises(ValueError):
                compile_react(hold, ticks, mode=2)
        for option in (dict(initial=8), dict(payload=256), dict(capture_reply=2),
                       dict(prefix=(-1,)), dict(suffix=(65536,))):
            with self.assertRaises(ValueError):
                compile_react(hold, 1, mode=1, **option)
        for row in ((8, 1), (2, -1), (1, 0.0), (1,), None):
            with self.assertRaisesRegex(ValueError, "address 0"):
                pack_table(lambda *_: row)
        with self.assertRaises(ValueError):
            pack_table(hold, 4)


if __name__ == "__main__":
    unittest.main()
