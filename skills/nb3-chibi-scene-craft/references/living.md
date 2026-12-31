# A living file: what moves in a still picture

One small JSON file beside the picture names the regions and what each one does. The picture itself is never changed. Nothing outside a region moves, every loop closes, and the first frame is the painting itself (petals, leaves, snow and fireflies are already in the air on it, and a `walker` already stands at the start of its path). Only an optional [camera](#camera-a-slight-sway-of-the-whole-picture) moves everything.

## Commands

| `chibi.py living ...` | Does |
|---|---|
| `init pond.png` | writes `pond.living.json` with a commented example of every kind; `--force` replaces one |
| `overlay pond.png` | `pond_living.png` in the current folder: the picture under a numbered grid, with the regions (camera areas dashed). `--crop x0,y0,x1,y1` zooms, `-o` names the file |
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
| `pivot` | spin and swing need it | `[x, y]`: the hub, or the point it hangs from |
| `phase` | 0 (0 to 1) | how far into its cycle it already is, so that [neighbours do not move in step](#out-of-step-phase) |
| `count` | | spin: how many blades look alike. particles: how many |
| `style` | "petals" | particles only |
| `color` | from the painting, or the style | glow and particles: "#rrggbb" or a list |
| `note`, `comment` | | ignored |

Any other key is an error. `character` and `walker` have keys of their own, [below](#people-character-and-walker).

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
| `swing` | lifted out, [rocks a few degrees](#swing-things-that-hang) about `pivot` | lanterns, baskets, signs, cable cars | the `pivot` | tight, its cord too |
| `spin` | turns around `pivot`, clockwise | mill sails, wheels | | tight |
| `particles` | petals, leaves, fireflies, snow drift; sparkles blink | the air | | the box they stay in |
| `character` | someone in the painting breathes, blinks, waves | painted people and animals | | [traced closely](#character) |
| `walker` | a character painted on its own walks a path and back | a passer-by | | [a path](#walker) |

**Loose**: the rim of the region stays still, so leave some still paint around the thing. **Tight**: what is inside is lifted off the picture, so trace the object. A trace a few pixels outside it is fine: the cut settles on the painted outline.

`"kind": "snow"` (or another style) is short for particles of that style. A lamp or lantern is `glow`, not `flame`: `flame` would bend its shape.

## Time

A region runs a whole number of cycles in one loop, so that the loop closes. At `speed` 1 one cycle takes about:

| water | pouring | foliage | flame | glow | smoke | cloud | cloth | float | swing | one turn of spin | fireflies | sparkles | camera |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 s | 1 s | 4 s | 1 s | 4 s | 2 s | 8 s | 2 s | 4 s | 3 s | 4 s | 4 s | 2 s | 8 s |

It is never less than one cycle. In the default 4 s loop a cloud (and a camera) therefore goes twice as fast as it would, and a mill without `count` makes at least one full turn. The loop has to be as long as the slowest cycle you want: `--seconds 8` (in a scene, `"seconds": 8`) for a cloud at its own pace, or for a mill at `"speed": 0.5`. A spin with `"count": 4` may turn only a quarter in one loop, because the sails look the same then.

## Out of step: `phase`

Regions of one kind start their cycles together, so two lanterns swing as one. `"phase"` says how far into its cycle a region already is: give neighbours 0, 0.35, 0.7. The first frame is still the painting, because the motion is measured from there.

- A `float` or `swing` with a phase other than 0 or 0.5 moves about a point a little off the painted one.
- A `glow` with a phase also sinks below the painted light; at 0.5 it only dims and comes back. A warm lamp dims towards amber.
- It does nothing to `particles`, `spin`, or a region with a `flow`.

## Swing: things that hang

```json
{"name": "lantern", "kind": "swing", "pivot": [224, 97], "phase": 0.3,
 "polygon": [[220, 97], [229, 97], [229, 130], [246, 140], [246, 176], [226, 190], [204, 176], [204, 140], [220, 130]]}
```

A lantern, a basket, a sign or a cable car is lifted out and rocked about `pivot`: the hook, the bracket or the pulley it hangs from. At `amount` 1 it goes about 4 degrees each way, once in 3 s. The paint near the pivot stays put, so the thing stays joined to its support.

- Trace all of what hangs, cords included, from the pivot down, with a pixel or two to spare: at a very tight trace a pale rim or pale flowers can be taken for the background.
- Leave the support (bracket, beam, cable) out of the trace.
- Where something almost touches it, such as a post, use a smaller `amount`.

## Camera: a slight sway of the whole picture

The finished frame is seen as if the viewer had moved a little: near things slide against far ones, in one small slow loop. It needs no regions, though they can move under it. Give it `--seconds 8`.

```json
{
 "size": [1080, 1440],
 "camera": {
  "depth": 0.4,
  "areas": [
   {"box": [820, 500, 200, 260], "depth": 0.6},
   {"polygon": [[300, 280], [760, 280], [820, 1100], [260, 1100]], "depth": 1},
   {"polygon": [[0, 1440], [0, 1240], [420, 1060], [640, 1150], [300, 1440]], "depth": 1.4}
  ]
 },
 "regions": []
}
```

| Key of `camera` | Default | Meaning |
|---|---|---|
| `depth` | 1 (0 to 3) | how near everything outside the areas is: 0 far, 3 very near |
| `still` | 1 (0 to 3) | the depth that does not move; nearer paint slides one way, farther paint the other |
| `areas` | none | a `polygon` or `box` with its `depth`; a later one covers an earlier one, so list far to near |
| `amount` | 1 (0 to 3) | how far. At 1, paint one whole step of depth from `still` slides 8 px each way in a 1000 px picture (16 px in a 2000 px one), and a third as much up and down |
| `speed` | 1 (-20 to 20) | as for a region |
| `note`, `comment` | | ignored |

- Areas may be rough. The depth is spread a little round each near area and softened, so nothing tears and no holes open. What is just around a near thing moves partly with it.
- Steps of up to about 1 between neighbours look right. Larger ones bend the paint between them, so keep a railing or a rope wholly inside one area.
- The first frame is the painting, the picture's edges are held, and nothing is blurred.
- A camera redraws the whole picture for every frame, so it renders far slower than regions do.

A `character` breathes once in about 4 s and blinks every 3 or 4 s, and a `walker` goes there and back once in each loop.

## Float and spin: what is behind

This goes for `swing` too, which moves only a few pixels and so shows very little of the fill. The object is lifted out along its painted outline, the backdrop's colour is taken out of its soft edge, and its place is filled from the colours across the gap. Other lifted things are never borrowed from, and a `spin` leaves a small round hub where it is painted. At rest the object covers the fill. When it moves, the fill shows:

- over plain sky it cannot be seen;
- behind thin blades or cords, a straight edge or a stripe that passes behind them carries on;
- behind a wide thing over a painted tower, wall or tree it is a soft smudge.

In a walkable scene, avoid it: put the sails or the wheel on a clear layer of their own, over a painting that does not have them. Make that layer the same size as the one below and give it the same `depth`. Then nothing has to be guessed. To put a cut piece on such a layer, with its top left corner at 620, 40:

```bash
python3 -c "from PIL import Image; page = Image.new('RGBA', (2000, 540)); page.alpha_composite(Image.open('sails_cut.png').convert('RGBA'), (620, 40)); page.save('sails.png')"
```

A single picture has no second layer. There, lift only things that hang in open sky, or make a loose `cloth` or `foliage` of them.

## People: `character` and `walker`

Both are moved as the kit's paper puppets. At rest a character is the painting itself, and only what differs from that pose goes into the picture.

### character

Someone the painter put there. It is lifted off along its outline, the spot behind it filled, and it breathes and blinks; `moves` adds a waving hand, a nodding head, a swinging lantern.

| Key | Default | Meaning |
|---|---|---|
| `polygon` | required | traced round the whole figure |
| `rig` | none | the parts that turn and the eyes, in picture pixels |
| `moves` | none | `[{"part": name, "swing": degrees up to 90, "speed": 1, "phase": 0}]`: the part turns to and fro about its pivot, clockwise first, once a second at speed 1 |
| `clip` | "idle" | what it does: a clip of [`animate`](motion.md); `idle` breathes and blinks |
| `snap` | 3% of its height, 3 to 10 | how many pixels around the trace to look for the painted outline; 0 keeps the trace |
| `front` | none | polygons of things painted in front of it: it stays behind them |
| `amount`, `speed` | 1 | how much it moves, and how fast; 0 stands still |

```json
{"name": "girl", "kind": "character",
 "polygon": [[414, 300], [468, 296], [490, 352], [486, 470], [430, 474], [420, 400], [380, 356], [388, 334], [420, 370]],
 "rig": {"parts": [
           {"name": "head", "pivot": [450, 376], "polygon": [[410, 292], [492, 292], [492, 364], [450, 382], [414, 368]]},
           {"name": "arm_left", "side": "left", "pivot": [424, 390], "polygon": [[376, 336], [392, 328], [432, 378], [420, 398]]}],
         "eyes": [{"center": [436, 342], "radius": [6, 7]}, {"center": [466, 342], "radius": [6, 7]}]},
 "moves": [{"part": "arm_left", "swing": 12, "speed": 1.2}]}
```

- **Trace on the outline or a hair outside it, never inside**, and go into the gaps (between a raised arm and the head). In `overlay` the white line is the cut the kit found.
- `rig` holds the `parts` and `eyes` of [a rig](rigging.md#parts). A part named after a role (`head`, `arm_left`, `foot_right`) gets that role; any other name (`magnifier`, `paw`) is a held thing, lifted off and turned as one piece. Without parts it still breathes.
- A head tilts when its `pivot` is under the chin; with the pivot at the side of the neck it also bobs, like a nod.
- If a swinging arm drags its neighbour along, give that part `"cut": true`.
- `wave`, `cheer` and `cast` are made for arms that hang. For a hand the painter already raised, keep `idle` and use `moves`.
- A character whose feet are lower is nearer: it is drawn over the others.
- Where a part moves away, the spot behind it is a soft blend of the paint around it: keep swings small over detailed paint.
- Keep `float` and `spin` regions off a character.

### walker

A second painting, walking `path` from the first point to the last and back.

| Key | Default | Meaning |
|---|---|---|
| `picture` | required | the walker's painting (or a folder `cutout` wrote), named from the living file |
| `rig` | the rig beside the picture, else one is guessed | its rig file, named from the living file |
| `path` | required | `[[x, y, height], ...]`: where its feet are and how tall it is there |
| `front` | none | polygons of the picture drawn over it: rail posts, a rope, a bush |
| `speed` | 1 | how many times there and back in one loop, a whole number; 0 stands still, negative starts at the far end |
| `amount` | 1 | how much it bobs and swings as it steps; 0 leaves it out |

```json
{"name": "visitor", "kind": "walker", "picture": "visitor.png",
 "path": [[60, 880, 150], [420, 760, 132], [700, 700, 120]],
 "front": [[[96, 780], [112, 780], [112, 900], [96, 900]]]}
```

- The steps follow the ground covered, so the feet do not slide. A long path needs a long loop: `--seconds 12` and up.
- A painting that faces sideways (`"facing": "right"` or `"left"` in its rig) is mirrored for the way back. One that faces the viewer waddles facing the viewer both ways.
- Characters whose feet are lower than its own are drawn over it. Whatever else is nearer than the path goes into `front`.
- It is added to the picture, so `check` counts it with what only drifts past.

## What `check` says

| Message | Do |
|---|---|
| does not visibly move | the region lies on flat colour, or `amount` is too small |
| the cut is N% of the trace | trace the `character` closer to its outline, or set `snap`; look with `overlay` |
| walks N of its own heights a second | make the loop longer, as it says, or the `path` shorter |
| no bright coloured paint in it | the `flame` region misses the flame |
| will look rubbery | bring `amount` back near 1 |
| lifts N% of the picture | a thing that big should not be lifted: trace tighter, or use another kind |
| turned 1/N of a circle it does not look the same | remove `count`, or put `pivot` on the true hub |
| camera: moves nothing | give an area a `depth` unlike `still`, or raise `amount` |
| the pivot is far away from the polygon | `pivot` is in the wrong place: it belongs at the top of what hangs, or the hub |
| has no regions yet | the file still has only the commented examples: take the `//` off one |
| pixels outside the regions change, the first frame differs, the loop jumps | a fault in the kit: report it with the file |

`check` judges the regions without the camera. It counts pixels: watch the animation before you hand it over.

## In a walkable scene

A layer takes the same file in its `"living"` key: see [living layers](scene.md#living-layers). The file's `size` is the layer's size. A `"camera"` is refused there, because the page has a parallax of its own. A `walker`'s files are found from the living file's folder; in a spec written inside the scene file, give them full paths. Draw regions small: the page stores every changing box, frame by frame. A full-width cloud strip costs far more than five lamps. A `walker` changes the whole box round its path, so give it a short path there.
