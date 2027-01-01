# Changelog

Changes to this version of the skills, newest first. It started from [nb3-pixel-craft](https://github.com/cayden970207/nb3-pixel-craft) by Cayden Tan.

## 1.0.0-dev (2027-01-01)

The first development version of the painted 3D chibi skills. It is not released yet: it lives on a development branch, and `main` still holds the pixel-art skills.

### Added

- **A puppet kit** (`kit/puppet/`) that makes a finished painting move without repainting it: it cuts the picture off its backdrop, bends the picture's own pixels as a small JSON rig says, and adds blinking, glows, flames and floor shadows. The frame at rest is the painting.
- **Clips:** idle, walk, run, hop, jump, wave, attack, cast, cheer, bow, surprised, sleep, float, sway, pulse, bounce and spin. Export to WebP, GIF, APNG, MP4, frames and sprite sheets.
- **3D:** a painting becomes a textured model (GLB) with a drag-to-turn web viewer.
- **Scenes:** living backgrounds (water, leaves, lanterns, flames, clouds, mills, weather), characters and walkers inside a picture, and a walkable 2.5D side-view page.
- **Props:** a painted sheet cut into separate props, with icons, loops and depth.
- **Paper doll:** items painted one by one, placed on one body and moved by the same clips.
- **`rig --held`** (off by default): traces a thing held in one hand together with its arm, so that they swing as one.
- **Checks:** `check` for faults a viewer would notice, `overlay` to see the rig on the picture, and hints for backdrop colour left inside a cut-out.
- **Tests** for the kit and the house rules of the repository.

### Changed

- The four skills work from painted art instead of drawing pixel art. They are renamed `nb3-chibi-character-craft`, `nb3-chibi-scene-craft`, `nb3-chibi-prop-craft` and `nb3-chibi-paperdoll-craft`. Remove installed `nb3-pixel-*` copies and copy the new folders.
- This version is by Trung Nguyen, with credit to Cayden Tan. The original copyright line stays in `LICENSE`.

### Removed

- The pixel-art mannequins, starters, tools and sample art. The original project keeps them.
- With them go things the pixel skills offered: walk sheets in 8 or 4 directions, everyday actions such as drinking tea, eating or chatting, sitting on furniture, the four-legged pet templates, and isometric places for morning, sunset and night.
- The two big-head sample dolls, with their hats and items. The bunny is now the sample town's player and Bolt the robot its neighbour. The dress-up skill has no ready-made wardrobe.

### Fixed during development

- **Cut-outs:** holes in floor shadows, trapped gaps, lost pale rims and highlights, and magenta, green and blue backdrops. `cutout` and `animate` now say when `--bg` is wrong.
- **Rig guess:** big heads, glossy eyes and real hats are found, and glints on bright armour are no longer taken for eyes.
- **Arms and feet:** clean shoulders, no hairlines where a held item is cut off, no gap under a moving foot, and an arm whose removal would leave a piece loose stays still, with a note.
- **Effects:** glows keep their colour, a loosely traced flame no longer flickers as a box, and a shut eye looks like an eyelid.
- **Video:** a looping clip in an MP4 lasts long enough to watch.

### Known issues

- With the automatic rig, `wave` and `attack` can tear a patch out of a long robe where an arm rests against it. `"cut": false` on that arm stops the tear, but the arm then moves much less.
- A weapon that also touches the head or the clothes can still break in `attack` or `wave`, with no note.
- `rig --held` does not trace an arm that shows no bare skin, or one that is the same width all the way (a ribbon, a bare pole). It is meant to skip things held in both hands or partly hidden behind the head or body, but it can guess wrong: check the overlay. With one thing traced, the other arm is kept still (`"swing": 0`), so `wave` lifts the thing instead. Zoomed in, a raised traced arm can look rough at the armpit.
- Two matching glints on dark armour can still be taken for eyes.
- `rig` and `overlay` do not warn about a wrong `--bg`.
- A painting has one view. The 3D model is convincing to about 30 degrees, and paint that was hidden is filled in from around it.
- Painting new art has not been tried with a real image model.
