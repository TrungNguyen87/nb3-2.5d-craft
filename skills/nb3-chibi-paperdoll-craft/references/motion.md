# Motion and export

`$S` is this skill's folder.

```bash
python3 $S/scripts/chibi.py clips
```

| Clip | Plays | What happens | Needs |
|---|---|---|---|
| `idle` | loop | breathes, sways the hat, blinks, glows pulse | anything |
| `walk` | loop | strides when facing right or left, waddles when facing the camera or away | feet |
| `run` | loop | a faster walk with a lean | feet |
| `hop` | once | crouch, small jump, soft landing | anything |
| `jump` | once | a high jump with happy eyes | eyes for the smile |
| `wave` | once | raises the hand that holds nothing up beside the head and waves it; with no hand to spare, lifts what the arms [hold](rigging.md#held-things), if the rig says `holds` | an arm |
| `attack` | once | winds up, strikes with what the hand holds (or a bare hand), follows through; a soft sweep shows the blow | an arm |
| `cast` | once | lifts the arm holding what is nearest the first glow, glows flare, stars burst | an arm |
| `cheer` | once | arms up, two hops, stars | arms |
| `bow` | once | a polite bow | a head |
| `surprised` | once | startled jump and an exclamation mark | anything |
| `sleep` | loop | eyes shut, slow breath, Z letters | eyes |
| `float` | loop | hovers, wings beating | anything |
| `sway` | loop | loose parts swing; with none, the whole thing leans | anything |
| `pulse` | loop | lights breathe | glows |
| `bounce` | loop | squash, spring, land | anything |
| `spin` | loop | turns like a coin; the far side is the painting mirrored | anything |
| `rest` | one frame | the untouched painting | anything |

A clip whose parts are missing does less, not something wrong. `check` says "nothing moves" when a clip has nothing to work with.

- **Arms that go a long way** (`wave`, `attack`): for these two clips the arm comes off the sheet onto a layer of its own, the body behind it is filled in, and the shoulder stays put over the joint. An arm the [rig](rigging.md#parts) gives a `swing` or a `cut` is left as the rig says: `"cut": false` keeps it bent with the sheet, no further than about 50°.
- **Both hands full:** with `holds` on both arms, `wave` lifts them up and out, the second one less, so that what they hold is brandished, and what is up already is swung further instead (one arm with `holds` does the same when the empty one has `"swing": 0`); `cast` and `attack` lead with the one on the side the figure faces (facing the camera, the one nearest the first glow) and the other goes along. With an `item` in each hand `wave` raises nothing, and `animate` says so.
- **The floor shadow** of the painting stays on the floor, and the dark patch under each foot goes with that foot, fading as it lifts.
- **Spell stars** start at the first glow in the rig. With no glow they start at the tip of what the hand holds.

## Rendering

```bash
python3 $S/scripts/chibi.py animate hero.png --clips idle,walk,wave -o anim --format webp,gif,sheet
```

`hero.png` can also be a cut-out folder.

| Option | Meaning |
|---|---|
| `--clips` | names with commas, or `all`. Left out: `idle` |
| `--format` | `webp` `gif` `apng` `mp4` `sheet` `frames`. Left out: `webp,sheet` |
| `--scale` | 0.5 halves width and height |
| `--fps` | smoother or choppier; the clip lasts as long |
| `--frames` | number of frames at the clip's own speed, so the clip gets longer or shorter |
| `--background` | `auto` (the painting's own backdrop), `none` (see-through) or `#rrggbb` |
| `--shadow` | `auto` (the painted floor shadow), `soft` (a drawn oval), `none` |
| `--no-glow` `--no-sparkles` `--no-particles` | switch an effect off |

- WebP, APNG, GIF and MP4 keep the painting's backdrop, if it has one, unless you say `--background none`. Sheets and frames are always see-through.
- GIF has hard edges and 256 colours. Show people WebP or MP4. MP4 needs ffmpeg and is never see-through. A video does not loop by itself, so a looping clip is written over and over, to three seconds or more.
- Full-size files are large: several MB a clip at 1024 px. Use `--scale` for the web and keep the painting as the master.

## In a game engine

`--format sheet` writes `<clip>.png` (see-through frames on a grid) and `<clip>.json`:

```json
{"image": "walk.png", "clip": "walk", "frame_width": 662, "frame_height": 1000,
 "frames": [[0, 0], [662, 0]], "fps": 14, "loop": true, "anchor": [323.0, 958.0], "scale": 1.0}
```

- `frames` holds the top-left corner of each frame, in playing order.
- `anchor` is the point between the feet inside a frame. Put it on the ground and clips of different sizes stay in place.
- Painted art wants **linear** filtering (not nearest) and premultiplied alpha, or edges turn dark.
- Sheets grow with the painting: a 1024 px painting gives an `idle` sheet about 4000 px wide. Use `--scale` to stay under your engine's texture limit.
- A game with its own floor may not want the painted shadow: `--shadow none`.
- To walk left with a painting that faces right, flip the sprite around its anchor.
