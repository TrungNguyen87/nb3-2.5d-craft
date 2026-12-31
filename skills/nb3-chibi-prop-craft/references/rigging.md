# Rigging: telling the kit what is what

A rig is a small JSON file: the parts, where each turns, where the eyes are and what glows. It lies beside the picture (`hero.png` → `hero.rig.json`) or inside a cut-out folder (`cut/hero/rig.json`). The automatic guess is a first draft. **Always look at the overlay and correct it.**

## The loop

`$S` is this skill's folder. `hero.png` can also be a cut-out folder.

```bash
python3 $S/scripts/chibi.py rig hero.png --view three_quarter --facing right
```

```bash
python3 $S/scripts/chibi.py overlay hero.png
```

```bash
python3 $S/scripts/chibi.py check hero.png --clips idle,walk,hop
```

1. `rig` guesses the parts, writes the JSON and draws it as a picture, the overlay. It will not replace a rig that exists unless you add `--force`.
2. Look at the overlay. Change numbers in the JSON. Draw it again with `overlay`.
3. When it looks right, run `check`, then watch an animation.

Each command prints the path of what it wrote.

## Reading the overlay

Coordinates are pixels of the original picture. The grid is numbered along the top and the left. Each part has a coloured outline, its name and a dot at its pivot. Eyes are cyan ovals, glows are magenta circles, effects are orange outlines and the black cross is the anchor.

"left" and "right" mean **as seen on screen**, not the character's own.

To read numbers in a small area, such as the eyes, zoom:

```bash
python3 $S/scripts/chibi.py overlay hero.png --crop 440,360,740,500
```

It writes `hero_overlay_crop.png` beside the rig.

What the guess often gets wrong:

- it finds no eyes when they are small, half shut or without a light in them: add two;
- its arms are plain boxes out from the shoulder: trace each round the sleeve and hand;
- its head takes in a shoulder plate or a high collar: trim it;
- it marks highlights as glows: delete them;
- it never finds held things, tails or capes: add them.

## The fields

```json
{
  "size": [1024, 1024],
  "view": "three_quarter",
  "facing": "right",
  "anchor": [512, 960],
  "height": 800,
  "parts": [
    {"name": "body", "role": "body", "pivot": [512, 880]},
    {"name": "head", "role": "head", "pivot": [512, 520], "polygon": [[300,160],[730,160],[730,520],[300,520]]},
    {"name": "arm_right", "role": "arm", "side": "right", "pivot": [620, 560], "polygon": [[600,540],[760,560],[750,700],[610,690]]},
    {"name": "lantern", "role": "item", "side": "right", "parent": "arm_right", "pivot": [720, 690], "polygon": [[690,670],[790,670],[800,830],[680,830]]},
    {"name": "foot_left", "role": "foot", "side": "left", "pivot": [460, 890], "polygon": [[400,890],[510,890],[510,970],[400,970]]}
  ],
  "eyes": [{"center": [450, 370], "radius": [34, 24]}, {"center": [590, 370], "radius": [34, 24]}],
  "glows": [{"center": [738, 760], "radius": 40, "color": "#ffd86a", "spill": 1.0}],
  "sparkles": "auto",
  "fx": [{"kind": "flame", "polygon": [[700,720],[780,720],[760,640]], "strength": 1.0, "anchor": "bottom"}]
}
```

| Field | What | If left out |
|---|---|---|
| `size` | the picture's width and height; must match it | required |
| `view` | `front`, `three_quarter`, `side`, `back` | `front` |
| `facing` | `camera`, `right`, `left`, `away`. `right` or `left` walks with a stride, the others waddle | follows `view` |
| `anchor` | the point on the floor between the feet | middle of the bottom edge |
| `height` | the figure's height in pixels; every movement is a share of it | the picture's height |
| `parts` | see [parts](#parts) | a `body` only |
| `eyes` | one oval per eye: `center` and `radius` [across, down] | nothing blinks |
| `glows` | lights that pulse: `center`, `radius`, `color` "#rrggbb", `spill` | none |
| `sparkles` | `"auto"`: small loose specks float and twinkle; `false`; or `[[x, y, radius], ...]` | `"auto"` |
| `fx` | flames, lightning, ripples: `kind`, `polygon`, `strength`, `anchor` | none |

`rig` fills in `size`, `anchor` and `height` from the cut-out.

## Parts

Every part has a `name` and a `pivot`. All but the body need a `polygon` of three or more points.

| Role | Use it for | It |
|---|---|---|
| `body` | the trunk: whatever no other part claims | breathes, leans |
| `head` | face and hair | nods, tilts |
| `hat` | hat, hood, big cap | follows the head and lags a little |
| `arm` | an arm with its hand; give `side` | swings, waves, lifts |
| `item` | a held thing, cut onto its own layer; `parent` is the arm | turns with the hand |
| `foot` | a boot or leg end; give `side` | steps |
| `tail`, `wing`, `sway` | tails, wings, capes, ribbons, beards, leaves | lag and flutter |
| `prop` | a thing with no body | bounces, spins, floats |

Keys you can add to a part:

| Key | What |
|---|---|
| `side` | `left` or `right` as seen on screen |
| `parent` | the part it hangs from. Left out: an item hangs from the arm on its side, a hat from the head, feet and props from nothing (`"root"`), the rest from the body |
| `z` | what is in front. Left out: foot -2, tail and wing -1, body and prop 0, sway 1, head 2, hat 3, arm 4, item 5. An item below 0 is behind the body |
| `feather` | how soft the part's edge is, as a share of the height |
| `swing` | arms only: how much of a clip's arm movement this arm takes, 1 being all of it. Left out, an arm that stands clear gets 1 and an arm lying across the body less (down to 0.3), so that it does not drag the body; `wave` and `attack` then lift it off the sheet instead |
| `cut` | `true` lifts the part onto its own layer. In front of the body, what it covered is filled in. A foot behind the body gets a little made-up paint under the body instead, so that it can move without a gap. Items are cut already |
| `phase` | feet: when in the step it lifts, 0 to 1; for more than two feet |
| `depth`, `lift` | for the 3D model: how round the part is (1 is normal) and how far forward (positive) or back, as a share of the height |

## Judgment calls that decide the result

- **Item, or part of the arm?** Make it an `item` only when it is thin and clear of the body: a staff, a wand, a lantern on a chain. A two-handed sword, a gauntlet, a shield or a bag against the body is not its own part: put it in the arm's polygon or leave it to the body. Cutting it leaves a hole, and `check` says so.
- **Trace items tightly.** A loose polygon drags a strip of robe along.
- **Polygons may reach into the backdrop**, not into another part.
- **Pivots** go on the joint: the neck, the shoulder, the gripping hand, the top of the boot.
- **Eyes:** the oval covers the whole eye, whites and lashes, not the eyebrow. Without eyes the character cannot blink.
- **Glows:** `spill` 1 lets light into the air (lantern, flame); 0 keeps it on the paint (a rune on steel). On a white backdrop use 0 to 0.2, or the glow reads as a smudge. `cast` throws its stars from the **first** glow in the list.
- **Effects (`fx`):** the polygon goes round the effect only. `flame` and `lightning` move only bright, strong colour inside it (grey and dark paint, such as a blade or a bar, is held still); `ripple` moves everything inside. `anchor` is the side that holds still: `bottom` for flames, `top` for drips (`ripple`), `none` for crackle.

## Two hands and unusual bodies

- Both hands on one weapon: no arm parts at all, or both arms and the weapon in one `sway` part. Arms that move apart break the weapon in two.
- An arm whose outline runs through a blade, a sleeve or a flame cannot move without breaking it, so every arm is held still and `animate` prints a `note:` naming it. To get the motion back, draw the outline round all the arm holds (or add the weapon as an `item` of that arm). `"cut": true` on the arm moves it as drawn.
- A long robe with no feet showing: leave the feet out; the body bobs.
- Blobs and floating things: `body` plus `sway`, `tail` or `wing`; use `float`, `bounce` and `sway`.
