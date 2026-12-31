# The wardrobe: file, painting, placing, layers, checks

A wardrobe is a folder with one body painting, its rig, the item paintings and `wardrobe.json`. Keep it in the person's project.

## The file

| Key | Needed | Value |
|---|---|---|
| `base` | yes | the body: a painting on a flat backdrop, a transparent PNG, or a folder made by `cutout` |
| `rig` | no | the body's rig. Without it the kit takes the rig beside the body, else guesses one and says so |
| `items` | yes | `"name": {item keys}`, may be `{}` |
| `outfits` | no | `"name": [item names]`, in the order they are put on |

Paths are relative to the folder of `wardrobe.json`. An unknown key is an error.

For example, a wardrobe with two items (the numbers are pixels of its own body painting):

```json
{
  "base": "body.png",
  "rig": "body.rig.json",
  "items": {
    "cape": {"file": "cape.png", "at": [513.5, 751], "layer": "behind", "role": "sway"},
    "staff": {"file": "staff.png", "at": [694.5, 619.5], "grip": [692, 752, 36],
      "glows": [{"center": [701, 323], "radius": 34, "color": "#8fdcff"}]}
  },
  "outfits": {"wizard": ["cape", "staff"]}
}
```

## Item keys

All points and radii are pixels of the body painting, counted from its top left corner. `place` numbers its grid the same way.

| Key | Value | Default | Meaning |
|---|---|---|---|
| `file` | path | needed | the item: a painting on a flat backdrop, a transparent PNG, or a `cutout` folder |
| `at` | `[x, y]` | needed | where the middle of its paint goes (not the middle of its picture file) |
| `width` | pixels | none | how wide its paint is on the body; the height follows. Measured before `rotate` |
| `scale` | number | 1 | body pixels per item pixel. Give `scale` or `width`, not both |
| `rotate` | degrees | 0 | turn it clockwise around its middle |
| `layer` | `front` or `behind` | `front` | `behind` puts it under the body |
| `grip` | `[x, y, radius]` | none | it is held here, see [grips](#grips) |
| `part` | a part of the rig | chosen | the part it rides on |
| `fit` | `cloth` or `solid` | chosen | `cloth` bends with what is under it; `solid` moves as one piece with one part |
| `role` | `hat`, `sway`, `wing`, `tail` or `item` | none | it gets its own layer and moves as that kind of part does |
| `pivot` | `[x, y]` | chosen | the point it turns around when it has a `role` or a `grip` |
| `glows` | list | none | light that pulses, written as in a rig |
| `fx` | list | none | flames, lightning or ripples that move, written as in a rig |
| `floats` | `true` | `false` | it is meant not to touch the body |

What is chosen when you leave a key out:

| Key | Choice |
|---|---|
| `part` | with a grip, the arm at the circle; behind, the head if most of it is above the neck, else the body; in front, the part under most of it |
| `fit` | `cloth` for a front item that lies mostly on the body and across several parts (and less than half on one arm or foot), else `solid`. Ignored for items with `role` or `grip` and for behind items |
| `pivot` | the grip centre; `sway` its top; `hat` just above its lower edge; `wing` and `tail` the end at the body; else its middle |

`glows` and `fx` have the fields of a [rig](rigging.md#the-fields). Their points are body pixels. On a white backdrop give a glow `"spill": 0.1`, or it can read as a smudge.

## Layers and order

From back to front:

1. the floor shadow;
2. `behind` items, a later one nearer to the body;
3. the body;
4. front items, each over the ones before it in the outfit's list;
5. what the body painting itself holds (rig parts with role `item` or `"cut": true`).

- Put gloves before a held item in the list. What was put on earlier is drawn over the handle inside the grip circle.
- Eyes blink under what is worn. Glasses do not blink.
- A body glow that an item covers goes dark.
- With nothing on, the picture is the body painting exactly.

## How each item moves

`place` prints one line for each item. Read it: it says what the kit decided.

| It prints | Meaning | Typical | To change it |
|---|---|---|---|
| `follows head`, `follows body` | painted on and moves as one piece with that part | hat, hair, glasses, vest | `part` |
| `follows foot_left and foot_right` | two pieces in one painting, each with its own part | boots, gloves | `part` puts both on one |
| `bends with the body under it` | cloth: each spot moves as what lies under it | shirt, dress, trousers | `"fit": "solid"` |
| `follows ... ; the rest bends with the body under it` | some pieces solid, some cloth | boots painted together with a shirt | separate items |
| `held, swings with arm_right` | own layer, turns with the arm | staff, sword, shield | `grip`, or `part` with `"role": "item"` |
| `behind, sways on body` | own layer under the body, sways | cape | `"role": "sway"` |
| `behind, rides on body` | own layer under, moves with that part | backpack, quiver | `part` |
| `bobs like a hat on head` | own layer, lags behind the head | loose hat | `"role": "hat"` |
| `flaps on body`, `wags on body` | wings, a tail | wings, tail | `role` |

The kit calls a front item cloth when most of it lies on the body, across more than one part, and less than half of it on any one arm or foot. Pieces that lie on different parts are judged one by one. Two cases need a hand:

- Pairs. Boots and gloves painted two in one picture need no key: each follows its own foot or arm. Keep the two apart; touching, they count as one thing. A tall boot that lies more on the leg than on the foot is not taken for a boot (it prints `follows body` or `bends with the body under it`): make the two boots two items and give each its `part`.
- Long skirts. Cloth that reaches down over the feet is dragged by the steps. Keep the hem above the feet, or use `"fit": "solid"`. The item then moves as one piece with the body, sleeves too.

## Grips

`"grip": [x, y, radius]` is a circle on the fist that holds the thing.

- Inside the circle the hand is drawn over the item, so the fingers close round the handle.
- The arm is the one with the most paint in the circle, else the nearest arm. `part` overrides.
- The item turns around the centre of the circle, and the hand turns with it.
- Too large a circle: sleeve and arm cover the handle. Too small: no fingers over it.
- With `"layer": "behind"` nothing is drawn over the item. `check` notes it.
- No fingers wanted (a shield worn on the outside of the arm): no `grip`; use `"part": "arm_left"`, `"role": "item"` and a `"pivot"`.

A shield set that way:

```json
"shield": {"file": "shield.png", "at": [327.5, 754], "part": "arm_left", "role": "item", "pivot": [336, 750]}
```

## Painting the body

Every outfit is fitted to this one picture, so get it right first.

- Plain, close-fitting clothes in one calm colour.
- Bare head, hair close enough for hats to sit on it.
- Empty hands, closed loosely as round a handle if they will hold things.
- Standing, the whole figure with a margin all round, arms a little away from the body, eyes open.
- A flat backdrop, white or a colour it does not wear, with only a soft contact shadow.
- 1024 px or more on the long side.

Use [prompt 1](prompts.md#1-a-new-character-in-their-style). Write the list above into its `Character:` line, for example `a young adventurer, short brown bob, plain beige tunic and brown shorts, bare head, empty hands closed loosely`.

Look at the cut before you rig:

```bash
python3 $S/scripts/chibi.py cutout doll/body.png -o doll/body_cut
```

If `doll/body_cut/preview.png` is right, keep `"base": "body.png"`. If you had to fix the cut with `--keep` or `--open`, use the folder: `"base": "body_cut"`, run `rig` on `doll/body_cut` and leave `"rig"` out.

Rig it as in [rigging](rigging.md): `head`, `arm_left`, `arm_right`, `foot_left`, `foot_right`, and two `eyes`. A body needs no `item` or `hat` part: delete one if the guess made it (it can take the hair for a hat).

## Painting the items

Use [prompt 4](prompts.md#4-paper-doll-one-body-many-items). One item to a picture, alone, seen from the same angle as the body, with a margin, on a flat backdrop, with no shadow and no text.

| Item | Also ask for |
|---|---|
| hat | the hat alone, tilted as it will sit |
| shirt, dress, trousers | front view, sleeves at the angle of the body's arms; big enough to cover the plain clothes |
| boots, gloves | the pair in one picture, as far apart as the feet or fists are on the body; else one to a picture |
| staff, sword, wand | the whole length, upright or at the angle of the fist |
| shield | face on |
| cape | spread out, wider than the body; the body hides the middle |
| pale or white things | a backdrop colour they do not contain, such as `#FF00FF` |

Say how many pictures that is and wait for a yes. If you have no image model, use web relay: give the person the two files to attach (the style picture and `doll/body.png`), the prompt, and the path to save the download to, such as `doll/hat.png`.

## When an item is cut wrong

The kit cuts each item off its backdrop by itself. It can go wrong: white paint goes missing. In an item, white walled in by dark lines is taken for a hole (a lens, a ring), so white eyes painted on a hat or a mask on a white backdrop can come out empty. Then cut that item yourself:

```bash
python3 $S/scripts/chibi.py cutout doll/hat.png -o doll/hat_cut
```

Look at `doll/hat_cut/preview.png` on light and dark. Run it again with `--keep X,Y` on missing paint or `--open X,Y` on a filled gap (pixels of the item picture):

```bash
python3 $S/scripts/chibi.py cutout doll/hat.png -o doll/hat_cut --keep 300,120 --open 400,380
```

`cutout` reads a picture as a figure: in an item cut this way a dark-rimmed lens can stay white (give it `--open X,Y`), and painted eyes stay, or come back with `--keep X,Y`.

Then point the item at the folder: `"file": "hat_cut"`. More fixes: [troubleshooting](troubleshooting.md).

## What check catches

```bash
python3 $S/scripts/chibi.py wardrobe check doll/wardrobe.json --clips idle,walk
```

It reads the file, dresses every outfit (and every item that is in no outfit) and lists what it finds. The exit code is 0 even with problems; add `--strict` to get 1. Without `--clips` it is quick. With it, every frame of every outfit is rendered.

| It says | Cause | Fix |
|---|---|---|
| `unknown key`, `needs "at"`, `no picture at`, `no item called`, `listed twice`, `"part" ... is not in the rig` | a mistake in the file | correct the file |
| `is completely hidden behind the body` | a behind item too small, or wholly inside the outline | larger `width`, move `at` |
| `hidden behind the body and what is worn in front` | the front items cover it | change the outfit or the size |
| `is completely covered by what comes after it` | a later item lies over all of it | change the order or the outfit |
| `floats free of the body` | wrong `at` or too small | move it; `"floats": true` if meant |
| `is mostly outside the body picture`, `lands far outside` | `at` is not in body pixels | read `at` off the `place` grid |
| `scale ... makes it ... px` | `scale` or `width` far too large | lower it |
| `nothing is painted` | an empty picture, or the cut took everything | look at the item's cut |
| `its "grip" circle does not touch the item` | wrong numbers | move the circle |
| `no body inside its "grip" circle` | the circle is not on a hand | move the circle |
| `reaches the edge of the canvas`, `nothing moves`, `the loop jumps` (with `--clips`) | a fault in one clip | smaller item, or add the missing rig part |
| note: `is in no outfit` | nothing wears it | add it, or ignore |
| note: `sticks out of the body picture` | a tall hat or a long staff | fine: the frames grow |
| note: `its picture is in N separate pieces` | the item was painted broken, or is a pair | a pair is fine; else paint it whole, the gap shows as soon as it moves |
| note: `its picture has a see-through hole` | paint is missing inside it, often cut out by the body it was painted on | a ring is fine; else paint it closed, the next body shows through |

It does not judge the look. It passes a hat over the eyes, old clothes showing past a shirt, an item on the wrong part and a wrong layer. Look at `place`, `matrix` and the animations.
