# SPDX-License-Identifier: Apache-2.0
"""Independent behavioral models. Each call starts immediately after reset."""


def _trainer(bits):
    credit = 1  # Reset supplies one advance credit.
    high = False
    for bit in bits:
        if bit == "1":
            if high:
                credit = 0  # Restart on a repeated high, including rearm.
            high = True
        elif high:
            if credit < 3:
                credit += 1
                high = False
            # The fourth rising edge stretches the high across any low gap.
        else:
            credit = max(0, credit - 1)
        yield "1" if high else "0"


def _biphase(bits):
    decoded = "1"
    samples = iter(bits)
    for first in samples:
        yield decoded
        second = next(samples, None)
        if second is None:
            return
        if first != second:
            decoded = second
        yield decoded


def _relay(bits):
    level = 4
    enabled = True
    for bit in bits:
        if bit == "1":
            level = min(4, level + (1 if enabled else 2))
        else:
            level = max(0, level - (2 if enabled else 1))
        if level in (0, 4):
            enabled = level == 4
        yield "1" if enabled else "0"


def _divider(bits):
    # Count elapsed phase steps on an unbounded timeline.
    elapsed = 0
    for bit in bits:
        elapsed += 3 if bit == "1" else 1
        yield "1" if elapsed % 7 >= 4 else "0"


def _windows():
    """Extend a ten-bit window with 1 whenever that word is still unseen."""
    prefix = "0" * 10
    seen = {prefix}
    stream = [prefix]
    while len(seen) < 1024:
        tail = prefix[1:]
        bit = "0" if tail + "1" in seen else "1"
        prefix = tail + bit
        if prefix in seen:
            raise RuntimeError("Repeated ten-bit window")
        seen.add(prefix)
        stream.append(bit)
    return "".join(stream)


def _stimulus(probe):
    # A directed opening, every ten-bit word, then swept pulse widths.
    stream = probe * 4 + _windows()
    for width in range(1, 19):
        stream += "0" * width + "1" * width + "01" * width
    return (stream + probe * 4 + "10" * 512)[:2048]


def exam(name):
    """Return (input, post-clock output) as two 2048-character bit strings."""
    if name == "trainer":
        # Compare the shortest discriminator with one credit and none.
        probe = "101010" + "110000" + "101010" + "0000011"
        # Double the third high, then test whether it really erased all credit.
        probe += "0000" + "10101101010" + "0000" + "101001010101010100011"
        model = _trainer
    elif name == "biphase":
        # Valid pairs, invalid pairs, then a one-tick phase shift.
        probe = "10000011110111110000" + "0" + "0110100111000110"
        model = _biphase
    elif name == "relay":
        # Skim both thresholds before crossing, then reverse immediately.
        probe = "010" + "0010100110101" + "1101011001010" + "001100110011"
        model = _relay
    elif name == "divider":
        # Full turns at both rates, followed by one-tick slips.
        probe = "0" * 7 + "1" * 7 + "01" * 7 + "00011" * 3
        model = _divider
    else:
        raise KeyError(name)
    inputs = _stimulus(probe)
    return inputs, "".join(model(inputs))
