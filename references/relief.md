# 3D from one painting: relief

`relief` pushes the painting out into depth and writes a textured model and a viewer. The front is the painting. Nothing is painted anew.

`$S` is this skill's folder. `cut/hero` is the cut-out folder; a picture file works too.

```bash
python3 $S/scripts/chibi.py relief cut/hero -o relief --turntable
```

| It writes | What it is |
|---|---|
| `hero.glb` | the model: binary glTF 2.0 with one texture inside, unlit, 1 unit tall, standing on the origin, facing +Z |
| `hero.html` | a viewer in one file: open it in a browser, no server needed |
| `preview.png` | turned 30 degrees left, head-on, 30 degrees right |
| `hero_turntable.webp` | only with `--turntable`: the model swinging to each side |

The files take the name of the picture or folder. Without `-o` they go to `hero_relief/`.

## Options

| Option | Meaning |
|---|---|
| `--depth` | how far it stands out: 1 is normal, 0.6 flatter, 1.4 rounder |
| `--turntable [DEGREES]` | also a turning WebP, 35 degrees to each side or your number; `360` goes all the way round |
| `--rig` | a rig that is not beside the picture |
| `--bg` `--method` | as for `cutout`, when you give a picture file |

## Rig it first

The model takes its shape from the [rig](rigging.md):

- head and hat stand out more than the body; arms and feet come a little forward; tails, wings and capes sit back;
- an `item` becomes a thin flat card at the hand that holds it;
- two `eyes` and a `head` part let the kit leave the face off the back. Without them the back of the head shows a second face.

Without a rig file the kit guesses one, and says so.

Two keys on a part change its shape:

| Key | Meaning |
|---|---|
| `depth` | how round this part is: 1 is normal |
| `lift` | where it sits front to back, as a share of the height: 0 level with the body, `0.05` forward, `-0.05` back. For an item, where its card stands |

## Look at it

1. Open `preview.png`. Nothing should hang in the air, no slit should open beside a held thing, the face should not stretch much.
2. Open `hero.html` and drag.

## The viewer

- Drag to turn, 40 degrees to each side, and tilt a little. The arrow keys do the same. `0`, `Home` or a double click resets.
- It opens with a slow idle swing. Its buttons: Idle motion, Free spin (all the way round), Shadow, Reset view.
- A link can choose the view: `hero.html#yaw=30&pitch=5&idle=0&ui=0`. Add `&fit=picture` to frame it as the painting was.
- It needs WebGL.

## The model file

- It loads as glTF 2.0. It is unlit (`KHR_materials_unlit`), so it keeps the painting's colours whatever the lights do.
- It is a still model: no skeleton, no animation. The idle swing belongs to the viewer. For the clips, use `animate`.
- The texture is one sheet, at most 4096 px. Soft edges are a second, see-through material.

## Limits

- Exact only from the front. Convincing to about 30 degrees; at 40 the face starts to stretch.
- There is no back. With Free spin you see the painting mirrored, darker, with the face smoothed over.
- From the side it is a thin shape.
- Things that cross in the painting stay joined unless the rig separates them.
