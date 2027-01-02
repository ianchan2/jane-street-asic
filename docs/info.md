## How it works

Atlas runs six short programs that control the timing of digital pins. Each lane fetches from 256 private 16-bit words, with a second bank for replacing its program. All six share a clock. A host can load work through the serial interface, or connect the lanes and let input edges or timers trigger work.

Lane A can also use its eight private bytes as a table of sixteen actions. With the REACT instruction the previous outputs and new inputs select the next outputs on the same tick.

UI0, UI1, UI2 and UO0 form the host link. The boot header chooses the assignment of three pairs of bidirectional pins. With map zero, UIO0 through UIO7 belong to A, E, D, F, B, F, C and C respectively. C also supports changing its connector orientation. All bidirectional drivers start disabled.

## How to test

Run `python3 -IB replay.py` in the project root to assemble two programs and check the stored external pin capture. The input byte 0x96 first appears unchanged on lane F. After a program swap it becomes 0x69. Compare the output edges of A through E between the update and quiet windows.

For a digital host test, keep CS high and STB low during reset. Supply a continuous clock. Release reset, then load a complete 6AD8 image through the host pins. Check the echo and closing acknowledgement before sending any work. The repository host guide gives exact bit and sample timing. Host CS ends a serial transaction. Deselecting the design with `ena` can remove power and lose volatile state. After reselecting the design, reset the host session and reload the entire image. See the [cold boot test](verification.md) and [host timing](host.md).

## External hardware

Use a compatible digital host and the line interface required by the selected program. The open-drain examples assume external pull-ups. Establish a single driver for each driven line. The USB and Ethernet examples expose internal digital signalling for simulation and need external physical interfaces.
