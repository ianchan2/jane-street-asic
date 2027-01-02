<!-- SPDX-License-Identifier: Apache-2.0 -->

# Four small synchronous devices

The device descriptions, test code and these notes are licensed under the
[Apache License, Version 2.0](https://www.apache.org/licenses/LICENSE-2.0).

On the reset edge the device ignores the input and enters the zero-based
state in `reset`. The reset reply is `reply[reset]`. On each later edge
use `next[state][input]` and read the **new** state's reply. Calling
`exam(name)` in `exam.py` returns two strings of 2,048 bits each. The
second contains one reply per data edge and omits the reset reply. Each
call starts fresh. The models work directly from the rules below.

| Name | Reset state | Reset reply | States with reply 0 / 1 | Transitions exercised | Fewest visits per transition | Max distinguishing depth (bits) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| trainer | 2 | 0 | 4 / 4 | 16 / 16 | 19 | 6 |
| biphase | 3 | 1 | 3 / 3 | 12 / 12 | 81 | 2 |
| relay | 7 | 1 | 4 / 4 | 16 / 16 | 28 | 3 |
| divider | 0 | 0 | 4 / 3 | 14 / 14 | 133 | 2 |

## Behavior

* **trainer** qualifies a pulse train. Reset starts low with one advance
  credit to shorten the first acquisition. A high raises the line. A
  second high while the line is high restarts the train with zero credit
  and the line still high. A low following a high earns one credit and
  lowers the line unless three credits are already held. With three
  credits the line stretches high through all subsequent lows until a
  high rearms it. A low while the line is low costs one credit, down to
  zero. The state number is twice the credit plus the line level.
* **biphase** decodes Manchester pairs. Reset leaves the line high and
  starts a new pair. The first sample holds the last reply. On the second
  sample, 01 decodes high, 10 decodes low, and 00 or 11 preserves the
  last reply. Invalid pairs still consume both samples.
* **relay** has a reservoir from zero to four. Reset fills it and enables
  the relay. While enabled, a high adds one and a low removes two. While
  disabled, a high adds two and a low removes one. Clip at the limits.
  Empty disables the relay, full enables it, and intermediate levels
  retain the previous setting. The reply is the enabled flag.
* **divider** is a variable-rate seven-step oscillator. Reset sets phase
  zero. A low advances one step and a high advances three, wrapping at
  seven. Phases four through six drive the line high.

## Checks

The trainer's reset state 2 and its state 0 after one low both reply low.
For input `101010` they emit `101011` and `101010` respectively. No
shorter input separates them, and this is the only six-bit word that does.
Six is the maximum for eight distinguishable Moore states with both reply
values. The initial partition by reply has two classes. Each additional
input depth must add at least one class until the partition stabilizes.

Each exam combines directed probes, every ten-bit word as a contiguous
window, and a sweep of pulse widths. The trainer probe `10101101010`
from zero credit tests whether a doubled high truly discards prior credit.
All 8,192 post-clock replies agreed with table simulation. Every state
can reach every other state within its device. Exhaustive pair checks
distinguished every state pair, counting a different current reply as
depth zero. The models also matched table simulation from reset on all
131,070 nonempty binary words through length 16 per device.

As a sensitivity check, changing any one transition target, flipping any
one state's reply, or choosing any other reset state changed at least one
exam reply. This covers 368 target changes, 29 reply flips and 25 reset
changes across the four devices. Multiple simultaneous changes and
arbitrary implementations outside these tests remain unproven.
