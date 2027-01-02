# Design and verification

Can I work out the timing of a UART reply without reading the SPI program running beside it?

That question shaped my design for Atlas. In the [first prototype](history.md#three-lanes-then-six), I gave each of the three lanes its own sequencer and instruction store. Three banks of 64 instructions at 16 bits each took 3,072 flip-flops. In return, all three lanes could issue an instruction on the same clock.

For the next revision, I chose a nine-bit delay setting per lane. All three lanes still ran on one clock. If a program used the delay instruction, the host could change its bit rate between jobs without reloading it.

## Testing the design

With six lanes, I gave each sequencer its own [512 × 16 SRAM](history.md#the-next-address-matters). That lets the host write a replacement into one lane’s spare bank without taking a fetch cycle from another lane. The cost is fixed capacity. A program that needs a 257th word can’t borrow space from an idle neighbor.

In [the replacement experiment](inspect.html), the host rewrites F while C waits for an input. The input rises at clock 16,459 of the transfer. C pulls its output low at 16,462. Repeat the experiment with the host idle and the output falls at exactly the same clock.

A program that always pulled the pin low at 16,462 would pass both runs. The more revealing test was to delay the input by 21 clocks. The output moved by exactly 21 clocks. The [verification notes](verification.md#a-comparison-then-a-counterexample) show how the other four lanes responded.

## Implementation and review

I led the development of Atlas from architecture through layout and did much of the physical design by hand.

The first route for this revision missed setup and hold. The [timing repair](physical.md#a-route-that-missed-timing) added 16 delay cells and five buffers without moving any of the 35,028 existing placements.

When comparing designs, I first worked out how to tell them apart at the pins. I used Codex to implement alternatives in RTL and firmware, then checked the simulation traces against what I expected to see. I also used it to develop the toolchain, write physical design scripts, tests and formal checks, and help analyze and document the results.

I kept implementation and verification separate wherever possible. The checkers needed tests of their own. For example, [flipping a leading zero](verification.md#after-the-hardware-freeze) in a saved host reply exposed three bits the USB checker had been ignoring.

In a previous round I asked Codex to reopen the design, try alternatives and independently carry the chosen changes through simulation and documentation. It implemented and compared the [two loaders](../experiments/loader/README.md), wrote firmware and checkers, built the [browser circuit](../guide/workbench/README.md) and drafted these explanations. It also coordinated separate programming and review sessions. I kept the earlier link.

I then asked Codex to revisit the hardware itself. It implemented [REACT](react.md) on A, ran the layout tools, worked through the timing repairs and updated the guide. A separate session that had seen neither the implementation nor its compiler supplied [eight simulated devices](../test/observed/models.md). The compiler got recordings of the transitions. Its exam used different input sequences, with all transitions already present in the recordings. This tests a specific form of reprogramming, under a known clock and with all the state visible.

Next I let the host [ask questions through one bit](../test/hidden/README.md) on the same devices. Then I froze that learner and the hardware. Another AI session supplied [four new devices](../test/fresh/README.md) without seeing either. It wrote both the state graphs and the behavioral answers, so they could share a mistake. I tested every transition, changed one part of each model at a time and compared all 8,192 answers on the simulated pins.

A reviewer caught a gap in the [changing-format trial](../test/draw/README.md). A program could finish a clock late and still return the right byte when the host finally asked for it. The revised two-state test samples completion inside the engine on every clock. It also moves a recorded finish one clock early and one clock late to make sure that difference is detectable. The gate run checks only externally visible behavior.

## Protocol trials

For the [programming trials](protocols.md#programming-trial-records), one AI session chose the task and another wrote the firmware and predicted its timing. The second session had the specification, programming guide and tools. It had no access to the RTL, checker or simulation results. The program and predictions were fixed before the first simulation.

For the [MAX31855 trial](../test/max31855/README.md), the programmer received the precise pin timing. The challenge was to implement it within the instruction budget. A separate checker predicted the pins without reading the firmware, then fed the returned bytes into an existing sensor driver. The alert and the driver use different fault fields. Seven conflicting words make that distinction visible.

A separate Codex session wrote a [cycle model](../test/lockstep/README.md) for a queued lane. It uses instruction tuples and the documented timing rules. It also checks examples with known results. These sessions can share the same mistaken interpretation, so the checks include changed inputs, deliberately broken logic and observable failures. All of these tests use digital models.

The [iBus polls](challenge.md) and [Curtain Call cues](../examples/extensions/curtain/README.md) were withheld during programming. For the [FSI relay](../examples/extensions/fsi/README.md) and the [retry ledger](../examples/extensions/ledger/README.md), the programmer saw the original requests in advance. Changing the FSI tag had to change the reply without moving its first clock edge. In a later test, the ledger had to return the same receipt for a retry with a different payload and the same sequence bit. See the [trial records](protocols.md#programming-trial-records) for the inputs and session times.

For the [eight wire tasks](../test/round/README.md), I separated specification writing, programming and retesting. A fresh AI context wrote the specification and one generator. Two other contexts wrote the programs from the same specification and ISA. Another generated new traffic from the specification alone. All used the same model. A shared misunderstanding can survive that split. The [outside decoders](../test/round/decoder.md) apply to three neighbors. They cannot establish that an invented protocol is correct.

## Reproduction

Python generates the inputs and checks the captures. Icarus Verilog runs the RTL and functional gate simulations. See [verification](verification.md#run-the-simulator) for the commands, [physical design](physical.md) for the layout and timing tools, and [design history](history.md#reading-the-history) for the provenance of each revision.
