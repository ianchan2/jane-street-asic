"""Synthetic clocked devices. Each recording begins with output 1 before tick 0."""

from random import Random


def _exposure(q, bit):
    # An overload sample adds twice as much heat as one quiet tick removes.
    return min(7, q + 2) if bit else max(0, q - 1)


def _fifo(q, bit):
    # Three entries. An unsuccessful push sets a warning. An empty pop clears it.
    warning, depth = divmod(q, 4)
    if bit:
        return 7 if depth == 3 else 4 * warning + depth + 1
    return 0 if depth == 0 else 4 * warning + depth - 1


def _encoder(q, bit):
    # One physical detent per tick, read through a three-track Gray wheel.
    position = q ^ (q >> 1) ^ (q >> 2)
    position = (position + (1 if bit else -1)) % 8
    return position ^ (position >> 1)


def _sync(q, bit):
    # Keep the longest suffix that could still be part of this serial marker.
    marker = "1011011"
    seen = marker[:q] + str(bit)
    return next(n for n in range(7, -1, -1) if seen.endswith(marker[:n]))


def _dwell(q, bit):
    # Current contact polarity and duration, capped at four samples.
    level, age = divmod(q, 4)
    return 4 * bit + (min(3, age + 1) if bit == level else 0)


def _frame(q, bit):
    # Two-bit phase and running odd parity. Keep parity visible at frame end.
    parity, phase = divmod(q, 4)
    if phase == 0:
        parity = 0
    return 4 * (parity ^ bit) + (phase + 1) % 4


def _conveyor(q, bit):
    # Pocket 0 enters the optical inspection line. Pocket 2 leaves each tick.
    return ((q << 1) & 7) | bit


def _scales(q, bit):
    # Three weigh stations rotate past one reader. Each pulse changes the
    # occupancy of the returning station, from empty to loaded or vice versa.
    returning = (q & 1) ^ bit
    return (q >> 1) | (returning << 2)


_MODELS = (
    ("thermal_exposure", _exposure),
    ("fifo_warning", _fifo),
    ("gray_encoder", _encoder),
    ("serial_sync", _sync),
    ("contact_dwell", _dwell),
    ("frame_parity", _frame),
    ("inspection_conveyor", _conveyor),
    ("rotary_scales", _scales),
)


def _samples(rng, count):
    return "".join("1" if rng.random() < 0.5 else "0" for _ in range(count))


def _lesson_inputs():
    rng = Random(73017)
    return [
        "0" * 16 + "1" * 16,
        "1" * 16 + "0" * 16,
        "01" * 16,
        "10000001" * 4,
        "10110110" * 4,
        "10110111" * 4,
        *(_samples(rng, 64) for _ in range(4)),
    ]


def _exam_input(index):
    rng = Random(84011 + index)
    # Each 32-tick stress segment interrupts a fresh 224-tick random drive.
    stresses = (
        "1" * 32, "0" * 32, "10" * 16, "00000001" * 4,
        "11111110" * 4, "0110" * 8, "1011011011010" * 2 + "101101",
        "00111000" * 4,
    )
    return "".join(_samples(rng, 224) + burst for burst in stresses)


def _record(step, bits):
    q = 1
    outputs = []
    for bit in bits:
        q = step(q, int(bit))
        if not 0 <= q <= 7:
            raise ValueError("invalid device output")
        outputs.append(str(q))
    return bits, "".join(outputs)


def _check(traces, observed):
    covered = set()
    for inputs, outputs in traces:
        if len(inputs) != len(outputs):
            raise ValueError("misaligned recording")
        previous = "1"
        for bit, output in zip(inputs, outputs):
            key = previous, bit
            covered.add(key)
            if observed.setdefault(key, output) != output:
                raise ValueError("inconsistent recording")
            previous = output
    if len(covered) != 16:
        raise ValueError("incomplete coverage")


def records():
    """Return fresh name, lessons and exam fields with post-tick octal outputs."""
    result = []
    for index, (name, step) in enumerate(_MODELS):
        lessons = [_record(step, bits) for bits in _lesson_inputs()]
        exam = _record(step, _exam_input(index))
        observed = {}
        _check(lessons, observed)
        _check([exam], observed)
        if len(exam[0]) != 2048:
            raise ValueError("exam mismatch for " + name)
        result.append(dict(name=name, lessons=lessons, exam=exam))
    return result
