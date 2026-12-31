# Sheets: from one picture to game props

`$S` is this skill's folder. The steps in order are in [the skill](../SKILL.md).

## What to paint

- Objects in rows with wide gaps. None touches or overlaps another, or the edge of the picture.
- One flat backdrop and nothing else: no floor line, no scenery, no frame, no text.
- A small soft shadow under each object.
- A backdrop colour that no prop wears:

| The props | Backdrop |
|---|---|
| have strong colours | white |
| include something white, pale, silver or light grey | magenta `#FF00FF` |
| include something pink or purple, and something pale | green `#00FF00` |

A sheet that is already a transparent PNG works too. A picture with a scene behind the objects does not: the kit cuts flat backdrops only.

Three options for a sheet that cuts badly:

| Option | Does |
|---|---|
| `--bg #rrggbb` | names the backdrop colour when it is guessed wrong |
| `--method studio` or `--method drawn` | `studio` for renders, `drawn` for flat line art with soft glows; without it the kit picks |
| `--no-shadow` | saves no shadows |

## What a cut writes

```text
art/props/
  chest.png          the prop, transparent
  chest_shadow.png   its shadow, the same size as chest.png
  chest.rig.json     yours, if you add one
  props.json         the list of props
  preview.png        look at this
  check.json         written by sheets check
  patches.png        written by sheets check: spots to look at
  anim/              written by sheets animate
```

`props.json` for the sample sheet, first prop only:

```json
{
 "sheet": "sheet.png",
 "sheet_size": [1400, 900],
 "background": "#ffffff",
 "warnings": [],
 "props": [
  {"name": "potion", "image": "potion.png", "shadow": "potion_shadow.png", "size": [255, 293],
   "anchor": [121.0, 259], "box": [113, 137, 368, 430], "pieces": 1, "edges": [], "method": "studio"}
 ]
}
```

| Field | Meaning |
|---|---|
| `background` | the backdrop colour of the sheet; `null` for a transparent sheet |
| `warnings` | what the cut wants you to know, such as names that were not used |
| `image`, `shadow` | file names in the same folder; `shadow` is `null` when there is none |
| `size` | width and height of the PNG |
| `anchor` | the point where the prop stands, in pixels of the PNG |
| `box` | left, top, right, bottom of the PNG on the sheet; it can reach past the sheet |
| `pieces` | how many separate painted parts were kept as one prop |
| `edges` | sheet edges the object touches; it is probably cut off there |
| `method` | how it was cut: `studio`, `drawn`, `studio+drawn` or `already transparent` |
| `sheet_file` | the way from this folder to the sheet, when they are close |

**In a game.** To stand a prop on the floor point (X, Y), put the top left corner of the PNG at (X - anchor x, Y - anchor y). Draw the shadow there first, then the prop. To lay the props out as on the sheet, put each at the left and top of its `box`.

## Names

`--names chest,lamp,plant` gives names in reading order: rows from the top, each row from the left. Objects at about the same height are one row. The numbers on `preview.png` show the order.

- Not allowed: `/ \ : * ? " < > |`, a leading dot, a name ending in `_shadow`, `preview`, `props`, `check`, the same name twice.
- Too many names: the last ones are not used. Too few: the rest are numbered. Both print a warning.
- To rename, cut again with the right names. Rename your rig files to match.

## One object or two

Without `--gap`, pieces that touch or nearly touch are one object. A small loose bit beside a much bigger object joins it: a spark, a drip, a puff of steam. Specks under about 12 pixels, far from everything, are left out.

`--gap N` replaces that rule: pieces closer than `N` pixels of the sheet are one object.

- One object came out as two: raise `N`.
- Two objects came out as one: lower `N`.
- A low `N` also splits things that have loose parts. At `--gap 2` the sample's bird and little mushroom become props of their own.

Read `preview.png` again after any `--gap`: the outlines can change too.

## Check

```bash
python3 $S/scripts/chibi.py sheets check art/props
```

It writes `check.json`. With `--strict` it exits with 1 when there is a problem, for scripts.

| It says | It means | Do |
|---|---|---|
| cut off at the left (or other) edge of the sheet | the object runs off the picture | get a sheet with a margin |
| only 21x21 px: too small | a speck or a loose bit became a prop | cut again with a bigger `--gap`, or repaint |
| looks like two objects touching | two things came out as one | see [one object or two](#one-object-or-two) |
| halo left over | backdrop colour stays on the outline | zoom in; `--bg`, or a flat backdrop |
| backdrop colour is left inside | a gap stayed filled | run the `sheets fix` it prints |

On a white or grey backdrop a gap and a highlight measure the same, so for those it says `look:` and writes `patches.png`, each spot close up with its `--open` value. It does not find a hole in pale paint, a scrap of a neighbour's shadow or a wrong anchor. Look.

## Fix one prop

`sheets fix` changes one spot of one prop, using only the sheet's own pixels. A new `sheets cut` into the same folder undoes it.

The points are pixels of `<name>.png`. `sheets check` prints them for backdrop left inside a prop. To read one yourself, draw the grid (a prop listed in `props.json` needs no rig file):

```bash
python3 $S/scripts/chibi.py overlay art/props/shield.png
```

It writes `shield_overlay.png`. Add `--crop 80,180,240,240` to zoom in.

**Backdrop left inside a loop or between bars.** A point inside the leftover, repeated for more:

```bash
python3 $S/scripts/chibi.py sheets fix art/props staff --open 51,116
```

**A hole or see-through patch in pale paint.** A point on the missing paint brings back the pale area round it, up to its outline:

```bash
python3 $S/scripts/chibi.py sheets fix art/props shield --keep 160,200
```

Then look at `preview.png`, which is drawn again, and at the prop over a dark colour. The command needs the sheet where it was; if it has moved, add `--sheet art/sheet.png`.

Where the outline is too faint to hold `--keep`, take the paint back with a polygon. Put the `box` from `props.json` in `crop`:

```bash
python3 -c "
from PIL import Image, ImageDraw
prop = Image.open('art/props/shield.png').convert('RGBA')
paint = Image.open('art/sheet.png').convert('RGBA').crop((1150, 108, 1471, 367))
mask = Image.new('L', prop.size, 0)
ImageDraw.Draw(mask).polygon([(100, 196), (160, 206), (222, 194), (212, 214), (140, 226)], fill=255)
prop.paste(paint, (0, 0), mask)
prop.save('art/props/shield.png')
"
```

```bash
python3 $S/scripts/chibi.py sheets preview art/props
```

The numbers are an example. Everything inside the polygon comes back as painted and solid, so keep it off the backdrop.

## Icons

```bash
python3 $S/scripts/chibi.py sheets icons art/props --sizes 256,128,64
```

Writes `art/props/icons/<name>_<size>.png`: each prop trimmed to its paint, centred in a square, see-through around it. The floor shadow is left out.

## Anchors

The anchor is the middle of the lowest edge of the object's biggest part. That is right for things that stand on a flat base. It is off when the lowest point is to one side: a chest with coins spilled in front, a big mushroom with a small one beside it, a hat with one low brim tip. Check the yellow cross.

Two ways to change it:

| Where | Lasts |
|---|---|
| `anchor` in `props.json` | until the next cut |
| `"anchor": [x, y]` in `<name>.rig.json` | stays after a new cut, and wins over `props.json`; `preview.png` does not show it |

`bounce` squashes onto the anchor. `spin` turns a prop about its own middle, on the anchor's floor line.

## Moving

Every prop in a folder gets the same clips. To give one prop other clips, name its PNG instead of the folder.

| Clip | Frames | Shadow |
|---|---|---|
| `bounce` | 16 at 16 a second | shrinks while the prop is up |
| `float` | 24 at 12 a second | shrinks while the prop is up |
| `sway` | 24 at 12 a second | still |
| `spin` | 16 at 14 a second | still; try `--shadow soft` or `none` |
| `pulse` | 20 at 12 a second | still |

All five loop. The other clips of the character skill (walk, wave and so on) mean nothing for a thing.

## Output files

Without `--format` you get `webp` and `sheet`, in `anim/` beside the prop.

| `--format` | Files |
|---|---|
| `webp` | `<name>_<clip>.webp`, transparent |
| `sheet` | `<name>_<clip>.png` and `<name>_<clip>.json`, for a game |
| `gif` | `<name>_<clip>.gif`, on a solid colour |
| `apng` | `<name>_<clip>.apng`, transparent |
| `mp4` | `<name>_<clip>.mp4`, on a solid colour; needs ffmpeg |
| `frames` | `<name>_frames/<clip>_000.png` and so on |

| Option | Does |
|---|---|
| `-o DIR` | writes somewhere else |
| `--scale 0.5` | half size |
| `--fps 24` | more frames a second; the loop takes as long |
| `--shadow auto` | the sheet's own shadow, the default; `soft` draws an oval; `none` leaves it out |
| `--background #1e2430` | a solid colour behind (quote it in a shell); by default only `gif` and `mp4` get one: the sheet's white or grey, else white |

All five clips of the six sample props take more than a minute and about 70 MB. Name the clips you need.

The `.json` of a sprite sheet, with the `frames` list shortened:

```json
{"image": "potion_bounce.png", "clip": "bounce", "frame_width": 238, "frame_height": 327,
 "frames": [[0, 0], [238, 0], [476, 0]], "fps": 16, "loop": true, "anchor": [111.0, 298.0], "scale": 1.0}
```

Frame `i` is the rectangle that starts at `frames[i]` and is `frame_width` by `frame_height`. Put its top left corner at (X - anchor x, Y - anchor y). Use this anchor, not the one in `props.json`: a frame is cropped to what it shows, so its size differs from the prop's and from clip to clip. The shadow is already in the frames.

## Rig files

`<name>.rig.json` beside the prop. `sheets animate` needs one only for glows, swinging parts, flames or your own anchor. `relief` and the plain `animate` command should have one too: without it they guess a character. The smallest rig file is complete:

```json
{"size": [250, 330]}
```

`size` is the size of the PNG, as in `props.json`. A new cut keeps your rig files and warns when one no longer fits.

Read coordinates off the grid that `overlay` draws. For a prop listed in `props.json` it needs no rig file: it shows the grid, the anchor `sheets animate` uses (the black cross) and whatever your rig file adds.

| Key | Does |
|---|---|
| `glows` | lights that brighten, most in `pulse`: `center`, `radius`, `color`, and `spill` (0 to 1, how far light spreads into the air) |
| `parts` | pieces that swing: give `"role": "sway"`, a `polygon` and a `pivot` |
| `fx` | `flame`, `lightning` or `ripple` inside a `polygon`, in every clip |
| `anchor` | where the prop stands |
| `height` | how far the clips carry the prop; smaller is calmer |

A glow for the sample lantern, `lantern.rig.json`. Run it with `--clips pulse`.

```json
{"size": [250, 330],
 "glows": [{"center": [118, 196], "radius": 34, "color": "#ffc257", "spill": 0.3}]}
```

Swinging leaves for the sample plant, `plant.rig.json`. The polygon takes the leaves and flowers and stops at the rim of the pot. The pivot is where the stems enter the soil. With `--clips sway` the leaves move and the pot stays.

```json
{"size": [304, 359],
 "parts": [{"name": "leaves", "role": "sway", "pivot": [128, 208],
            "polygon": [[0, 0], [304, 0], [304, 182], [172, 186], [150, 212], [108, 212], [88, 186], [0, 182]]}]}
```

A flame is `"fx": [{"kind": "flame", "polygon": [[x, y], ...], "anchor": "bottom"}]`. It moves the bright, coloured paint inside the polygon. Grey and dark paint, such as the sample lantern's bar, is held still, and the flame stops short of it.

More on the fields: [rigging](rigging.md).

## One prop with the character commands

`cutout`, `animate` and `relief` take a single object too. Write its rig file before `animate` or `relief`: without one they guess a head, arms and feet.

```bash
python3 $S/scripts/chibi.py cutout art/lamp.png -o art/lamp_cut
```

```bash
python3 $S/scripts/chibi.py animate art/lamp_cut --rig art/lamp.rig.json --clips bounce -o art/lamp_anim
```

```bash
python3 $S/scripts/chibi.py relief art/lamp_cut --rig art/lamp.rig.json -o art/lamp_3d
```

- A picture or a prop PNG picks up the rig file of the same name beside it. For a cut folder, name it with `--rig`.
- The `rig` command guesses a character. For a thing, write the few lines yourself.
- `cutout` is for one object. On a whole sheet it can keep the upper shadows as grey patches. Use `sheets cut` for that.
- `relief` pushes the painting into depth. `--depth 0.6` makes it flatter. `--turntable` adds a turning WebP.
