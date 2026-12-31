# Prompts for Nano Banana 3

Only for **new** art. A painting that already exists is used as it is ([style lock](style-lock.md)).

## Before ordering pictures

1. Say how many pictures you want to order and that they cost credits. Wait for a yes.
2. Order one, look at it beside the style picture, then order the rest.
3. **If you can call an image model:** pass the files as images and the text as the prompt. **If you cannot (web relay):** give the person the full paths of the files to attach, the filled prompt to paste and the path to save the download to. Wait for the file.

`Image 1` is always the **style master**: the person's own reference picture. Fill the `<…>` slots.

## 1. A new character in their style

Aspect 1:1, 2K.

```text
Image 1 is the STYLE MASTER. Paint a NEW character in exactly the same art style: the same
rendering technique, proportions (head-to-body ratio), sculpting, surface finish, linework,
level of detail, colour treatment and studio lighting. Change only who the character is.

Character: <who, hair, outfit, three or four main colours, one held item or none>.
View: <front | three-quarter facing right | side facing right | back>.

Pose for animation: full body, standing, centred, with a clear margin on all four sides;
feet visible on the ground; arms slightly away from the body so the background shows between
arm and torso; eyes open and clearly visible; the held item beside the body, not covering
the face and not crossing the legs.

Background: perfectly flat, even <pure white #FFFFFF | colour the character does not wear>,
with only a soft contact shadow under the feet. No scenery, no floor line, no frame,
no text, no watermark, no other objects.
```

Use a coloured backdrop when the character has large white parts (white hair, white armour).

## 2. Another view of the same character

Aspect 1:1, 2K. `Image 1` is the approved character.

```text
Image 1 is the STYLE MASTER and the character sheet. Show this exact same character, same
face, hair, outfit, colours, materials, proportions and art style, seen from <front |
three-quarter facing right | side facing right | back>. Same pose, same size in the frame,
same studio lighting, same flat background. Change nothing but the viewing angle.
```

A side or three-quarter view gives a real stride. A front view waddles.

## 3. A prop sheet

Aspect 3:2 or 4:3, 2K.

```text
Image 1 is the STYLE MASTER. In exactly the same art style, lighting and surface finish,
paint <number> separate game props: <list, in reading order>. Arrange them in <rows> x
<columns> with wide empty gaps: no prop may touch or overlap another or the frame. Each
stands upright on its own small soft contact shadow. Flames and glowing parts keep crisp
edges, with no halo on the background. Perfectly flat <pure white #FFFFFF | magenta #FF00FF |
green #00FF00> background. No text, no labels, no people.
```

Use magenta when a prop is white, pale or silver, and green when one is that pale and another pink or purple. A small pet listed as a prop is fine.

## 4. Paper doll: one body, many items

First the body (prompt 1) in plain, close-fitting clothes with bare head and empty hands.
Then each item on its own, with `Image 2` = the approved body.

```text
Image 1 is the STYLE MASTER. Image 2 is the body that will wear the item. Paint ONLY
<a hat | hair | glasses | a shirt | a dress | trousers | a pair of boots | a pair of gloves |
a cape | a staff | a sword | a shield | a backpack> that fits this body, seen from the same
camera angle and at the same scale as on Image 2, in exactly the same art style and lighting.
<the line for its kind, below>
The item alone, centred, on a perfectly flat <pure white #FFFFFF | contrasting> background.
No body, no head, no hands, no shadow, no text.
```

| Item | Line for its kind |
|---|---|
| hat, hair | `Leave out whatever the head would hide: no back brim or back hair seen through the front.` |
| shirt, dress, trousers | `Front view, sleeves at the angle of the body's arms, big enough to cover the plain clothes.` |
| boots, gloves | `The two as far apart as the feet or fists are on Image 2.` |
| staff, sword | `The whole length, upright or at the angle of the fist.` |
| cape | `Spread out, wider than the body.` |

Image 1 and Image 2 may be the same file when the body painting is the only picture there is.

## 5. A scene in layers

One picture per layer, far to near, all with the same `Image 1` scene reference so the light
and palette agree. Aspect 21:9 or the widest offered, 2K.

```text
Image 1 is the STYLE MASTER for a side-view 2.5D game scene. Paint ONLY the <LAYER> layer in
exactly the same art style, palette and light, seen straight from the side, flat horizon.
<LAYER CONTENT>
Everything that is not part of this layer is perfectly flat pure magenta #FF00FF.
No characters, no interface, no text.
```

| LAYER | LAYER CONTENT |
|---|---|
| sky | The whole picture is sky with soft clouds. No magenta in this layer. |
| far | Distant hills and floating meadows along the lower two thirds, small and hazy. |
| town | A row of cottages, trees, stalls and lamps, all standing on one straight ground line at three quarters of the height; nothing below that line. |
| walkway | One straight wooden plank walkway across the whole width, with a low flower edge on top. |
| front | A few large leaves and flowers touching the bottom edge only. |

Every layer but the sky needs its magenta keyed out before a scene can use it. A model rarely paints exactly `#FF00FF`, and paint that reaches the edges confuses the guess, so read the colour from a bare patch of the picture and name it (`$S` is this skill's folder):

```bash
python3 $S/scripts/chibi.py cutout town_raw.png -o town_cut --bg "#ff00ff"
```

Look at `town_cut/preview.png`, then use `town_cut/figure.png` as the layer. A warning that the border is not plain is expected here.

Residents and the player are characters (prompt 1). The scene moves them from their still paintings.

## If the result drifted

| Drift | Add to the prompt |
|---|---|
| smoother, plasticky, generic 3D | `Keep the hand-painted miniature brushwork and matte finish of Image 1.` |
| outlines appeared or vanished | `Linework exactly as in Image 1: <thin dark outline / no outline at all>.` |
| taller, thinner | `The head is <half> of the total height, exactly as in Image 1.` |
| dramatic lighting | `Flat soft studio light from the front left, as in Image 1.` |
| cropped feet or weapon | `Zoom out: the whole figure and everything it holds inside the frame with 10% margin.` |
