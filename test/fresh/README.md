# Could I teach it a device I hadn't seen?

The [one-wire experiment](../hidden/README.md) used eight devices I already knew. This time I froze the learner, compiler, engine and routed gates first. A fresh AI session got the electrical abstraction and the file format. It got no Atlas source, examples or results. It supplied [four machines](devices.json) and [four separate implementations](exam.py) for checking the answers.

## Try to break a simpler one

From the repository root, run this with Python 3.10 or later.

```sh
python3 -IB test/fresh/fit.py test/fresh/sample.json --flip 5
```

The [example](sample.json) raises its output after two consecutive ones. Each row lists where a 0 or 1 goes. Each digit of `reply` gives the output in that state. The host probes the model and emits the table **A8 98 98 88 88 88 88 88**. Now the command flips one reply bit at address 5. The shortest input that exposes the mistake is **11**. Try changing the last row from `[0, 2]` to `[0, 0]`. What does a third 1 do?

Give [fit.py](fit.py) your own JSON file. Use integer state numbers from zero, a reset state and one to eight rows. At most four distinguishable states can share an output. The host infers a table, then compares it to the graph from reset over every reachable state pair. Add `--bank "$(mktemp -d)/lane.bin"` without `--flip` to save a new 512-byte bank for [lane A](../../docs/react.md#run-the-bank). The command checks a table mathematically. A new file needs its own simulation before it has pin evidence.

## Four surprises for the same hardware

| Device | What the reply depends on | States | Resets | Input clocks during probing |
|---|---|---:|---:|---:|
| Trainer | How many pulses arrived and whether the last one stretched | 8 | 1,088 | 9,856 |
| Biphase decoder | The second bit of a valid pair, keeping the previous answer for an invalid pair | 6 | 832 | 7,040 |
| Relay | A saturating counter with different rates before and after each trip | 8 | 1,088 | 10,112 |
| Divider | A phase that advances by one or three steps modulo seven | 7 | 960 | 8,064 |

**Before a run**, the host can reset the model and send a bit string. It sees a reset bit and one reply per bit. The [learner](../../tools/atlas_identify.py) has no other input. The [harness](case.py) builds all four banks before importing the exam. It checks each compiled table against its original graph and inverts one reachable reply at a time. All 58 edits must give a counterexample.

**During a run**, the host has loaded the bank and its eight bytes and launched the job. From there, lane A takes one bit on UI4 every clock for 2,048 clocks without another host instruction. UO1 gives the answer two clocks later. UO2 and UO3 carry the rest of the state. Five other lanes keep working. This assumes shared timing, a known start and a deterministic device that fits the state budget.

**After a run**, the checker compares every UO1 reply with the behavioral answer key, the final byte with the queue result and the neighbors with their expected pins. Each stream covers every transition of its device and every ten-bit input word. We also invert the captured reply at positions 0, 255, 256 and 2,047 separately. Each change has to fail at that exact clock.

All **8,192 replies** agreed. The RTL and functional gate traces matched across **352,934 clocks**, including setup and replacement. The graph comparison covers arbitrary input sequences in the model. The pins cover these four exams in simulation. The same AI session wrote both descriptions of each device, so an interpretation error could be shared. The code runs in one Python process and the devices are synthetic. See the [nine-state counterexample](../hidden/README.md#two-ways-to-lose) for a bound that probing alone cannot check.

## Would a different device pass?

In a separate [sensitivity test](sensitivity.py), I changed one detail of the target model at a time. All 368 changes to a transition target, 29 flipped state outputs and 25 alternative reset states changed an expected reply. One trainer error survived the first 1,196 bits. Those 422 checks exercise the exam against the target model. They do not run 422 copies of the chip. The [device notes](notes.md) describe the rules and the hardest pair of states to distinguish.

## Repeat the test

The first command checks the saved pins. The second checks the exam. The third runs Icarus with the [IHP models](../../examples/extensions/README.md#fresh-simulations) and compares both new traces with the saved one.

```sh
python3 -IB test/fresh/case.py
python3 -IB test/fresh/sensitivity.py
python3 -IB test/fresh/case.py --kit "$KIT" --out "$(mktemp -d)/fresh"
```

These are the SHA-256 digests recorded before asking for the four devices. A digest identifies the file. It does not independently date the experiment.

```text
51a28a5d0d6873f2fb4998ce17eb0b4b5602349db8163fffa8e742601726a3ba  tools/atlas_identify.py
cb0218a6ebd7ffb2fe974787f6b1970cd800dccad9f91ada3de72292ba39b25a  tools/atlas_react.py
6e7dd362c3eef28bf70477cfe3e9b3d57af3af243a39b50a8777bf0ee6fbc412  src/engine.v
11d47908d8d022ab424ad50bd9fce4dfa0bc351c7fae04cc6dcbe1731c650ed0  physical/gates.v
```
