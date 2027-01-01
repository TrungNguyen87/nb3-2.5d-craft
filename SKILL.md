---
name: nb3-chibi-character-craft
description: >-
  Make a painted 3D chibi character or creature move without changing how it looks, or turn it into a
  2.5D / 3D figure. Cuts one still painting off its backdrop, rigs it like a paper puppet and animates it
  (idle, walk, run, hop, wave, attack, cast, sleep; blinks, glows, flames), exports WebP, GIF, MP4 or game sprite
  sheets, or inflates it into a GLB model with a web viewer. New characters are painted with Nano Banana 3
  (NB3). Also the entry to three sister skills in skills/: walkable 2.5D scenes, props and paper-doll
  outfits. 让Q版手办立绘动起来、静态图变动画、角色走路待机挥手、做2.5D和3D手办、场景、道具、换装纸娃娃。
license: MIT for code and text, CC0 1.0 for the sample art (see LICENSE)
compatibility: Python 3.9+ with numpy, scipy and Pillow (requirements.txt); ffmpeg only for MP4. New art needs Nano Banana 3, called by the agent or used in the web. Pictures that already exist need no image model.
---

# 3D Chibi Character Craft (`nb3-chibi-character-craft`)

**One painting in. The same painting out, moving.** The kit cuts the painting off its backdrop, rigs it like a paper puppet and bends the painting's own pixels. Nothing is repainted: the rest frame is the painting. For 3D, the same painting is pushed out into depth.

## Which skill?

This folder holds four skills. Look here first, open the one that fits and work by its rules.

| The person wants | Use |
|---|---|
| a character or creature to move · 角色、宠物动起来 | **this file** |
| that character as a 3D figure: turn it a little, a model file, a web viewer · 3D手办 | **this file**, [3D from one painting](#3d-from-one-painting) |
| a place to walk through, or a still background that comes alive · 2.5D场景、背景动起来 | [`skills/nb3-chibi-scene-craft/SKILL.md`](skills/nb3-chibi-scene-craft/SKILL.md) |
| props cut from a painted sheet, that move · 道具、抠图 | [`skills/nb3-chibi-prop-craft/SKILL.md`](skills/nb3-chibi-prop-craft/SKILL.md) |
| outfits on one body: hats, capes, weapons · 换装、纸娃娃 | [`skills/nb3-chibi-paperdoll-craft/SKILL.md`](skills/nb3-chibi-paperdoll-craft/SKILL.md) |

Every sister folder is complete by itself and may be copied alone.

## Rules before anything

1. **Never repaint a painting that exists.** No clean-up, upscale or restyle by an image model, and no frames drawn by one. The kit moves the pixels that are there. Why: [style lock](references/style-lock.md).
2. **An image model paints new art only.** Call Nano Banana 3 yourself if you can. If you cannot, use web relay: print the prompt, the files to attach and the path where the person saves the download.
3. **Say how many pictures you want and wait for a yes** before spending image credits. Cutting, rigging, animating and 3D cost nothing and need no image model.
4. **Work in the person's project**, for example in `chibi/<name>/`. Copy their picture there. Never write their files into this skill's folder.
5. **Look at every picture yourself** before going on: the cut-out, the overlay, the frames. `check` counts pixels. It cannot see a pivot on the wrong joint.

## Set up

`$S` is this skill's folder. Set it, or write the real path where a command has `$S`. Run the commands from the work folder; that is where they write.

```bash
S=/path/to/nb3-chibi-character-craft
```

```bash
python3 -m pip install -r $S/requirements.txt
```

## Try the sample (no image model, no cost)

```bash
python3 $S/scripts/chibi.py animate $S/samples/chibi/robot.png --clips idle,walk -o sample_anim
```

Watch `sample_anim/idle.webp` and `sample_anim/walk.webp`.

## Which way?

| They have | Do |
|---|---|
| a painting on a flat backdrop (white or one colour) | all six steps below |
| a transparent PNG | the same. It has no floor shadow: add `--shadow soft` when you animate |
| a painting with scenery behind the character | ask first. A version on a plain backdrop is a *new* picture: [style lock](references/style-lock.md) |
| only an idea, or a picture whose style they want | paint it with [prompt 1](references/prompts.md#1-a-new-character-in-their-style), show it, then the six steps |

A painting animates well when the whole figure is inside the frame with a margin, the arms stand a little off the body, the eyes are open, the backdrop is flat and it is 1024 px or more. A side or three-quarter view walks with a stride. A front or back view waddles.

## Make it move

`hero.png` below stands for their picture, `hero` for its name.

### 1. Cut it out

```bash
python3 $S/scripts/chibi.py cutout hero.png -o cut/hero
```

**Look at `cut/hero/preview.png`**: the cut-out on light and on dark. Go on only when nothing is missing and no backdrop is left between arms, straps or legs. Pale paint on a pale backdrop, white hair on white, is the usual trouble. To correct the cut, name pixels of the picture and cut again:

```bash
python3 $S/scripts/chibi.py cutout hero.png -o cut/hero --open 512,300 --keep 640,180
```

`--open` removes a patch of backdrop that was taken for paint. `--keep` gives back the pale area round a point, up to its outline. Use either as often as needed. The cut lists backdrop colour it left inside the figure: on white it writes `patches.png`, to judge by eye which are gaps (a highlight or an eye white looks the same to it); on magenta or green it prints the `--open` options. A `"warning"` that the border is not a plain backdrop means stop: see [troubleshooting](references/troubleshooting.md).

Every command below takes the folder `cut/hero`, so your corrections stay in.

### 2. Rig it

The rig is a small JSON file: the parts, where each turns, the eyes and what glows. Say which way the character looks: `--view` is `front`, `three_quarter`, `side` or `back`, and `--facing` is `camera`, `right`, `left` or `away`.

```bash
python3 $S/scripts/chibi.py rig cut/hero --view three_quarter --facing right
```

It writes `cut/hero/rig.json` and `cut/hero/rig_overlay.png`.

**Look at the overlay. Expect to fix it.** The rig is a first guess from the outline and the eyes. The head, the feet and big glossy eyes usually come out right. The arms are plain boxes; one that runs through a weapon stays still, with a note. **If one hand holds a weapon or a staff clear of the body, add `--held` to `rig`** (and `--force` if you have run it already): it traces the arm with the thing, so the two swing as one (`holds`), and keeps an empty arm beside it still until you trace that too. It is a guess, so check the outline on the overlay. Small eyes are missed, highlights are marked as glows, and `--held` does not find things held close, in both hands or in gloves. Correct `cut/hero/rig.json` with [rigging](references/rigging.md) beside you (read it before your first rig), then draw it again:

```bash
python3 $S/scripts/chibi.py overlay cut/hero
```

Go on when each outline holds its own part, each pivot sits on its joint, one oval covers each eye and each glow circle is on a light.

A finished rig to compare with:

```bash
python3 $S/scripts/chibi.py overlay $S/samples/chibi/robot.png --rig $S/samples/chibi/robot.rig.json -o example_overlay.png
```

### 3. Animate

Start with `idle` and `walk`. Add what they asked for. All clips and options: [motion](references/motion.md).

```bash
python3 $S/scripts/chibi.py animate cut/hero --clips idle,walk -o anim
```

Each clip is written as a WebP and as a sprite sheet (`.png` with `.json`). Allow about a second a frame for a 1024 px painting.

### 4. Check

```bash
python3 $S/scripts/chibi.py check cut/hero --clips idle,walk
```

Fix what each `problem:` line names, or say why it is fine (something without eyes). `0 problem(s)` does not mean the rig is right.

### 5. Watch

Play each `anim/*.webp`. If you can only see still pictures, open the sheet `anim/idle.png`: every frame side by side. Look for:

- a hole or a smear where a held thing was
- a hand that leaves its weapon, a weapon that breaks in two
- a face or a blade that ripples
- eyes that never shut
- a wave that hardly shows
- an arm that drags the clothes with it

Each has a fix in [troubleshooting](references/troubleshooting.md). Fix the rig and animate again.

### 6. Deliver

| For | Give |
|---|---|
| a chat or a web page | `anim/<clip>.webp`, on the painting's backdrop. `--background none` makes it see-through, `--scale 0.5` much smaller |
| a video | `--format mp4` (needs ffmpeg) |
| a game | `anim/<clip>.png` and `anim/<clip>.json` |
| later changes | keep the work folder: their picture and `cut/hero/` with the rig |

Tell them what one painting cannot do: it does not turn round, and the paint behind a held thing that moves is filled in from around it.

## 3D from one painting

```bash
python3 $S/scripts/chibi.py relief cut/hero -o relief
```

It writes `relief/hero.glb` (the model), `relief/hero.html` (open it and drag; one file, no server) and `relief/preview.png`. **Look at `preview.png`**: turned left, head-on, turned right. Correct the rig first, the eyes and the head above all. Options, controls and limits: [relief](references/relief.md).

**Say this to them:** from the front it is their painting. Turned, it shows depth, but one picture has no real back or sides: it holds up to about 30 degrees, and the viewer stops at 40. The model does not play the animations.

## References

| File | What is in it |
|---|---|
| [style-lock](references/style-lock.md) | keeping the look, what never to do, painting new art |
| [prompts](references/prompts.md) | Nano Banana 3 prompts: new character, other views, props, paper doll, scene layers |
| [rigging](references/rigging.md) | the rig file, every field, judgment calls |
| [motion](references/motion.md) | clips, export options, game engines |
| [relief](references/relief.md) | the 3D model and its viewer |
| [troubleshooting](references/troubleshooting.md) | what you see, what to do |

`python3 $S/scripts/chibi.py -h` lists every command; `python3 $S/scripts/chibi.py clips` lists the animations.
