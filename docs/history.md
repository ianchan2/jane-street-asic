# Why the engine changed

The first prototype had three lanes and 192 words of program storage. An early six-lane version had just 176 words in total. Adding execution units was easier than finding room for their instructions.

## Three lanes, then six

In the [three-lane prototype](https://github.com/ianchan2/atlas/commit/ca6556a1b8359bb74b2f3942708c39d5a4471feb), each lane stored 64 instructions in flip-flops. [Programmable delays](https://github.com/ianchan2/atlas/commit/eaaf1adeeacba7230de0b3041e1844052c16427e) let a program change its bit rate after boot. A [shorter fetch path](https://github.com/ianchan2/atlas/commit/a840e4ba9c2ac916ac1f4467430d6a99c8c3e75c) helped the layout meet 60 MHz.

The [fourth lane](https://github.com/ianchan2/atlas/commit/924f4c87b061a6235489abe37caf48bb35b713fc) could run another job concurrently. Extending the same design to six lanes would have required 384 words. Dividing the available 176 words unevenly left only one lane with room for the longest program.

## The next address matters

A private [SRAM per lane](https://github.com/ianchan2/atlas/commit/e51b3b7732df55f6b0d516c43f57c35f00686304) restored equal capacity. Synchronous memory introduced a timing problem. By the time a branch executes, the next sequential fetch is already in progress. A taken branch costs a refill clock, and a stalled lane must preserve its pending instruction. Each lane pays that cost independently.

A second constraint was the host round trip between jobs. A pin transition can now start a job, and a route can deliver its result directly to another lane. It also raised a question about ownership. If the second lane stops with a full queue, who can discard the pending byte? The [job contract](lanes.md#job-timing) and [host recovery rules](host.md#services-and-faults) specify when the host can intervene.

## Replacing a live program

A second 256-word bank lets the host write and verify a replacement before selecting it. The other five lanes can continue to run. Rolling back restores the old instructions. It cannot undo a transition that a peripheral has already seen.

The first version of the 6AD8 profile added a deadline, three pin swaps, a readback check and a programmable CRC polynomial. A proposed hardware feature for recovering the sampling phase after each transition fit in a [30-word program](verification.md#a-limit-worth-reproducing). Keeping it in firmware lets a receiver choose its own sampling policy.

## One operation that needed hardware

The [previous design](https://github.com/ianchan2/atlas/tree/946a542570e711d1edc2cf3977e4ec5d98d8ece3) spent separate ticks waiting, sampling, branching and writing. Even the short path through a [30-word responder](../test/react/baseline.asm) reached the wire a tick too late for a peer sampling at +3. Rewriting the receiver would have hidden what that peer saw.

[REACT](react.md) lets the current output and incoming pins select the next output together. Lane A already had eight bytes, just enough for sixteen four-bit entries. Only A gets this operation. Giving up its scratch storage while the table runs leaves the other five lanes alone. The cost is a small state space and fixed choices of input pins.

The host link and boot profile stayed at 6AD8. **That number alone cannot tell these designs apart.** Match a REACT image to a build whose [engine](../src/engine.v) implements it. The [branch comparison](../test/react/README.md#does-the-old-chip-behave-that-way-too) also runs on the previous gates.

## After the freeze

The examples below refer to the earlier layout. For a challenge designed after REACT was fixed, see the [eight recorded devices](../test/observed/README.md).

Two of the [first eight experiments](https://github.com/ianchan2/atlas/commit/990922f2c8c55087fa033d1c2566c990dd308257) exposed firmware errors. An extra wait delayed an MDIO edge by one clock. In the I²C target, releasing SDA between an acknowledgement and the next data bit let the pull-up raise the line briefly. Comparing only the final bytes would have missed the second error.

The [next 26 examples](https://github.com/ianchan2/atlas/commit/0f86f30f660dc22b4d3410a33c667dfe5c8455b5) used the same layout and instruction set. Two later receivers illustrate the range of timing information available to a program. A PS/2 keyboard supplies a clock on a second wire. A cassette reader has to infer the timing from transitions on its only input.

## Reading the history

The [initial import](https://github.com/ianchan2/atlas/commit/c0373ac6e0dac6ee5a44a06baa678962faeb0e3f) through the [three-lane baseline](https://github.com/ianchan2/atlas/commit/cd003d643d3b905433118bbca186b3a3bc402413) are original commits. Later experiments were often saved as source bundles. Commits headed **Recover** reproduce the source files whose checksums matched those bundles. Their timestamps record recovery. Their parents show which designs to compare. The supporting tests in those snapshots are selected examples and can depend on old environments.

The [release freeze](https://github.com/ianchan2/atlas/commit/2e2ed01b07036b7ecd09a5cddeb319ee74e146c7) has an independent root. The recovered 6AD8 source tree matches it byte for byte. The subsequent [merge](https://github.com/ianchan2/atlas/commit/64f91d397aee138876bbd1d0a93f3a1cd12df20f) joins the histories while keeping the verified release files. To check that claim locally, run the following command in a clone with tags. It exits successfully with no output.

```sh
git diff --exit-code recovered-6ad8:src atlas-6ad8-freeze:src
```

## Design checkpoints

| Source | Change |
|---|---|
| [924f4c8](https://github.com/ianchan2/atlas/commit/924f4c87b061a6235489abe37caf48bb35b713fc) | FF04 · Connect the fourth lane and its UART output. |
| [c3c78dd](https://github.com/ianchan2/atlas/commit/c3c78dd3e18d10c23c40822216d596b26894d438) | FF06 · Add two engines and expand the serial link. |
| [344b196](https://github.com/ianchan2/atlas/commit/344b19607ecf3613db92659258a31a3d23c7c982) | FE06 · Pack six program banks into 176 words. |
| [64de0f0](https://github.com/ianchan2/atlas/commit/64de0f04ecc47eccdef123c6c6b8d0009e7617c6) | FE06 · Register the loader read row per bank. |
| [e51b3b7](https://github.com/ianchan2/atlas/commit/e51b3b7732df55f6b0d516c43f57c35f00686304) | 6E64 · Restore 64 words per lane with synchronous SRAM. |
| [6b31283](https://github.com/ianchan2/atlas/commit/6b312833c268d3ed0c092d03fb550255e6411e08) | 6E64 · Let A respond to a peer without host polling. |
| [24b855d](https://github.com/ianchan2/atlas/commit/24b855d17eadb51a4e3a07f1224ddb2303af25e9) | 6ED2 · Forward a register write from SPI to UART. |
| [5e51655](https://github.com/ianchan2/atlas/commit/5e51655823d9eb8735dadff360568117bc70d025) | 6ED5 · Switch C between interfaces and capture events. |
| [5d07f6b](https://github.com/ianchan2/atlas/commit/5d07f6bb994038bc6529ea9ea578e141e4535ef3) | 6ED5 · Shorten the register and boot comparison paths. |
| [4da14dc](https://github.com/ianchan2/atlas/commit/4da14dce23a3580716bc069fd49efaa4b86667a5) | 6AD6 R1 · Expand each lane to 256 words and add byte routes. |
| [bdd6be3](https://github.com/ianchan2/atlas/commit/bdd6be386ff647d19f5112aa6ef54f9f435cac39) | 6AD6 R2 · Guard the host POP and page controls. |
| [9983d68](https://github.com/ianchan2/atlas/commit/9983d6848412870210225476f782062a1e8b430c) | 6AD6 R3 · Preserve the second fault on a routed transfer. |
| [fc53800](https://github.com/ianchan2/atlas/commit/fc538007dad683b58ae5590b28205fbeb7660a22) | 6AD7 R4 · Add a spare image and per-lane state. |
| [b4a47f8](https://github.com/ianchan2/atlas/commit/b4a47f85de22431ce78cb1d23662dc5ce7330aad) | 6AD7 R4 · Latch queue intent before the close edge. |
| [ae307dd](https://github.com/ianchan2/atlas/commit/ae307ddaa05804c385302e95d0217094768c9458) | 6AD8 R5 · Integrate deadlines, cold pin maps and CRC checks. |

## Separate trials

These comparisons retain their own tags. The product does not inherit their configurations.

| Source | Question |
|---|---|
| [2a104ad](https://github.com/ianchan2/atlas/commit/2a104ad9d9ee092c585277867976b275f3132867) | Would the first configuration change close timing? It made setup worse. |
| [7af167a](https://github.com/ianchan2/atlas/commit/7af167a3bcce4c31d43838aec6f9a82b81f6a7db) | FF05 · Compare a fifth lane with full storage. |
| [9a0f322](https://github.com/ianchan2/atlas/commit/9a0f322e83b89d29a36932e09eba6142eb5bcc23) | FF04 · Move each loader read address next to its bank. |
| [575550e](https://github.com/ianchan2/atlas/commit/575550e2cb44a26d3a801ea1f6c7e147fc3cd1bd) | FE05 · Reduce two of the five program banks. |
| [2eb3996](https://github.com/ianchan2/atlas/commit/2eb39969dce536b63e121ecaa4169876313aefcf) | R5 study · Bound service time independently per lane. |
| [de1120a](https://github.com/ianchan2/atlas/commit/de1120abcb20d19340752717156bb38f17d903c8) | R5 study · Allow three independent cold pin swaps. |
| [8a56a4e](https://github.com/ianchan2/atlas/commit/8a56a4ef24eb19eef134dafb126ac015c6be72e8) | R5 study · Check the complete readback before acceptance. |
| [5976349](https://github.com/ianchan2/atlas/commit/59763494a31088ae4c1fa41a61601f2ff46f18d0) | R5 study · Allow a programmable CRC polynomial. |

## Can the host answer halfway through a load?

The program stores are independent, but the host shifts one bit stream. There is a difference between a lane carrying on and the host getting its answer in time. On [the five-lane load test](../experiments/loader/README.md) the host received 900 of 975 results. A second RTL implementation split the image into 64 parts. With five reads after every part all 975 arrived, but changing the program took 77,920 clocks instead of 32,928. Even then, increasing the arrival rate produced losses.

The shipped link keeps the short transfer. If one source needs more buffering during the load, [route its results through a free lane](../test/spill/README.md). If every source is busy, budget the maximum number of arrivals and drain the queues before loading. The chip cannot guarantee uninterrupted host service.
