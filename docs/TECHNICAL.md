# How the kit works

For people who change the code. To use the skills, start at the [front page](../README.md) ([中文](../README.zh.md)) or at [SKILL.md](../SKILL.md). Commands here are run from the repository root.

**The one idea:** a finished painting is never repainted. It is cut out, rigged like a paper puppet and bent in code, so the frame at rest is the painting. "3D" is the same painting inflated into a textured model.

## Folders

| Path | What is in it |
|---|---|
| `kit/puppet/` | the Python kit: one module per job, commands in `cli.py` |
| `kit/scene/` | `page.html` and `runtime.js`: the walkable page |
| `kit/viewer/` | `relief.html`: the 3D viewer |
| `scripts/chibi.py` | the launcher of every command |
| `samples/` | sample art; `samples/chibi/source/` renders it with Blender (`bpy`), which only that needs |
| `skills/` | three sister skills, each with its own copy of the kit |
| `tools/sync_kit.py` | makes those copies |
| `tests/` | `python3 -m unittest discover -s tests` |

The kit needs numpy, scipy and Pillow ([requirements](../requirements.txt)). ffmpeg only for MP4. Coordinates are picture pixels, y points down, angles are degrees clockwise.

## One painting, frame by frame

```text
picture -> matte -> figure + floor shadow + backdrop
                      |
              rig (JSON) -> puppet (warp + motion + effects) -> export
```

### Cut-out: `matte.py`

- **Three layers** come out: the figure with soft edges, the floor shadow, the backdrop. Figure over shadow over backdrop gives the picture again.
- **Backdrop:** a smooth surface fitted to the border, or the `--bg` colour. A border that is not plain gives a warning.
- **Two methods.** `drawn` for flat art with soft glows on one exact colour; `studio` for renders and shaded paintings. `auto` chooses, and prefers `studio` when `drawn` would lose pale paint.
- **Edges** (`studio`): sure paint and sure backdrop are seeded, and a random walker (a sparse linear solve) settles the pixels between. Gaps walled in by paint are opened again; eyes and teeth are not. Edge alpha is judged against the paint just inside, and the backdrop's colour is taken out.
- **By hand:** `--open x,y` removes a patch of backdrop, `--keep x,y` keeps paint.
- A transparent PNG is used as it is.

### Rig: `rig.py`

A JSON file beside the picture: `parts` (role, side, polygon, pivot, z, feather, parent), `eyes`, `glows`, `sparkles`, `fx`, plus `view`, `facing`, `anchor`, `height`. Roles: `body head hat arm item foot tail wing sway prop`. `rig` guesses one from the outline; `overlay` draws it on a numbered grid. The guess is a start, not an answer. Every field: [rigging](../references/rigging.md).

For `rig --held`, `held.py` looks for an arm that holds something: what a disc of 0.08 of the figure's height cannot reach into, when it joins the rest narrowly at shoulder height, is as thick there as a wrist, reaches further than an empty arm and is not one width all the way. It must also show bare skin, end in paint that is neither sleeve nor skin, and have no second hand (skin, or the paint of its own glove) on the body in line with it, nor paint that runs on into the body, nor a shaft or string that goes off behind the head, nor a bare hand elsewhere on its side (then it is a scarf or a braid). It is traced whole (`cut`, `holds`). An arm that shows only from halfway down is traced from the other arm's shoulder, mirrored across the figure. With one arm traced, the other keeps its box and is kept still (`swing` 0).

### Puppet: `puppet.py` and `warp.py`

- **One sheet bends.** A grid of small triangles lies over the figure. Each corner follows the parts around it, weighted by their soft-edged polygons. A frame moves the corners and fetches every pixel from the painting (cubic sampling, premultiplied alpha). Where the grid folds, the higher `z` wins.
- **Items are lifted off.** An `item` (or a part with `"cut": true`) gets its own layer, and the body behind it is filled from the colours around.
- **Held arms turn at the shoulder.** A cut arm with `holds` goes under the body's own paint about its pivot, over a shaded, soft-edged round of its own paint that shows only where turning opens a notch. The canvas grows to what the arm reaches, and the rim the cut-out left round it on the floor layer is dropped. The 3D model leaves such an arm on the body, rounded.
- **Guards:** a curl a polygon missed goes with the part it hangs from; an arm lying across the body swings less (`swing` overrides).

### Motion: `motion.py`

A clip is a function of `t` from 0 to 1 that fills a `Pose`: a turn, slide or stretch for each kind of part, the eyes, the glows, the lift off the ground and the particles. Distances are shares of the figure's height, so one clip fits any size. Loops end where they begin; one-shots start and end at rest; `rest` moves nothing. A part the rig does not have is skipped. All clips: [motion](../references/motion.md).

### Effects: `effects.py`

Blinks (painted eyes get a lid in the skin's colour, glowing eyes on a dark face squash), pulsing glows, drifting specks lifted off the painting, flames and lightning that bend only their own bright paint, the floor shadow (the painted one, or a soft oval), and the few things drawn by code: eyelids, stars, Z and `!`. None of them changes the painting at rest; the floor shadow only lies under it.

### Export: `export.py`

Sprite sheet with JSON (frame size, frame positions, fps, loop, anchor), WebP (lossless), APNG, GIF (one palette for all frames), MP4 (ffmpeg, on a background), single frames.

## Depth: `relief.py`

- **Front:** the painting, projected straight on and unlit.
- **Depth:** rounded domes inside the silhouette, shaped by the rig's roles, rising at most 1.5 px per px from the outline. Held things are thin cards at the hand. A part may set `depth` and `lift`.
- **Back:** the mirrored painting, darker, with the face smoothed over (the rig needs two eyes and a head).
- **Files:** a GLB (glTF 2.0, unlit, one texture, at most 4096 px), one HTML viewer with everything inside (turns 40 degrees each way), a preview, an optional turning WebP.

## Living pictures: `living.py`

A spec lists regions of one kind each: `water foliage flame glow smoke cloud cloth float spin particles`. Bending kinds move the paint inside a polygon with a soft rim. `float` and `spin` lift an object out, fill behind it and move it. Every movement runs whole cycles, so the loop closes. Details: [living pictures](../skills/nb3-chibi-scene-craft/references/living.md).

## Walkable page: `scene.py` and `kit/scene/`

`scene.json` lists layers with a parallax `depth`, the characters, area names, the postcard and particles. `build` renders each character's clips with the puppet, turns living layers into small frame patches, and puts everything as data URIs into one `index.html`. `runtime.js` draws it on a 2D canvas. No library, no server, nothing fetched. `preview` draws a still. Every setting: [scene](../skills/nb3-chibi-scene-craft/references/scene.md).

## Props: `sheets.py`

`cut` finds the objects on one sheet (small loose bits stay with their object), cuts each with `matte`, keeps its floor shadow apart and marks where it stands. `check` looks for props cut off at the edge, merged, too small or with a halo. `animate` moves a prop with a rig that may be only its size. Details: [sheets](../skills/nb3-chibi-prop-craft/references/sheets.md).

## Outfits: `wardrobe.py`

`wardrobe.json` places item paintings on one body painting. An item is only moved, scaled and turned. It either becomes part of the body sheet (`cloth` bends with what is under it, `solid` moves as one piece with the part it sits on) or gets its own layer and part (held things, things worn behind, or a `role` such as `sway` or `wing`). Details: [wardrobe](../skills/nb3-chibi-paperdoll-craft/references/wardrobe.md).

## What is guaranteed

The tests measure these on their own test pictures. Real art can do worse, so look.

| Guarantee | Checked by |
|---|---|
| The rest frame is the cut-out (within 2 of 255) | `tests/test_puppet.py`; `check` reports it on your picture |
| Figure and shadow over the backdrop rebuild the picture (within 6 of 255) | `tests/test_puppet.py`; `check` |
| A living picture changes nothing outside its regions, its loop closes, and frame 0 is the painting (particles aside) | `tests/test_living.py`; `living check` |
| The 3D model seen head-on is the painting | `tests/test_relief.py`; `relief` prints the difference |
| With nothing worn, the paper doll is the body painting | `tests/test_wardrobe.py` |
| The page asks for nothing outside itself | `tests/test_scene.py` |

## Limits

- **One painting has one view.** No back, no turning round. Walking the other way mirrors it.
- **Depth only turns a little:** convincing to about 30 degrees.
- **A walk seen from the front is a waddle.** A stride needs a side or three-quarter painting.
- **The automatic rig is a first guess** that must be corrected.
- **Pale on pale** (white hair on white) may be cut wrong. Use `--keep` and `--open`.
- **Hidden paint is invented:** behind a held thing or a lifted object the fill is a soft blend.

## Add a clip

1. In `kit/puppet/motion.py` write `def nod(pose, t):`. Use `pose.move(role, ...)`, `pose.arms(degrees)`, `pose.root.add(...)`, `pose.eyes`, `pose.glow`, `pose.lift`, `pose.particles` and the little curves at the top of the file. `bow` is a short one to copy.
2. Add it to `CLIPS`: `"nod": Clip(nod, frames, fps, loop, "what it does")`. Every command that takes `--clips` now knows it. The walkable page uses only the clips picked in `character()` in `scene.py`.
3. Render it and watch it: `python3 scripts/chibi.py animate samples/chibi/robot.png --clips nod -o try/nod`.
4. Add a row to `references/motion.md`, run `python3 tools/sync_kit.py`, then run the tests. The wardrobe tests run every clip and fail when a figure leaves the frame.

## Add a command

Write `kit/puppet/<name>.py` with `add_cli(subparsers)`, give each command `set_defaults(run=function)`, and add the name to `EXTRAS` in `cli.py`. Raise `ValueError` for a user's mistake: it is printed as one `error:` line.

## Add a skill

1. `skills/<name>/SKILL.md`: `name` is the folder's name, `description` 81 to 1024 characters, under 500 lines. Its own guides go in `references/`. Links and paths stay inside the folder.
2. Add a line in `SKILLS` in `tools/sync_kit.py` (the samples it uses), then run the script. It copies `kit/`, `scripts/`, `requirements.txt`, `LICENSE` and the shared guides (`style-lock`, `prompts`, `rigging`, `motion`, `troubleshooting`).
3. Add it to `.claude-plugin/marketplace.json`, to the table in the root `SKILL.md`, and link it in `README.md`.
4. Run the tests. `tests/test_skills.py` says what was forgotten.

Change shared files in the root only. The copies are overwritten.

## Tests

```bash
python3 -m unittest discover -s tests
```

No image model, key, network or browser. MP4 tests are skipped without ffmpeg, the page's syntax test without node.
