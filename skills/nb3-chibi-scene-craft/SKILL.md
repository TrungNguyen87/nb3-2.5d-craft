---
name: nb3-chibi-scene-craft
description: >-
  Walkable 2.5D side-view scenes and living pictures in a painted 3D chibi look. Stacks painted
  layers (sky, hills, town, plank walkway, front leaves) into one web page with parallax, tap or
  hold-to-walk, drag to look, neighbours to talk to and a flying postcard. Also makes a still
  background move: water, swaying trees, flames, lamps, clouds, banners, windmills, falling petals.
  New art is painted with Nano Banana 3 (NB3); a painting that exists is never repainted. Use it for
  a cosy side-scrolling town, a moving game background or "make this picture move".
  场景、横版小镇、2.5D、视差分层、背景图层、走动、让静态图动起来、动态壁纸、水流、瀑布、树叶摇摆、火焰、灯光、云、旗帜、风车、飘花、明信片。
  Not for one character (nb3-chibi-character-craft), props (nb3-chibi-prop-craft) or dress-up
  (nb3-chibi-paperdoll-craft).
license: MIT for code and text, CC0 1.0 for the sample art (see LICENSE)
compatibility: Python 3.9+ with numpy, scipy and Pillow, and a web browser for the page; ffmpeg only for MP4. New art needs Nano Banana 3, called by the agent or used in the web. Pictures that already exist need no image model.
---

# Scenes: walk through a painting, or make it move (`nb3-chibi-scene-craft`)

Two things come out of this folder:

- **a walkable page**: painted layers from far to near, a character who walks a plank walkway, neighbours who talk, a postcard to catch. One `index.html` that opens from the file;
- **a living picture**: one still painting in which water, leaves, flames, clouds or a mill move. A WebP, GIF or MP4, or a layer of the page.

Nothing is repainted. What moves is the painting's own paint. Falling petals and the like are drawn by code, and the spot behind a lifted object is filled with a soft blend.

## Which skill?

| The person wants | Use |
|---|---|
| a place to walk through, or a still picture that moves | **this skill** |
| one painted character to move, or to become a 3D figure | `nb3-chibi-character-craft` |
| furniture, signs, plants, lamps, chests; a sheet of objects cut apart | `nb3-chibi-prop-craft` |
| outfits and swappable gear on one body | `nb3-chibi-paperdoll-craft` |

If the one you need is not installed, say so.

## Rules before anything

1. **Never repaint a picture that exists.** Move it or cut it. Do not send it to an image model to clean it up, widen it or redraw it.
2. **The image model paints new art only.** Call it yourself if you can. If you cannot, use web relay: print the prompt, the files to attach and the path where the person saves the download.
3. **Say how many pictures you want and wait for a yes** before spending image credits. Then order one and look at it before ordering the rest.
4. **Work in the person's project**, for example in `town/`. Never write their files into this skill's folder.
5. **Look before you say it works.** Open the preview, the overlay and the animation, and play the page. `check` counts pixels. It does not see a smudge or a pink rim.

## Try the sample (no image model, no cost)

`$S` is this skill's folder. Run the commands from the person's project folder; that is where they write.

```bash
S=/path/to/nb3-chibi-scene-craft
```

```bash
python3 -m pip install -r $S/requirements.txt
```

```bash
python3 $S/scripts/chibi.py scene preview $S/samples/scene/scene.json --guides -o preview.png
```

`preview.png` is one screen of the sample town, with its ground line and places marked.

```bash
python3 $S/scripts/chibi.py scene build $S/samples/scene/scene.json -o lanternwick
```

Open `lanternwick/index.html` in a browser. Hold an arrow to walk, drag the sky, talk to both neighbours, catch the postcard.

## Which way?

| You have | Do |
|---|---|
| nothing yet, or one style picture | [make a walkable scene](#make-a-walkable-scene), steps 1 to 6 |
| layer paintings already | the same, from step 3 |
| one still background picture | [make one picture move](#make-one-picture-move) |
| that picture, and a character to walk in it | [walk inside one picture](#walk-inside-one-picture) |

## Make a walkable scene

### 1. Start the folder

```bash
python3 $S/scripts/chibi.py scene init town
```

It writes `town/scene.json`, a commented starter for a walk 3000 px long. Every key: [scene.md](references/scene.md).

### 2. Paint the pictures (new art only)

A first scene is at least eight pictures: five layers, two characters and the postcard. A long town needs more than one painting for some layers.

| Picture | Prompt | What it has to be |
|---|---|---|
| sky | [a scene in layers](references/prompts.md#5-a-scene-in-layers), `sky` | all sky; no magenta, no ground |
| far | layer `far` | hills and islets on magenta |
| town | layer `town` | houses, trees and stalls on one flat ground line, on magenta |
| walkway | layer `walkway` | planks from the left edge to the right edge, on magenta. Add: `The top of the walkway at two thirds of the height; below the planks, soil and stones down to the bottom edge.` |
| front | layer `front` | a few leaves at the bottom edge, on magenta |
| player, neighbour | [a new character](references/prompts.md#1-a-new-character-in-their-style) | whole body on flat white, feet visible |
| postcard | [a prop sheet](references/prompts.md#3-a-prop-sheet) with one prop | a small winged envelope. Ask for flat magenta, not white, and no shadow |

Attach the same style picture to every prompt, so that light and colours agree. Ask for PNG. Save the layer and postcard downloads in `town/raw/` as `sky.png`, `walkway.png`, `town_1.png` and so on. The two characters go straight into `town/` as `player.png` and `npc.png`.

With no image model: give the person the filled prompt, the full path of the style picture to attach, and the path to save the download to. Then wait for the file.

### 3. Make the layers usable

The page uses a layer file exactly as it is. It does not cut it and it never scales it. So each layer needs:

| Need | Or else |
|---|---|
| real transparency (every layer but the sky) | the magenta shows |
| the right scale: painted 540 px tall, one layer pixel is one view pixel | things are too big or too small |
| enough width | a gap shows at an end of the walk |
| one flat ground line | houses float or sink |

For the 3000 px walk of the starter: sky 1332 px, far 1752, town and walkway 3000, front about 3400. The rule: [how wide a layer must be](references/scene.md#how-wide-a-layer-must-be). Add `"width": 3000` to `town/scene.json`: without it the world is as wide as your widest depth-1 layer, and the other one falls short.

**Size first, then cut.** A 21:9 painting is about 1260 px wide at 540 px tall. This brings paintings to 540 px and sets them side by side. Name a file again to repeat it: every second copy is mirrored, so planks and hills meet. The paint of a repeated picture has to reach both side edges; a bare margin becomes a gap.

```bash
python3 - town/raw/walkway_wide.png town/raw/walkway.png town/raw/walkway.png town/raw/walkway.png <<'EOF'
import sys
from PIL import Image, ImageOps
out, *paths = sys.argv[1:]
ims = [Image.open(p).convert("RGB") for p in paths]
ims = [i.resize((round(i.width * 540 / i.height), 540), Image.LANCZOS) for i in ims]
ims = [ImageOps.mirror(i) if n % 2 and paths[n] == paths[n - 1] else i for n, i in enumerate(ims)]
wide = Image.new("RGB", (sum(i.width for i in ims), 540))
for n, i in enumerate(ims):
    wide.paste(i, (sum(j.width for j in ims[:n]), 0))
wide.save(out)
print(wide.size)
EOF
```

| Layer | Name in the command | Then |
|---|---|---|
| sky | one file, twice | give `town/sky.png` as the output; nothing to cut |
| far, walkway, front | one file, two or three times | cut |
| town | `town_1.png town_2.png town_3.png`, separate paintings, each with bare magenta at both sides | cut |

**Cut with the colour the picture really has.** An image model rarely gives exact `#FF00FF`. Read it from a bare corner:

```bash
python3 -c "from PIL import Image; print('#%02x%02x%02x' % Image.open('town/raw/walkway_wide.png').convert('RGB').getpixel((2, 2)))"
```

```bash
python3 $S/scripts/chibi.py cutout town/raw/walkway_wide.png --bg '#f30cec' -o town/raw/walkway_cut
```

Use the colour the first command printed. **Open `town/raw/walkway_cut/preview.png`.**

| You see | Do |
|---|---|
| the warning "the border is not a plain backdrop" | expected when paint runs off the edges; judge by the preview |
| much magenta still there | `--bg` is not the colour of the picture; read it again |
| a clear pink rim | soft edges: the picture was enlarged or saved as JPEG, or has a glow or blur against the magenta. Shrink before you cut, never enlarge |
| a faint pink line on a few edges | the cut can leave one even from a good painting. Judge it in `scene preview`, where it lies over the sky |
| magenta left under eaves or between fence rails | cut again with `--open X,Y`, once for each patch (below) |
| pale paint gone | `--keep X,Y` on the missing paint |
| the floor shadows gone | they are in `shadow.png` beside `figure.png`: make it a layer of its own, just before this one, with the same `depth`, `x` and `y` |

Small closed gaps (under eaves, between rails, stems and branches) can stay magenta in any layer. This prints an `--open` for every patch of backdrop still inside a cut; here for the town. Run it for each layer you cut, add what it prints to that cut command and run the cut again:

```bash
python3 - town/raw/town_wide.png town/raw/town_cut/figure.png <<'EOF'
import sys
import numpy as np
from PIL import Image
from scipy import ndimage
raw = np.array(Image.open(sys.argv[1]).convert("RGB")).astype(int)
cut = np.array(Image.open(sys.argv[2]).convert("RGBA"))
left, count = ndimage.label((np.abs(raw - raw[2, 2]).max(axis=2) <= 12) & (cut[..., 3] > 200))
for i in range(1, count + 1):
    ys, xs = np.nonzero(left == i)
    if xs.size >= 8:
        print(f"--open {xs[xs.size // 2]},{ys[xs.size // 2]}", end=" ")
EOF
```

Put `figure.png` of the cut folder in `town/` under the layer's name. For the walkway, also trim the empty rows above it, so that the starter's `"y": 400` fits. The trimmed picture must be 140 px tall or more, or a gap shows under the planks:

```bash
python3 -c "from PIL import Image; im = Image.open('town/raw/walkway_cut/figure.png'); im.crop((0, im.getbbox()[1], im.width, im.height)).save('town/walkway.png')"
```

For the other layers a copy is enough:

```bash
cp town/raw/town_cut/figure.png town/town.png
```

**The postcard** is cut the same way, then trimmed to its paint:

```bash
python3 -c "from PIL import Image; im = Image.open('town/raw/postcard_cut/figure.png'); im.crop(im.getbbox()).save('town/postcard.png')"
```

**The ground line.** The walkway's top lies at y 400 and the feet walk at `"ground": 440`, a little way down the planks. Read the row on which the things of the town stand:

```bash
python3 $S/scripts/chibi.py living overlay town/town.png -o town_grid.png
```

Set that layer's `"y"` to 400 minus the row. A painting with its ground line at row 405 gets `"y": -5`.

### 4. The characters

A character is a painting on a flat backdrop (or a folder made by `cutout`). The build cuts it and animates that one painting: the player idles, walks and cheers, a neighbour idles and waves. Give each a rig beside it; without one the build guesses.

```bash
python3 $S/scripts/chibi.py rig town/player.png --view three_quarter --facing right
```

```bash
python3 $S/scripts/chibi.py overlay town/player.png
```

**Open `town/player_overlay.png`** and correct `town/player.rig.json` until every part is right ([rigging](references/rigging.md)). The first guess often misses the eyes.

```bash
python3 $S/scripts/chibi.py check town/player.png --clips idle,walk
```

Do the same for `npc.png`. `--view` and `--facing` say what the painting shows. With `side` or `three_quarter` and a facing, the character turns round to walk the other way (the picture is mirrored, so a lantern changes hands). With `front` it never turns, and its walk is a waddle.

### 5. Preview, then build

```bash
python3 $S/scripts/chibi.py scene preview town --guides -o town_preview.png
```

Look: no gap at the sides, houses standing on the walkway, feet on the planks. Look at both ends too, with `--at 0` and `--at 3000`.

```bash
python3 $S/scripts/chibi.py scene build town -o town_game
```

Read what it prints. It warns about a layer that is too narrow and about living loops that are too large.

### 6. Play it

Open `town_game/index.html`. Walk to both ends. Drag the sky. Talk to each neighbour. Catch the postcard. Make the window narrow, or open it on a phone. Every control: [what the page does](references/scene.md#what-the-page-does).

The page is one file with every picture inside. Send it or host it as it is; it loads nothing from the network.

## Make one picture move

Their painting stays as it is. A small file beside it says which region moves how.

```bash
python3 $S/scripts/chibi.py living init art/pond.png
```

It writes `art/pond.living.json` with a commented example of every kind. Nothing moves yet.

```bash
python3 $S/scripts/chibi.py living overlay art/pond.png
```

**Open `pond_living.png`**: the picture under a grid numbered in picture pixels. Read the coordinates, write the regions, and run it again to see them drawn. `--crop x0,y0,x1,y1` zooms in.

| In the picture | `kind` |
|---|---|
| a pond or river | `water` |
| a waterfall | `water` with `"flow": "down"` |
| trees, bushes, grass | `foliage` |
| a campfire or torch flame | `flame` |
| lamps, lit windows, crystals | `glow` |
| chimney smoke, steam | `smoke` |
| clouds, mist | `cloud` |
| banners, awnings, flags | `cloth` |
| a balloon, an islet, anything that hovers | `float` |
| mill sails, wheels | `spin` |
| petals, leaves, snow, fireflies, sparkles | `particles` |

Keys and limits of each: [living.md](references/living.md).

```bash
python3 $S/scripts/chibi.py living check art/pond.png
```

```bash
python3 $S/scripts/chibi.py living animate art/pond.png --format webp,mp4
```

**Watch `anim/living.webp`**: calm movement, no doubled edges, nothing smeared. Lower `"amount"` where it is rubbery. A loop holds only whole cycles, so for a cloud, or a mill that should turn slowly, add `--seconds 8`. MP4 is far smaller than WebP or GIF; WebP keeps the exact colours.

### Walk inside one picture

Resize it to 540 px tall first, and write the living file on that copy.

```bash
mkdir -p walk
```

```bash
python3 -c "from PIL import Image; im = Image.open('art/pond.png'); im.resize((round(im.width * 540 / im.height), 540), Image.LANCZOS).save('walk/pond.png')"
```

Run the `living` steps above on `walk/pond.png`. Add a rigged `player.png` and write `walk/scene.json`:

```json
{"title": "My picture", "ground": 440,
 "layers": [{"image": "pond.png", "living": {"spec": "pond.living.json", "seconds": 4, "fps": 8}}],
 "player": {"picture": "player.png", "height": 140, "x": 300}}
```

Set `"ground"` to the row of the floor in the picture. Then `scene preview walk --guides` and `scene build walk` as above. Keep the view 540 px tall: a larger `"view"` keeps more of a big painting, but the page then draws its words and buttons small.

## Limits

- One painting is one view. A character has no back: walking the other way shows the painting mirrored.
- A character painted from the front only waddles sideways.
- A lifted object (`float`, `spin`) leaves a soft fill where it was. Over plain sky it does not show. Over a painted tower it shows as a smudge: [put the sails on a clear layer](references/living.md#float-and-spin-what-is-behind).
- Apart from particles, living regions only move and light the paint that is there: no splashes, no new leaves on a tree, no back of a wheel.
- The page grows with its pictures: the sample is about 15 MB. Large living regions and tall characters cost the most.
- It is a walk, not a game engine: no jumping, no collisions, no saving.

## Files

| Path | What it is |
|---|---|
| `scripts/chibi.py` | every command: `scene`, `living`, `cutout`, `rig`, `overlay`, `check` |
| `kit/puppet/scene.py`, `kit/puppet/living.py` | the scene builder and the living pictures |
| `kit/scene/` | the page and its script |
| `samples/scene/` | Lanternwick: five layers, two living files, a neighbour and a postcard |
| `samples/chibi/` | two more characters that the sample uses, with their rigs |
| `references/scene.md` | every key of `scene.json`; what the page does |
| `references/living.md` | every key and kind of a living file |
| `references/prompts.md` | prompts for new art |
| `references/rigging.md`, `references/motion.md` | character rigs, clips and exports |
| `references/style-lock.md`, `references/troubleshooting.md` | keeping the look; fixes for a character's cut and motion |
