# Keeping the look exactly the same

The one rule: **a finished painting is never repainted.** Every frame the kit renders is made from the painting's own pixels, moved, and the rest frame is the painting itself. That is what keeps the look.

## In practice

| The person has | Do | Never |
|---|---|---|
| a painting they like | cut it, rig it, animate it | send it back to an image model to "clean up", "upscale", "restyle" or "draw the frames" |
| a painting on a busy background | ask whether a new painting on a plain backdrop will do; say it will be a *new* picture; show it; wait for a yes | replace their picture without saying |
| only a description | paint it with their style picture attached | describe their style in words and hope |
| a pose that cannot move (arms against the body, a thing across the face) | say which motion will look wrong; offer a new painting in a better pose | force it and hand over a torn animation |

An image model draws a face, a buckle or a fold a little differently every time, so frames drawn one by one boil and drift. Pixels that are only moved cannot.

## Painting something new in the same style

1. **Attach their picture as Image 1** and call it the style master. Words such as "3D chibi" cover a hundred looks. The picture pins down one.
2. Ask for a picture that can be cut and rigged (the [prompts](prompts.md) are written for this):
   - the whole figure inside the frame, with a margin on every side;
   - a flat, even backdrop with nothing on it: pure white, or a colour the character does not wear;
   - at most a soft contact shadow under the feet;
   - arms a little away from the body, so the backdrop shows between them;
   - eyes open and easy to see; held things not covering the face or crossing the legs;
   - 1024 px or more on the long side.
3. Put the new picture beside their picture and compare before using it: head-to-body ratio, surface finish, outline or none, light direction, colour warmth. If it drifted, paint it again. Do not repair it by repainting parts.

## Checking that nothing changed

`$S` is this skill's folder.

```bash
python3 $S/scripts/chibi.py check hero.png --clips idle,walk
```

`check` compares the rest frame with the cut-out, and the cut-out with the original picture. It writes `check/cutout.png`, the cut-out on light and on dark. Then watch the animation: numbers do not judge a face.

## What cannot stay the same

- **Turning round.** One painting shows one side. The 3D model (`relief`) is exact from the front and holds up for a small turn; its back is not a real one. For a back view, paint a back view.
- **Behind a held thing.** When a sword swings off a tunic, the kit fills the paint it covered from the paint around it. Nobody ever saw that paint. Small swings keep it small.
- **Pale edges on a white backdrop.** White hair on white is partly a guess. Look at the cut-out on dark and correct it with `--keep` and `--open` ([troubleshooting](troubleshooting.md)).
- **What the kit draws itself.** A closing eye gets a lid in the colour of the skin around it, with a lash line. Glows, stars, Z and `!` marks are drawn by code; `--no-glow` and `--no-particles` switch them off.
