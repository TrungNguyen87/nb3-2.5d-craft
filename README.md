<p align="center"><img src="./docs/home/scene.webp" width="100%" alt="A painted bunny with a bunch of flowers walks along a plank walkway, past a cottage and a pink tree, to greet a little brass robot, and back again. Sky, hills and town slide at different speeds"></p>

<h1 align="center">Make a still chibi painting move.</h1>

<p align="center">Skills for AI agents. Take a painted 3D-chibi picture and make it walk, give it depth, walk it through a 2.5D town, dress it and surround it with props. The painting itself is never repainted.</p>

<p align="center"><a href="#start-in-three-steps"><b>Start in three steps</b></a> &nbsp;·&nbsp; <a href="#what-it-makes">What it makes</a> &nbsp;·&nbsp; <a href="#try-it-on-the-sample-art">Try it</a> &nbsp;·&nbsp; <a href="#how-the-look-stays-the-same-and-where-it-stops">The look and its limits</a> &nbsp;·&nbsp; <a href="#for-ai-agents">For AI agents</a> &nbsp;·&nbsp; <a href="./README.zh.md">中文</a></p>

---

## What it makes

| You want | Skill |
|---|---|
| a character or creature that moves, or a 3D figure of it | [`nb3-chibi-character-craft`](./SKILL.md) |
| a place to walk through, or a background that moves | [`nb3-chibi-scene-craft`](./skills/nb3-chibi-scene-craft/SKILL.md) |
| props cut from one painted sheet, that move | [`nb3-chibi-prop-craft`](./skills/nb3-chibi-prop-craft/SKILL.md) |
| outfits on one body: hats, capes, staffs, shields | [`nb3-chibi-paperdoll-craft`](./skills/nb3-chibi-paperdoll-craft/SKILL.md) |

Every picture on this page was made from the [sample art](./samples) in this repository.

## 1. Characters

<p align="center"><img src="./docs/home/character.webp" width="100%" alt="Four panels: the still painting of a small brass robot, then the same painting walking, jumping and casting in a burst of stars"></p>

<p align="center">Left, the painting. Then the same painting walking, jumping and casting.</p>

One picture on a flat backdrop is enough. The kit cuts it out, rigs it like a paper puppet and moves its own pixels.

| | |
|---|---|
| **Moves** | idle, walk, run, hop, jump, wave, attack, cast, cheer, bow, surprised, sleep, float, sway, pulse, bounce, spin |
| **Comes alive** | blinks, glowing lights, flickering flames, sparkles, Z and ! marks |
| **You get** | WebP, GIF, APNG or MP4 to watch; a sprite sheet with a JSON file for a game; single frames |
| **Walking** | a stride when the painting looks to the side, a waddle when it looks at you |

The rig is a small text file: the parts, where each one turns, the eyes, the lights. The kit guesses a first one. The agent corrects it on a picture you can look at.

→ [Character skill](./SKILL.md) · [rigging](./references/rigging.md) · [motion](./references/motion.md) · [troubleshooting](./references/troubleshooting.md)

## 2. 3D figures

<p align="center"><img src="./docs/home/turntable.webp" width="70%" alt="The two sample figures turning a little to each side: a bunny with flowers and a small brass robot"></p>

The same painting, pushed out into depth. You get a textured model (`.glb`) and one HTML page where you drag to turn it.

- From the front it is your painting.
- It holds for a small turn, about 30 degrees. The viewer stops at 40.
- One picture has no real back or sides. The model is still: it does not play the clips.

→ [3D from one painting](./references/relief.md)

## 3. Places

<p align="center"><img src="./docs/home/phones.webp" width="100%" alt="Three phone screens of the sample town: talking with a little robot neighbour, walking past the market stall, a postcard just caught by a cottage"></p>

Painted layers, from far to near (sky, hills, town, plank walkway, front leaves), become one web page.

| | |
|---|---|
| **Walk** | tap a plank, or hold an arrow on screen or on the keyboard |
| **Look** | drag the sky; a Center view button brings you back |
| **Meet** | neighbours with their own lines, a postcard that flies about, a name for each area |
| **Moves** | water, trees, flames, lamps, smoke, clouds, banners, windmills, falling petals |
| **Runs** | one `index.html` that opens from the file, in a wide window or on a phone screen |

A single still background can also be made to move and saved as a WebP, GIF or MP4.

→ [Scene skill](./skills/nb3-chibi-scene-craft/SKILL.md) · [every setting of a scene](./skills/nb3-chibi-scene-craft/references/scene.md) · [living pictures](./skills/nb3-chibi-scene-craft/references/living.md)

## 4. Props

<p align="center"><img src="./docs/home/props.webp" width="100%" alt="A potion floats, a lantern glows, a mushroom and a treasure chest bounce, a potted plant and the bird on a signpost sway"></p>

Paint many objects on one sheet. The kit cuts each one out with its soft shadow, notes the point where it stands, and loops it: bounce, float, sway, spin or pulse. One prop can also become a 3D model.

The glow, the swinging leaves and the bird above take a few lines of rig file each. Bounce and float need none.

→ [Prop skill](./skills/nb3-chibi-prop-craft/SKILL.md) · [sheets and rig files](./skills/nb3-chibi-prop-craft/references/sheets.md)

## 5. Paper doll

One body painting. Hats, capes, staffs, shields and clothes are painted one by one and placed with a few numbers. Every outfit gets the same clips. With nothing on, you see the body painting.

→ [Paper doll skill](./skills/nb3-chibi-paperdoll-craft/SKILL.md) · [the wardrobe file](./skills/nb3-chibi-paperdoll-craft/references/wardrobe.md)

## Start in three steps

**1. Install it.** In Claude Code, add this repository as a plugin marketplace:

```text
/plugin marketplace add TrungNguyen87/nb3-2.5d-craft
```

Then type `/plugin` and pick from the list. `nb3-chibi-character-craft` brings all four skills. Each of the other three brings only itself.

Or copy folders. This works for any agent that reads `SKILL.md` folders: use its skills folder in place of `~/.claude/skills`.

All four at once:

```bash
git clone https://github.com/TrungNguyen87/nb3-2.5d-craft ~/.claude/skills/nb3-chibi-character-craft
```

```bash
cp -r ~/.claude/skills/nb3-chibi-character-craft/skills/nb3-chibi-* ~/.claude/skills/
```

The first command gives you the character skill, with the other three inside it. The second lists each of them as a skill of its own.

Only one: clone anywhere and copy its folder. Every folder in `skills/` is complete by itself.

```bash
git clone https://github.com/TrungNguyen87/nb3-2.5d-craft
```

```bash
mkdir -p ~/.claude/skills
```

```bash
cp -r nb3-2.5d-craft/skills/nb3-chibi-scene-craft ~/.claude/skills/
```

**2. Say what you want.** Attach your picture and say, for example:

> Use nb3-chibi-character-craft. Make this character idle, walk and wave.

If the character holds a weapon or a staff in one hand, say so: the agent can trace the thing with the arm (`rig --held`), so that it swings too. It is a guess, so the agent checks the outline first.

> Use nb3-chibi-scene-craft. Show me the sample town. Then make a seaside village in the style of this picture. Tell me first how many pictures you need.

> Use nb3-chibi-paperdoll-craft. Paint a plain body in the style of this picture, then a wizard hat and a staff for it.

**3. Look, correct, continue.** The agent shows you the cut-out, then the rig drawn on the picture, then the animation. Say what is wrong. It changes numbers, not paint.

**What you need:** an AI agent that can run programs on your computer. Python 3.9 or newer with numpy, scipy and Pillow. A web browser for the 3D viewer and the town. ffmpeg only for MP4. Nano Banana 3 (NB3) only when you want new art: the agent calls it, or you paint in the web and save the file where the agent says.

## Try it on the sample art

No image model, no cost. Run the commands from one folder; if you have the clone already, skip the first one. The results go to `try/`.

```bash
git clone https://github.com/TrungNguyen87/nb3-2.5d-craft
```

```bash
python3 -m pip install -r nb3-2.5d-craft/requirements.txt
```

Make the sample robot walk, then watch `try/robot/walk.webp`:

```bash
python3 nb3-2.5d-craft/scripts/chibi.py animate nb3-2.5d-craft/samples/chibi/robot.png --clips idle,walk -o try/robot
```

Make the 3D figure, then open `try/robot3d/robot.html` and drag:

```bash
python3 nb3-2.5d-craft/scripts/chibi.py relief nb3-2.5d-craft/samples/chibi/robot.png -o try/robot3d --turntable 30
```

Build the town, then open `try/lanternwick/index.html`:

```bash
python3 nb3-2.5d-craft/scripts/chibi.py scene build nb3-2.5d-craft/samples/scene/scene.json -o try/lanternwick
```

Cut the prop sheet, look at `try/props/preview.png`, then make the props move and watch `try/props/anim/`:

```bash
python3 nb3-2.5d-craft/scripts/chibi.py sheets cut nb3-2.5d-craft/samples/props/sheet.png -o try/props --names potion,lantern,mushroom,chest,plant,signpost
```

```bash
python3 nb3-2.5d-craft/scripts/chibi.py sheets animate try/props --clips bounce,float --format webp
```

## How the look stays the same, and where it stops

One rule: **a finished painting is never repainted.**

1. **Cut.** The painting is lifted off its backdrop. Its floor shadow is kept apart.
2. **Rig.** A small JSON file says which part is which, where it turns, where the eyes and lights are.
3. **Move.** Code bends and turns those parts. The figure in each frame is made of the painting's own pixels.
4. **Rest.** With no movement you get the painting back. The `check` command compares the two.

Measured on the two sample figures: at rest the figure equals the cut-out, pixel for pixel. Laid back on its backdrop and shadow, it gives the original file again: identical inside the figure and within 2 levels of 255 along its outline. A few hundred pixels of bare backdrop are off by up to 6 levels, and the soft floor shadow by up to 12. These are clean pictures on pure white, the easiest case.

Some things are not from the painting:

| | |
|---|---|
| **Drawn by code** | closed eyelids, glows, sparkles, Z and ! marks, falling petals |
| **Filled in** | paint that was hidden: behind a held thing that moves, or behind a lifted part of a background |

Where it stops:

| | |
|---|---|
| **One view** | A painting has no back. Walking the other way shows it mirrored, so a held thing changes hands. |
| **3D** | It is the painting with depth. It is right from the front and convincing only for a small turn. |
| **Walking** | A figure painted from the front waddles. It cannot stride. |
| **The rig** | The first guess is often wrong on painted figures: the whole head taken for a hat, no eyes, highlights taken for lights. It has to be corrected. |
| **Pale on pale** | White hair on a white backdrop may be cut wrong. Correct it with `--keep` and `--open`, or paint on a coloured backdrop. |
| **New art** | A picture that NB3 paints with yours as the style reference is a new picture, not yours again. It can drift. Compare before you use it. |
| **Games** | The town page is a walk, not a game: no jumping, no collisions, no saving. |

## What it costs

The kit is free and runs on your computer. Cutting, rigging, animating, 3D, scenes and outfits cost nothing. Only new pictures from NB3 cost money, on your own account. The agent says how many it wants and waits for your yes.

| To make | New pictures |
|---|---|
| your painting move | 0 |
| a new character | 1, and 1 more for each other view |
| a prop sheet | 1 |
| a paper doll | 1 body, and 1 for each item |
| a first walkable town | 8 or more: 5 layers, 2 characters, 1 postcard |

## For AI agents

**1. Choose the skill, and read its `SKILL.md` completely before you start.**

| The user wants | Read |
|---|---|
| a character to move, or a 3D figure of it | [`nb3-chibi-character-craft`](./SKILL.md) |
| a place to walk through, or a still picture that moves | [`nb3-chibi-scene-craft`](./skills/nb3-chibi-scene-craft/SKILL.md) |
| props from a painted sheet | [`nb3-chibi-prop-craft`](./skills/nb3-chibi-prop-craft/SKILL.md) |
| outfits and gear on one body | [`nb3-chibi-paperdoll-craft`](./skills/nb3-chibi-paperdoll-craft/SKILL.md) |

**2. Rules for all of them.**

- Never repaint a picture that exists.
- Use an image model for new art only. Say how many pictures you want and wait for a yes.
- Work in a folder of the user's project. Never write into the folder of the skill.
- Look at every cut-out, overlay and animation yourself. `check` counts pixels only.
- Say what you did not check.

## Authors and credit

This version, which animates painted 3D chibi art, is by **Trung Nguyen** ([TrungNguyen87](https://github.com/TrungNguyen87)).

It started from [nb3-pixel-craft](https://github.com/cayden970207/nb3-pixel-craft) by **Cayden Tan** ([cayden970207](https://github.com/cayden970207)): four skills that animate pixel art, under the MIT license. The idea of four skills that move a picture without repainting it, and the way they are put together, are Cayden's work. Thank you. For pixel art, use the original.

## Tests

```bash
python3 -m unittest discover -s tests
```

Run it from the repository root. It needs no image model, key, network or browser, and takes a minute or two.

Each folder in `skills/` carries its own copy of `kit/`, `scripts/` and the shared guides. Change the files in the root, then copy them across:

```bash
python3 tools/sync_kit.py
```

How the kit works, and how to add a clip or a skill: [technical notes](./docs/TECHNICAL.md).

## License

Code and documents are MIT. The sample art in `samples/` is CC0: use it freely. See [LICENSE](./LICENSE).
