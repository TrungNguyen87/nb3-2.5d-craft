# When something looks wrong

Look first. `$S` is this skill's folder.

```bash
python3 $S/scripts/chibi.py cutout hero.png -o cut/hero
```

It writes `cut/hero/preview.png`: the cut-out on light and on dark.

## The cut-out

| You see | Why | Fix |
|---|---|---|
| a patch of backdrop left between an arm and the body, inside a strap or a lightning arc | the gap was taken for pale paint | `--open X,Y` with a point inside the patch; the cut lists them (`patches.png` on white, printed on magenta or green) |
| part of white hair, a white sleeve or a highlight is missing | pale paint on a pale backdrop | `--keep X,Y` on the missing paint. One point brings back the pale area round it, up to its outline; name another for a part beyond an inner line. In a grainy render a very faint outline gives back only a spot: name several, or ask for a new painting on a coloured backdrop |
| the bottom of a pale grey thing near the feet is shaved off | it was taken for floor shadow | `--keep X,Y` on it |
| a pale fringe on dark backgrounds | a soft edge against white | zoom in; if it matters, ask for a new painting on a colour the character does not wear |
| a `"warning"` that the border is not plain; scenery left in the cut-out | the kit cuts flat backdrops only | get the painting on a plain backdrop, or a transparent PNG |
| the wrong colour was taken for the backdrop | the picture reaches its own edges | `--bg "#ff00ff"` with the real colour |
| a `"warning"` that `--bg` is not the backdrop's colour, or does not match the border | the colour was read by eye, or typed as the pure one; image models rarely paint it exactly | cut again with the colour the warning names, or leave `--bg` out |
| flat line art with soft glows, or a render, is cut badly | the wrong method was guessed | `--method drawn` for line art, `--method studio` for renders |

Give these options to `cutout`, then hand the folder to the other commands:

```bash
python3 $S/scripts/chibi.py cutout hero.png -o cut/hero --open 512,300
```

```bash
python3 $S/scripts/chibi.py animate cut/hero --clips idle
```

The folder's rig is `cut/hero/rig.json`; cutting again keeps it. If you made the rig beside the picture, add `--rig hero.rig.json`. A `figure.png` that you touched up by hand is used as it is.

## Rig and motion

| You see | Why | Fix |
|---|---|---|
| eyes never shut | no eyes in the rig | add `eyes` ([rigging](rigging.md#the-fields)) |
| the face slides or tilts apart from the head | the face is inside the `hat` part | move the hat's edge up to the brim; give the head the face |
| armour, a boot or another hard part bends like rubber | it is bent along with the rest of the picture | give that part `"cut": true`: it moves as one piece |
| a hole or smear where a held thing was | it covered the body | trace it more tightly, or remove the `item` part so it bends with its arm. `check` names the place and writes `check/holes.png` |
| a weapon breaks in two, a hand leaves the hilt | two hands on one thing | remove the arm parts, or put arms and weapon in one part |
| a wave hardly shows | the rig gives the arm a small `swing` or `"cut": false`, or there is an `item` in each hand | take the key out, so the arm is lifted for the wave; take the `item` parts out and trace the things into the arms' outlines, with `"cut": true, "holds": true` |
| an empty arm never moves beside an arm with a weapon | its plain box was never tried on the paint, so `rig --held` keeps it still (`"swing": 0`) | draw its `polygon` round the sleeve and hand and take the `swing` out |
| a scarf, a braid or half a two-handed weapon swings as if it were an arm | `rig --held` took it for [an arm holding something](rigging.md#held-things) | take `cut` and `holds` off that part, draw its box round the arm, and take `"swing": 0` off the other arm |
| a smear where a waving or striking arm was | that arm lies far across the body, so much had to be made up | set `"cut": false` on it: it then bends with the sheet and goes less far |
| two shoulders, or a split ball joint, while the arm is up | the arm's `pivot` is off the middle of the joint | move the pivot to the middle of the shoulder |
| a swinging arm drags the belt or the coat | too much `swing` | lower it, or trace the arm more tightly |
| a fingertip or a tassel stays behind | it is outside every polygon | widen the polygon |
| a blade or a face ripples | an `fx` polygon covers more than the flame | shrink it; lower `strength` |
| a grey smudge around a glow | the glow spills onto a white backdrop | set that glow's `spill` to 0.1 |
| spell stars start in the wrong place | they start at the first glow in the list | put the right glow first |
| the character waddles in a side-scroller | `facing` is `camera` or `away` | set `"facing"` to `"right"` or `"left"` in the rig |
| "the figure reaches the edge of the canvas" | a part swings much too far: a pivot away from its joint, or a very large `swing` | correct the rig; `--scale` does not help |
| "was made for a ... picture" | the rig belongs to a picture of another size | use that picture, or make the rig again with `--force` |
