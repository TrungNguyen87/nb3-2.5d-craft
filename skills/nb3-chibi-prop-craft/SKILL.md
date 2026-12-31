---
name: nb3-chibi-prop-craft
description: >-
  Props for a 2.5D or 3D chibi game in one painted look: furniture, signs, plants, lamps, chests,
  potions and pickups. Cuts a sheet of painted objects into transparent PNGs with soft shadows and
  floor anchors, loops them (bounce, float, sway, spin, glow) and can push one out into a 3D model.
  New art is painted with Nano Banana 3 (NB3); a painting that exists is never repainted. Use it for
  game assets from a prop sheet, animated items or cut-outs of painted objects.
  道具、新物件、家具、摆件、植物、小动物、可爱的宠物、掉落物、道具表切图、抠图、循环动画、弹跳、漂浮、旋转、发光。
  Not for a character that walks and waves (nb3-chibi-character-craft), a walkable scene
  (nb3-chibi-scene-craft) or dress-up (nb3-chibi-paperdoll-craft).
license: MIT for code and text, CC0 1.0 for the sample art (see LICENSE)
compatibility: Python 3.9+ with numpy, scipy and Pillow; ffmpeg only for MP4. New art needs Nano Banana 3, called by the agent or used in the web. Pictures that already exist need no image model.
---

# Props: one sheet, many objects (`nb3-chibi-prop-craft`)

One painted sheet holds several objects. The kit cuts each one out with its soft shadow and notes the point where it stands. It can loop a prop or push it out into 3D. Nothing is repainted: what moves is the painting's own pixels.

## Which skill?

| The person wants | Use |
|---|---|
| furniture, signs, plants, lamps, chests, pickups; a sheet of objects cut apart | **this skill** |
| one painted character to move, or to become a 3D figure | `nb3-chibi-character-craft` |
| a place to walk through, with moving water and leaves | `nb3-chibi-scene-craft` |
| outfits and swappable gear on one body | `nb3-chibi-paperdoll-craft` |

A pet that walks or blinks is a character. A pet that only bobs or hops can be a prop.

## Rules before anything

1. **Never repaint a prop that exists.** Cut the painting the person has. Do not send it to an image model to clean it up or restyle it.
2. **The image model paints new art only.** Call it yourself if you can. If you cannot, use web relay: print the prompt, the files to attach and the path where the person saves the download.
3. **Say how many pictures you want and wait for a yes** before spending image credits. One sheet is one picture.
4. **Order one sheet first** and look at it next to their style picture before ordering more.
5. **Work in the person's project**, for example in `art/`. Never write their files into this skill's folder.
6. **Look at `preview.png` after every cut.** `check` counts pixels. It does not see a see-through highlight or a hole in a pale rim.

## Try the sample (no image model, no cost)

`$S` is this skill's folder. Run the commands from the person's project folder; that is where they write.

```bash
S=/path/to/nb3-chibi-prop-craft
```

```bash
python3 -m pip install -r $S/requirements.txt
```

```bash
python3 $S/scripts/chibi.py sheets cut $S/samples/props/sheet.png -o props --names potion,lantern,mushroom,chest,plant,signpost
```

Open `props/preview.png`: six numbered boxes with their names, and a yellow cross where each prop stands.

```bash
python3 $S/scripts/chibi.py sheets animate props --clips bounce,float --format webp
```

Watch `props/anim/potion_bounce.webp` and `props/anim/chest_float.webp`.

## Which way?

| You have | Do |
|---|---|
| a sheet of objects already painted | steps 2 to 4 |
| only a style picture | steps 1 to 4 |
| one object in one picture | the same `sheets cut`: it is a sheet of one |
| a sheet that is already transparent | the same `sheets cut`: it keeps the transparency and saves no shadows |
| a prop that should move in its own way | a [rig file](references/sheets.md#rig-files) |
| a prop wanted in 3D | [step 5](#5-a-prop-in-3d) |
| icons for an inventory or a shop | [`sheets icons`](references/sheets.md#icons) |
| a thing a character is holding | it cannot be cut out whole: the fingers cover its grip. With their say-so, paint it alone as a new prop, or dress a character with it in `nb3-chibi-paperdoll-craft` |
| props for a walkable page | cut them here, then use `nb3-chibi-scene-craft` |

## Five steps

### 1. Paint the sheet (new art only)

Use [prompt 3](references/prompts.md#3-a-prop-sheet). Attach their style picture as Image 1. List the props in reading order and ask for rows with wide gaps. Fewer props on a sheet means more pixels for each.

If a prop is white, pale or silver, change the backdrop in the prompt from white to flat magenta `#FF00FF`, or to green `#00FF00` when another prop is pink or purple. Pale paint on white can be cut through. More: [what to paint](references/sheets.md#what-to-paint).

With no image model: give the person the filled prompt, the full path of the style picture to attach, and the path to save the download to, for example `art/sheet.png`. Then wait for the file.

### 2. Cut the sheet

```bash
python3 $S/scripts/chibi.py sheets cut art/sheet.png -o art/props --names chest,lamp,plant
```

Names go in reading order: the top row from the left, then the next row. Without `--names` the props are `prop_01`, `prop_02` and so on. **Give every sheet its own `-o` folder.** A new cut removes the pictures that the last cut wrote there.

| It writes | What it is |
|---|---|
| `<name>.png` | the prop, transparent |
| `<name>_shadow.png` | its floor shadow, same size as the prop; only if it has one |
| `props.json` | the size, anchor and place on the sheet of each prop |
| `preview.png` | the props over dark, boxed and named, with their anchors |

The fields and how to use them in a game: [what a cut writes](references/sheets.md#what-a-cut-writes).

Then **open `art/props/preview.png`**: one object in each box, the right name on it, nothing missing, no backdrop left on it.

```bash
python3 $S/scripts/chibi.py sheets check art/props
```

It lists props cut off by the edge of the sheet, very small ones, two objects that seem to touch and backdrop left on an outline or inside a prop. **Where it says `look:`, open `art/props/patches.png`** and clear the spots that are gaps.

### 3. Fix what is wrong

| You see | Do |
|---|---|
| two objects in one box, with space between them | cut again with `--gap N`, `N` a bit smaller than the space in pixels |
| one object in two boxes (sparks, steam, a loose part) | cut again with `--gap N`, `N` a bit bigger than the space |
| two objects that touch or overlap | no number separates them: get a sheet with space between |
| a hole or a see-through patch in pale paint | new art: paint it on magenta. Their art: [`sheets fix`](references/sheets.md#fix-one-prop) `art/props NAME --keep X,Y` |
| backdrop left inside a loop of ribbon or a handle, or between bars | [`sheets fix`](references/sheets.md#fix-one-prop) `art/props NAME --open X,Y` |
| the yellow cross in a strange place | set the [anchor](references/sheets.md#anchors) |

### 4. Make them move

| Clip | It does | Suits |
|---|---|---|
| `bounce` | squashes, springs up, lands | pickups, chests, small creatures |
| `float` | hovers | potions, lamps, magic things |
| `sway` | loose parts swing; with none the whole prop leans | plants, flags, signs |
| `spin` | turns like a flat card | coins, gems |
| `pulse` | glows brighten and the prop swells a little | lamps and crystals that have glows |

```bash
python3 $S/scripts/chibi.py sheets animate art/props --clips bounce,float
```

One prop and one clip:

```bash
python3 $S/scripts/chibi.py sheets animate art/props/lamp.png --clips pulse -o art/lamp
```

Without `--clips` you get all five. Each comes as a WebP to look at and a sprite sheet (`.png` with `.json`) for a game, in `anim/` beside the props. Other formats, size and shadows: [output files](references/sheets.md#output-files).

For glows, swinging leaves or a flickering flame, write a [rig file](references/sheets.md#rig-files) beside the prop. Without glows `pulse` can hardly be seen. `spin` turns a prop about its own middle, on the anchor's floor line.

**Watch every loop.** The prop must still look like the painting.

### 5. A prop in 3D

Put a one-line rig file beside the prop first, `art/props/chest.rig.json`, with the prop's `size` from `props.json`:

```json
{"size": [401, 299]}
```

```bash
python3 $S/scripts/chibi.py relief art/props/chest.png -o art/chest_3d --turntable
```

It writes `chest.glb`, `chest.html` (drag to turn it), `preview.png` and a turning WebP. Without the rig file the kit guesses a character: a head, arms and feet. More: [one prop with the character commands](references/sheets.md#one-prop-with-the-character-commands).

## Limits

- One painting is one view. A prop has no back: `spin` shows the painting mirrored.
- 3D is the painting pushed out into depth. It is exact from the front and convincing only for a small turn. A plant or a signpost does not come apart into separate leaves and boards.
- Pale paint on a pale backdrop can turn see-through. A thin highlight right on an outline may stay so.
- Objects that touch on the sheet come out as one.
- The anchor is a guess from the lowest point. Check the cross.
