---
name: nb3-chibi-paperdoll-craft
description: >-
  Dress-up (paper doll) for a painted 3D chibi character. One body painting; hats, hair, glasses,
  clothes, boots, capes, wings, backpacks, staffs, swords, shields and other items are painted one by
  one, placed with a few numbers and layered by code, so every outfit moves (idle, walk, wave, cast)
  and nothing is repainted. Use it for outfits, a wardrobe, a character creator, swappable equipment,
  NPCs that share one body, or a new garment or held item for a painted character. New art is painted
  with Nano Banana 3 (NB3). 纸娃娃、换装、衣服图层、装备、衣柜、给角色换帽子、换武器、一个身体多套衣服、换装后的走路动画。
  Not for one whole character with its own painting (nb3-chibi-character-craft), a walkable scene
  (nb3-chibi-scene-craft) or a sheet of props (nb3-chibi-prop-craft).
license: MIT for code and text, CC0 1.0 for the sample art (see LICENSE)
compatibility: Python 3.9+ with numpy, scipy and Pillow; ffmpeg only for MP4. New art needs Nano Banana 3, called by the agent or used in the web. Pictures that already exist need no image model.
---

# Paper doll: one body, many outfits (`nb3-chibi-paperdoll-craft`)

One body is painted once. Each item is painted on its own. The kit cuts the item off its backdrop, puts it where your numbers say and moves it with the body. An item is only moved, scaled and turned, never repainted. With nothing on, the picture is the body painting exactly.

## Which skill?

| The person wants | Use |
|---|---|
| outfits, swappable gear, hats, NPCs that share one body | **this skill** |
| one painted character to move, or to become a 3D figure | `nb3-chibi-character-craft` |
| a place to walk through, with moving water and leaves | `nb3-chibi-scene-craft` |
| a sheet of props, furniture or effects | `nb3-chibi-prop-craft` |

## Rules before anything

1. **Never repaint a body or an item that exists.** Do not send it back to an image model to make it fit. Move it with `at`, `width`, `rotate` and `grip`, or paint a new one.
2. **Keep one body.** The rig and every `at` and `grip` belong to that painting. A new body means placing everything again.
3. **The image model paints new art only.** Call it yourself if you can. If you cannot, use web relay: print the prompt, the files to attach and the path where the person saves the download.
4. **Say how many pictures you want and wait for a yes** before spending image credits.
5. **Work in the person's project**, for example in `doll/`. Never write their files into this skill's folder.
6. **Look at every outfit yourself.** `check` counts pixels. It cannot see a hat over the eyes.

## Try the sample (no image model, no cost)

`$S` is this skill's folder. Run the commands from the person's project folder; that is where they write.

```bash
S=/path/to/nb3-chibi-paperdoll-craft
```

```bash
python3 -m pip install -r $S/requirements.txt
```

```bash
python3 $S/scripts/chibi.py wardrobe matrix $S/samples/wardrobe/wardrobe.json -o matrix.png
```

Look at `matrix.png`: the bare body and four outfits side by side.

```bash
python3 $S/scripts/chibi.py wardrobe place $S/samples/wardrobe/wardrobe.json --outfit battlemage
```

Look at `battlemage_place.png`: the outfit on a numbered grid, each item outlined with its name and how it moves.

```bash
python3 $S/scripts/chibi.py wardrobe render $S/samples/wardrobe/wardrobe.json --outfit wizard --clips idle,walk -o anim
```

Watch `anim/wizard/idle.webp` and `walk.webp`. The `.png` and `.json` beside them are sprite sheets for a game.

**Your own looks from the sample.** Copy it, and add an outfit to `"outfits"` at the end of its `wardrobe.json`:

```bash
cp -r $S/samples/wardrobe doll
```

```bash
python3 $S/scripts/chibi.py wardrobe render doll/wardrobe.json --outfit explorer --clips idle,walk -o doll/anim
```

Here `"explorer": ["cape", "hat_straw", "staff"]`. `--items cape,hat_straw` tries a set without naming it.

**An item on another body:** copy its PNG, and its entry under `"items"`, into that body's `wardrobe.json`, then `place` it: `at`, `width` and `grip` are pixels of the body it is on.

## Which way?

| You have | Do |
|---|---|
| nothing yet, or only a reference picture | paint a body, then items: all six steps below |
| a body painting, new items wanted | steps 2 to 6 |
| a body and item pictures already | steps 2, 4, 5 and 6 |
| an outfit wanted as an animation | `wardrobe render --outfit NAME --clips idle,walk` |
| an outfit wanted as one still picture | `wardrobe render --outfit NAME --clips rest --format frames` |
| an outfit wanted as a 3D figure | the still, then `relief` ([below](#an-outfit-as-a-3d-figure)) |
| a back view or a side view | paint that view of the body and of every item: a painting cannot turn |

## A wardrobe in six steps

### 1. Paint the body

Use theirs, or paint one with [prompt 1](references/prompts.md#1-a-new-character-in-their-style): plain close-fitting clothes, bare head, empty hands. Save it as `doll/body.png`. What else it needs: [painting the body](references/wardrobe.md#painting-the-body).

### 2. Rig the body

```bash
python3 $S/scripts/chibi.py rig doll/body.png
```

It writes `doll/body.rig.json` and `doll/body_overlay.png`. The guess is a first draft. Correct polygons, pivots and eyes in the JSON ([rigging](references/rigging.md)) and draw it again until it is right:

```bash
python3 $S/scripts/chibi.py overlay doll/body.png
```

### 3. Paint the items

One picture per item, with [prompt 4](references/prompts.md#4-paper-doll-one-body-many-items): attach the style picture and the body. Save them as `doll/hat.png`, `doll/cape.png` and so on. Tips for each kind: [painting the items](references/wardrobe.md#painting-the-items).

### 4. Write `doll/wardrobe.json`

Start empty:

```json
{"base": "body.png", "rig": "body.rig.json", "items": {}, "outfits": {}}
```

Draw the bare body on a numbered grid:

```bash
python3 $S/scripts/chibi.py wardrobe place doll/wardrobe.json --outfit none -o doll/bare.png
```

For each item read two things off the grid: where its middle goes (`at`) and how wide it is there (`width`). Then add the items and name your outfits:

```json
{
  "base": "body.png",
  "rig": "body.rig.json",
  "items": {
    "hat": {"file": "hat.png", "at": [512, 300], "width": 420},
    "cape": {"file": "cape.png", "at": [512, 760], "width": 560, "layer": "behind", "role": "sway"},
    "staff": {"file": "staff.png", "at": [694, 620], "width": 100, "grip": [692, 752, 36]}
  },
  "outfits": {"wizard": ["cape", "hat", "staff"]}
}
```

Paths are relative to the folder of `wardrobe.json`. An outfit is put on in the order of its list.

| The item | Keys besides `file`, `at` and `width` | It then |
|---|---|---|
| hat, hair, glasses, mask | none | moves with the head |
| a loose hat that should lag behind | `"role": "hat"` | bobs on the head |
| shirt, vest, dress, trousers | none | moves with what it covers |
| long skirt or robe down over the feet | `"fit": "solid"` | moves as one piece; the feet step under it |
| boots or gloves, two in one picture | none | each follows its own foot or arm |
| staff, sword, wand, lantern | `"grip": [x, y, radius]` on the fist | swings with that arm, fingers over the handle |
| shield or bag on an arm | `"part": "arm_left"`, `"role": "item"`, `"pivot": [x, y]` | swings with that arm |
| cape, long hair at the back | `"layer": "behind"`, `"role": "sway"` | hangs behind and sways |
| wings | `"layer": "behind"`, `"role": "wing"` | flap |
| backpack, quiver | `"layer": "behind"` | rides behind the body |
| halo or a trinket in the air | `"floats": true` | moves with the nearest part; `check` allows the gap |

All keys: [wardrobe.md](references/wardrobe.md#item-keys).

### 5. Place and adjust

```bash
python3 $S/scripts/chibi.py wardrobe place doll/wardrobe.json --outfit wizard -o doll/wizard_place.png
```

Look at the picture. Each item has an outline, a cross at its `at` and, if held, its grip circle. The printed line says how it will move, for example `held, swings with arm_right`. Change the numbers and run it again. To read a grip, zoom in on the fist:

```bash
python3 $S/scripts/chibi.py wardrobe place doll/wardrobe.json --items staff --crop 600,650,800,860 -o doll/grip.png
```

A lens or a ring that still shows white was not cut open: [cut that item yourself](references/wardrobe.md#when-an-item-is-cut-wrong).

### 6. Check, compare, render

```bash
python3 $S/scripts/chibi.py wardrobe check doll/wardrobe.json --clips idle,walk
```

It lists what is wrong and why ([what check catches](references/wardrobe.md#what-check-catches)). With `--clips` it renders every outfit, which takes a while.

```bash
python3 $S/scripts/chibi.py wardrobe matrix doll/wardrobe.json -o doll/matrix.png
```

```bash
python3 $S/scripts/chibi.py wardrobe matrix doll/wardrobe.json --clip walk -o doll/matrix_walk.webp
```

Look at both: all outfits side by side, standing and walking. Then render what the person wants:

```bash
python3 $S/scripts/chibi.py wardrobe render doll/wardrobe.json --clips idle,walk,wave -o doll/anim
```

`doll/anim/<outfit>/` holds one WebP and one sprite sheet per clip; three outfits with three clips come to about 100 MB, so add `--scale 0.5` unless they need full size. `--format gif,mp4,apng,frames` and `--background none` work as in [motion](references/motion.md#rendering). The clips: `python3 $S/scripts/chibi.py clips`.

## An outfit as a 3D figure

```bash
python3 $S/scripts/chibi.py wardrobe render doll/wardrobe.json --outfit wizard --clips rest --format frames --shadow none -o doll/still
```

```bash
python3 $S/scripts/chibi.py relief doll/still/wizard/frames/rest_000.png -o doll/wizard_3d
```

The first command writes the dressed figure as one transparent picture. The second pushes it out into depth: a GLB model, an HTML viewer and `preview.png`. It is exact from the front and good only for a small turn. There is no back.

With no rig the kit guesses one, and a staff can come out wavy. For a better model, run `rig` on `rest_000.png`, correct the JSON (give a thin held thing its own `item` part, see [rigging](references/rigging.md)), check it with `overlay`, then run `relief` again. Keep held things off the face: what they hide leaves a mark when the figure turns.

## Limits

- One painting is one view. Every outfit is for that view.
- A front view walks with a waddle. A three-quarter or side body walks with a stride.
- An item is one flat picture. A hat does not go round the head. A brim or hair that must show behind the head is a second item with `"layer": "behind"`.
- The body's own paint stays under everything. Big hair sticks out past a small hat, and base clothes and shoes show wherever an item does not cover them.
- An item is scaled the same in both directions. One that does not fit in shape must be painted again.
- Pale items on white can lose paint in the cut. Use a coloured backdrop, or [fix the cut](references/wardrobe.md#when-an-item-is-cut-wrong).

## What is in here

| Path | What |
|---|---|
| `scripts/chibi.py` | the launcher: `wardrobe place/render/matrix/check`, also `cutout`, `rig`, `overlay`, `animate`, `relief`; `-h` shows all |
| `kit/` | the code behind it |
| `samples/wardrobe/` | a body with its rig, two hats, a cape, a staff, a shield and `wardrobe.json` |
| `references/wardrobe.md` | every field of `wardrobe.json`, painting, placing, grips, layers, `check` |
| `references/prompts.md` | prompts for Nano Banana 3 |
| `references/style-lock.md` | how the look stays the same |
| `references/rigging.md`, `motion.md`, `troubleshooting.md` | rigs, clips and export, fixes |
