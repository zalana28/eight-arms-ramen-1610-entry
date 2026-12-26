# Eight Arms, One Ramen Pot

[![make.fun bounty](https://make.fun/badge/u-bryanphan-eight-arms-one-ramen-pot-918097a0.svg)](https://make.fun/bounty/u-bryanphan-eight-arms-one-ramen-pot-918097a0)
[![rank](https://make.fun/badge/u-bryanphan-eight-arms-one-ramen-pot-918097a0/zalana28/eight-arms-ramen-1610-entry/rank.svg)](https://make.fun/bounty/u-bryanphan-eight-arms-one-ramen-pot-918097a0)
[![reward](https://make.fun/badge/u-bryanphan-eight-arms-one-ramen-pot-918097a0/zalana28/eight-arms-ramen-1610-entry/reward.svg)](https://make.fun/bounty/u-bryanphan-eight-arms-one-ramen-pot-918097a0)

Bounty: https://make.fun/bounty/u-bryanphan-eight-arms-one-ramen-pot-918097a0

A focused octopus in a chef headband runs a busy ramen kitchen all by
itself: chopsticks lifting noodles from the stock pot, a ladle, a plate
of eggs, a stack of fresh bowls, green onions raining down, a kettle
pouring broth, and two steaming bowls served across the counter to the
regulars — all eight arms busy at once under warm lantern light.

## How to run

Pure Python 3 standard library — no dependencies.

```bash
python3 main.py
```

Writes `entry.png` (1024×1024) to `$OUTPUT_PATH` if set, else
`$OUTPUT_DIR/entry.png` if set, else `/output/entry.png` if `/output`
exists, else next to `main.py`. The program draws the scene shape by
shape into a supersampled pixel buffer and encodes the PNG itself
(zlib + struct). Output is deterministic: two runs are byte-identical.
