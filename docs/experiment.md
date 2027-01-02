# Six at once

The host starts six jobs in sequence. A waits for the SPI controller to select it, B for a UART start bit and D for a quadrature input. C, E and F start with programmed delays. The test bench schedules the inputs so that all six outputs change at tick **214342**. Two more runs change one input at a time, keeping the [six programs](../examples/extensions/mixed/six.asm) fixed.

![Pin transitions in three trials](simultaneous.svg)

The [routed delay replay](../timed/README.md) shows what happens within that clock period. The first and last transitions are 1,369 ps apart. The table gives the delay from the rising edge at tick 214342 to each wrapper event, using nominal interconnect, typical cells at 1.2 V and 25 °C, and ideal external drives.

| Delay | Change |
|---:|---|
| 1,943 ps | A lowers SPI MISO on UO1. |
| 1,999 ps | B enables the UIO4 pull-down for UART. |
| 2,547 ps | E lowers Manchester data on UO5. |
| 2,983 ps | C releases SCL on UIO6. |
| 3,018 ps | D lowers direction on UO7. |
| 3,312 ps | F raises MDC on UIO3. |

The plot shows sampled digital levels. The delays above come from a separate propagation model at the wrapper boundary. Neither includes package or board effects.

| Lane | Job | At the center of the first window |
|---|---|---|
| A | SPI target | The CRC of command `76` is `45`. MISO falls for its first bit. |
| B | UART responder | The reply to `69` is `96`. Its start bit pulls the wire low. |
| C | I²C controller | SCL rises after the address acknowledgement. |
| D | Quadrature receiver | The direction output falls five clocks after sampling the other phase. |
| E | Manchester transmitter | The fifth bit of `43` begins. |
| F | MDIO controller | MDC rises to sample the first bit of the PHY’s answer. |

All byte values are hexadecimal. In [the pin viewer](../Atlas.html#signals), choose **Six edges** and step back one clock. Each row changes. No host instruction runs between those six edges.

## Take one away

Hold B’s input low during the stop bit. B suppresses its reply. The host reads fault 2 at tick 243305 and clears B before the next job. The other five lanes match the control for all **22,672 clocks**, including their output enables. Checking the enables matters because a pull-up can make a released pin look exactly like a driven one.

Now restore B and change the SPI command from `76` to `56`. Its CRC becomes `A5`. MISO is high already, so this time A loses an edge. The five unaffected lanes again match for 22,672 clocks. This distinguishes a response to new data from a recording of the control waveform.

## Replace a program

Drain B, pause it and run the other five jobs twice. The first time the host stays quiet. The second time it replaces B’s program. B is paused in both runs. At tick **319414** in the update run, the five transitions coincide with bit 24 of the memory echo, counting from zero. We compare 33,600 clocks, including the whole transfer, excluding only the host’s own serial output. All six lanes agree with the quiet run.

After restart, the [new B program](../examples/extensions/mixed/fast.asm) takes the same byte at twice the rate. It returns `18`, a CRC, instead of the complement. Six transitions line up again at tick **353878**.

## An extra clock after the MDIO preamble

The first version of F waited one clock too long after the MDIO preamble. That single delay caused 444 mismatches, all on F. Removing the wait made the program pass the original check.

```sh
python3 -IB examples/extensions/run.py mixed
```

The test uses scripted digital peers, a dedicated SPI return and ideal pull-ups. The I²C target acknowledges without stretching. The [observer](../examples/extensions/mixed/observe.py) checks all 360,000 clocks and rejects six single-clock mutations. See [how to view the traces](inspection.md).
