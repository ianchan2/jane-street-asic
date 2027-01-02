# Eight synthetic wire recordings

Call `devices.records()` with Python 3. Each device has a name, ten lessons
(448 ticks total) and one 2,048-tick exam. Each pair contains input bits and
octal output digits. Start each pair with output 1. The first digit
is the output **after** applying the first input. No reset occurs inside a pair.

| Model | What the three wires show |
|---|---|
| Thermal exposure | A score that rises by two on overload and falls by one otherwise, limited to 0–7. |
| FIFO warning | A three-entry queue's depth and a latched warning. A failed push sets the warning and a failed pop clears it. |
| Gray encoder | Position of an eight-detent wheel, moving one step clockwise on 1 or backward on 0. |
| Serial sync | Length of the longest suffix matching a prefix of `1011011`, including overlaps. |
| Contact dwell | Contact level and the current run length minus one, capped at three. |
| Frame parity | Bit count modulo four and odd parity so far. At phase zero the completed frame's parity remains visible for one tick. |
| Inspection conveyor | Occupancy of three belt pockets. A new sample enters the low bit and the oldest leaves. |
| Rotary scales | Three station occupancies. Each step rotates right and a pulse toggles the station returning to the high bit. |

Lessons combine fixed corner cases with four random runs from Python
`Random(73017)`. Exams use independent generators seeded with 84011 through
84018 in table order. Each interleaves eight 224-tick random runs with
32-tick bursts, including held levels, isolated pulses and overlapping markers.
Each draw below 0.5 yields a one. Both sets separately visit every combination
of prior output and input. The generator checks coverage and consistency.

These are idealized digital models, with no analog effects, timing faults or
hidden memory. The exams exercise new sequences of learned transitions.
They cannot establish behavior on unknown transitions or real hardware.
