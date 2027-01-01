# Project memory

For working **on** this repository. To use a skill, read its `SKILL.md` instead.

## What this is

Four agent skills that make painted 3D chibi art move without repainting it. The kit is `kit/puppet/`, in Python with numpy, scipy and Pillow only. A public fork of nb3-pixel-craft by Cayden Tan, turned from pixel art into painted art by Trung Nguyen.

## State at 1.0.0-dev (2027-01-01)

- Development is on the branch `claude/exciting-mccarthy-xw9igj`. Until it is merged, `main` holds the old pixel-art skills.
- The version is `__version__` in `kit/puppet/__init__.py`. Changes are listed in `CHANGELOG.md`.
- `.claude-plugin/plugin.json` has no `version` on purpose: with one, people who installed the plugin get no later commits until it changes. Add it at the first release.

## Commands

```bash
python3 -m pip install -r requirements.txt
```

```bash
python3 -m unittest discover -s tests
```

About 4 minutes, no network, no key. The MP4 errors about `missing/a.mp4` come from a test that expects them.

```bash
python3 tools/sync_kit.py
```

Run it after changing anything it copies (see `SHARED` and `SKILLS` in the script) and before the tests, then commit the copies too.

```bash
claude plugin validate .
```

It passes with warnings. The ones about a missing `version` and about this file not being loaded for plugin users are intended.

## Layout

- The originals of the shared files are in the root. `skills/*/` hold copies made by `tools/sync_kit.py`: edit the original, never the copy. Each skill's own `SKILL.md` and other references are edited in place.
- New files for a skill's `kit/`, `scripts/` or `samples/` go in the root (samples also into `SKILLS` in the script): in those three folders it deletes any file that has no original.
- `tests/test_skills.py` holds the house rules: links and paths in the guides exist, and the copies are identical.
- `docs/TECHNICAL.md` explains how the kit works.

## Rules from the owner

- Improve the tools and the skills. Test pictures are only test inputs: never repair one by hand.
- The owner's test pictures, video and scenes are private. Never commit them, crops of them or renders of them. Tests use figures drawn in code.
- Run at most one helper agent at a time.
- At rest a figure must look exactly like its painting.
- The big-head sample dolls were removed on purpose. Do not bring them back.
- Keep the credit to Cayden Tan and the original copyright line in `LICENSE`.
- Open no pull request unless asked.

## Before you change things

- `rig --held` is off by default because it guesses from outline and paint. `kit/puppet/held.py` is mostly thresholds: try a change on many shapes (see `HeldThings` in `tests/test_puppet.py`), and check that `rig` without the flag gives the same rig and frames as before.
- Lifting an arm box that runs through a weapon breaks the weapon. `Puppet.torn_arms` holds such an arm still only when a piece would come loose; a weapon that also touches the head or clothes slips through, so watch `attack` and `wave`.
- Highlights on metal look like eyes. Only plain dark eyes are kept to the face (found by its skin colour); the searches for glowing and catch-lit eyes cover the whole head band, so try changes to them on metal.
- Frames are cropped to what they paint: line a frame up with the painting by its anchor before comparing them.
- To take steady screenshots of a scene page, stop its clock first (Playwright's `page.clock`).

## Open work

- The automatic rig: `wave` and `attack` can tear a long robe where an arm rests against it. `"cut": false` on the arm avoids the tear but shrinks the movement; the guess should handle this by itself.
- A weapon that touches the head or clothes can break in `attack` or `wave` (`Puppet._tears` only sees loose pieces).
- `rig --held`: arms with no bare skin are not traced, and two-handed or partly hidden things can be guessed wrong. The last round of fixes had no independent test. The armpit of a raised arm is rough when zoomed in, and faint marks can stay on the floor under a traced thing.
- Two glints on dark armour can be taken for eyes.
- `rig` and `overlay` do not print the wrong `--bg` warning.
- Painting new art has not been tried with a real image model (NB3).
- The dress-up skill has no ready-made example.
- Merge into `main`: the README's `git clone` gets the old skills until then.
- There is no git tag yet: `v1.0.0-dev` has to be made on GitHub or from a local clone (the cloud session that set the version could not push tags).
- `claude plugin validate .` advises a one-line `/plugin install` command in the README.
