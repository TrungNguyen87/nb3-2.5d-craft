# A living file: what moves in a still picture

One small JSON file beside the picture names the regions and what each one does. The picture itself is never changed. Nothing outside a region moves, every loop closes, and the first frame is the painting itself (petals, leaves, snow and fireflies are already in the air on it).

## Commands

| `chibi.py living ...` | Does |
|---|---|
| `init pond.png` | writes `pond.living.json` with a commented example of every kind; `--force` replaces one |
| `overlay pond.png` | `pond_living.png` in the current folder: the picture under a numbered grid, with the regions. `--crop x0,y0,x1,y1` zooms, `-o` names the file |
| `check pond.png` | `check/motion.png` (pink moves, yellow only drifts past), `check/regions.png`, `check/living_check.json`. `--strict` exits 1 on problems |
| `animate pond.png` | `anim/living.webp`. `--format webp,gif,mp4,apng,sheet,frames` picks others; MP4 needs ffmpeg |

All of them take `--spec file.json`; without it they use the file named like the picture (`pond.living.json` for `pond.png`), or `living.json` beside it. `check` and `animate` take `--seconds` (4), `--fps` (12) and `-o` for the folder.

## The file

```json
{
 "size": [1080, 540],
 "regions": [
  {"name": "pond", "kind": "water", "box": [40, 420, 300, 90]},
  {"name": "willow", "kind": "foliage", "amount": 0.8,
   "polygon": [[420, 160], [520, 120], [600, 180], [580, 300], [440, 290]]},
  {"name": "mill", "kind": "spin", "box": [700, 60, 180, 180], "pivot": [790, 150], "count": 4}
 ]
}
```

`size` is the picture's width and height; all numbers are its pixels. `//` and `/* */` comments and trailing commas are allowed.

## Keys of a region

| Key | Default | Meaning |
|---|---|---|
| `kind` | required | one of the kinds below |
| `polygon` or `box` | required | `[[x, y], ...]`, or `[x, y, width, height]` |
| `name` | kind and number | must be unique |
| `amount` | 1 (0 to 20) | how strong; for particles, how big |
| `speed` | 1 (-20 to 20) | 2 is twice as fast, negative runs the other way, 0 stops |
| `anchor` | by kind | the held side: `bottom`, `top`, `left`, `right`, `none` (foliage, flame, smoke, cloth) |
| `flow` | none | `down`, `up`, `left`, `right` (water, cloud, smoke) |
| `pivot` | spin needs it | `[x, y]`, the hub |
| `count` | | spin: how many blades look alike. particles: how many |
| `style` | "petals" | particles only |
| `color` | from the painting, or the style | glow and particles: "#rrggbb" or a list |
| `note`, `comment` | | ignored |

Any other key is an error.

## Kinds

| Kind | What it does | For | Held side | Draw it |
|---|---|---|---|---|
| `water` | ripples; with `flow` it pours or runs | ponds, rivers, waterfalls | | a little loose |
| `foliage` | sways and rustles | trees, bushes, grass | bottom | loose |
| `flame` | flickers; only its bright coloured paint moves | campfires, torches | bottom | around the flame |
| `glow` | light swells slowly; no shape moves | lamps, windows, crystals | | around the light |
| `smoke` | wavers; with `flow` it streams | chimneys, steam | bottom | loose |
| `cloud` | drifts there and back; with `flow` it goes on and on | clouds, mist | | loose |
| `cloth` | waves from the held edge, folds catch light | banners, awnings, flags | top; `left` for a flag on a pole | loose |
| `float` | lifted out, bobs | balloons, islets, hovering things | | tight |
| `spin` | turns around `pivot`, clockwise | mill sails, wheels | | tight |
| `particles` | petals, leaves, fireflies, snow drift; sparkles blink | the air | | the box they stay in |

**Loose**: the rim of the region stays still, so leave some still paint around the thing. **Tight**: what is inside is lifted off the picture, so trace the object.

`"kind": "snow"` (or another style) is short for particles of that style. A lamp or lantern is `glow`, not `flame`: `flame` would bend its shape.

## Time

A region runs a whole number of cycles in one loop, so that the loop closes. At `speed` 1 one cycle takes about:

| water | pouring | foliage | flame | glow | smoke | cloud | cloth | float | one turn of spin | fireflies | sparkles |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 s | 1 s | 4 s | 1 s | 4 s | 2 s | 8 s | 2 s | 4 s | 4 s | 4 s | 2 s |

It is never less than one cycle. In the default 4 s loop a cloud therefore goes twice as fast as it would, and a mill without `count` makes at least one full turn. The loop has to be as long as the slowest cycle you want: `--seconds 8` (in a scene, `"seconds": 8`) for a cloud at its own pace, or for a mill at `"speed": 0.5`. A spin with `"count": 4` may turn only a quarter in one loop, because the sails look the same then.

## Float and spin: what is behind

The object is lifted out and its place filled with a soft blend of the colours around it. At rest the object covers the fill. When it moves, the fill shows:

- over plain sky it cannot be seen;
- over a painted tower, wall or tree it is a soft smudge.

In a walkable scene, avoid it: put the sails or the wheel on a clear layer of their own, over a painting that does not have them. Make that layer the same size as the one below and give it the same `depth`. Then nothing has to be guessed. To put a cut piece on such a layer, with its top left corner at 620, 40:

```bash
python3 -c "from PIL import Image; page = Image.new('RGBA', (2000, 540)); page.alpha_composite(Image.open('sails_cut.png').convert('RGBA'), (620, 40)); page.save('sails.png')"
```

A single picture has no second layer. There, lift only things that hang in open sky, or make a loose `cloth` or `foliage` of them.

## What `check` says

| Message | Do |
|---|---|
| does not visibly move | the region lies on flat colour, or `amount` is too small |
| no bright coloured paint in it | the `flame` region misses the flame |
| will look rubbery | bring `amount` back near 1 |
| lifts N% of the picture | a thing that big should not be lifted: trace tighter, or use another kind |
| turned 1/N of a circle it does not look the same | remove `count`, or put `pivot` on the true hub |
| has no regions yet | the file still has only the commented examples: take the `//` off one |
| pixels outside the regions change, the first frame differs, the loop jumps | a fault in the kit: report it with the file |

`check` counts pixels. Watch the animation before you hand it over.

## In a walkable scene

A layer takes the same file in its `"living"` key: see [living layers](scene.md#living-layers). The file's `size` is the layer's size. Draw regions small: the page stores every changing box, frame by frame. A full-width cloud strip costs far more than five lamps.
