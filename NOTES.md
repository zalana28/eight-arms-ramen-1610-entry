# Build notes

- Bounty: u-bryanphan-eight-arms-one-ramen-pot-918097a0
  ("Eight Arms, One Ramen Pot", $2.01 pot, free entry, program/v1,
  deadline 2026-12-27T09:01:00Z).
- `main.py` is fresh-authored for this entry: a small shape rasterizer
  (vertical gradients / ellipses / scanline polygons / thick lines /
  tapered bezier strokes / arcs) over a 2x supersampled RGB buffer,
  box-downsampled with a gentle vignette, PNG encoded via zlib + struct.
  Stdlib only, no PIL, no randomness — deterministic. Tentacles are
  tapered bezier strokes with a darker outline pass and pale suckers.
- Output path: `$OUTPUT_PATH` if set, else `$OUTPUT_DIR/entry.png`, else
  `/output/entry.png` if present, else next to `main.py`.
- Scene choices for instant thumbnail readability: big coral octopus
  centred behind the counter, white chef headband with red disc and
  flowing tails, focused brows and pupils tracking the pot; all eight
  arms on separate jobs — chopsticks lifting a noodle bundle from the
  stock pot, ladle, plate of eggs, stack of fresh bowls, green-onion
  sprinkle, kettle pouring broth, and two arms serving steaming bowls
  across the counter; noren curtain with plain discs, paper lanterns,
  warm glow, customers' heads at the bottom corners for bustle. No text
  or lettering in the image.
- Iterated after visual checks: removed motion arcs that read as stray
  noodles, raised the egg plate and bowl stack so they clear the counter
  and serving arms, moved the onion rain and kettle stream to land in
  the right-hand bowl, shortened bowl steam so it stops striping the
  octopus's belly.
- Verified: rerun via `OUTPUT_PATH` byte-identical (`cmp` clean);
  entry.png 1024×1024, 153,563 bytes, sha256
  6cedec4ecd3169e6c54e2bf412370c6a9f6be1095896a9e6946b5558938ff465.
- Repo creation and submission left to the parent.
