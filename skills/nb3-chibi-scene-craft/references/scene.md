# scene.json and what the page does

`scene init` writes a commented starter; `scene preview` and `scene build` read it. File names are relative to `scene.json`. `//` and `/* */` comments and trailing commas are allowed. Keys that begin with `_` are ignored. Any other unknown key is an error that lists the keys there are.

## Commands

| `chibi.py ...` | Does |
|---|---|
| `scene init town` | writes `town/scene.json`; `--force` replaces one |
| `scene preview town` | one screen where the game starts, as `scene_preview.png`; `-o` names it |
| `scene preview town --at 2400` | the same with the player walked to world x 2400 |
| `scene preview town --guides` | also draws the ground line, areas, walk limits and every postcard spot |
| `scene build town -o game` | writes `game/index.html`; without `-o` the folder is `scene_build` |

`town` may be the folder or the `scene.json` itself. Missing pictures are reported all at once.

## Coordinates

- The **view** is one screen: 1080 x 540 unless `view` says otherwise. x goes right, y goes down.
- The **world** is the length of the walk: `width`, or else the widest layer with `depth` 1.
- A layer's middle sits at the middle of the world, moved right by its `x`; its `y` is where its top row goes. So a depth-1 layer has its middle at world x `width / 2 + x`.
- Layers are drawn in the order of the list. The characters come over every layer that is not `front`; front layers come over them.

## The scene

| Key | Default | Meaning |
|---|---|---|
| `layers` | required | pictures, far to near |
| `player` | required | who walks |
| `residents` | none | neighbours who stand and talk |
| `title` | "A little walk" | the page's title |
| `view` | [1080, 540] | one screen. The words and buttons keep their size on screen whatever its height |
| `width` | widest depth-1 layer | length of the world |
| `ground` | 440 (at view height 540) | the row the feet walk on |
| `walk` | [60, width - 60] | how far left and right the player may go |
| `areas` | one, named by the title | named places along the walk |
| `flyer` | none | the thing to catch |
| `particles` | none | petals and the like over the view |
| `text` | English | the page's own words |
| `sprite_scale` | 2 (0.5 to 4) | sharpness of the characters; 1 makes a much smaller page |

## Layers

| Key | Default | Meaning |
|---|---|---|
| `image` | required | a picture used as it is: not cut, not scaled |
| `depth` | 1 (0 to 3) | how much it moves as you walk: 0.1 sky, 1 the ground, over 1 nearer than the player |
| `x`, `y` | 0, 0 | move it |
| `front` | true if depth is over 1 | drawn over the characters |
| `drift` | 0 | slides up to this many px to each side and back, for a sky |
| `drift_seconds` | 80 | seconds for one full swing |
| `living` | none | makes parts of it move, below |

### How wide a layer must be

For a layer that is not `front`:

`view width + (world - view width) * depth + 2 * (drift + |x|)`

With a 1080 view and a 3000 world:

| Layer | depth | drift | needs |
|---|---|---|---|
| sky | 0.1 | 30 | 1332 |
| far | 0.35 | 0 | 1752 |
| town, walkway | 1 | 0 | 3000 |
| front | 1.3 | 0 | 3576 to reach both ends. Not checked: sparse leaves may be shorter |

`scene build` warns about a layer that is too narrow. It looks at each file alone, so strips laid side by side with `x` are each warned about: join them into one file. A small clear piece that is not painted out to its sides, like sails on a layer of their own, is not warned about.

### Living layers

| `living` is | Example |
|---|---|
| a living file | `"town.living.json"` |
| the spec written out | `{"size": [3000, 540], "regions": [...]}` |
| either one with its timing | `{"spec": "town.living.json", "seconds": 8, "fps": 10}` |

`seconds` is the length of the loop (default 4, 0.5 to 60), `fps` its frame rate (default 12, 1 to 30). The spec's `size` is the layer's size. See [living.md](living.md). The page holds only the boxes that change; over 4 MB for one layer, the build warns.

## Characters

`player` is one object, `residents` a list of them.

| Key | For | Default | Meaning |
|---|---|---|---|
| `picture` | both | required | a painting on a flat backdrop, or a folder made by `cutout` |
| `rig` | both | `npc.rig.json` for `npc.png`, or `rig.json` beside it | with none, one is guessed |
| `height` | both | player 146, neighbour 85% of the player | how tall, in view px (16 to 4000) |
| `x` | both | player 432; neighbours must give it | where it stands, world px |
| `ground` | both | the scene's | its own feet row |
| `shadow` | both | "auto" | "auto" or "painted": the painting's contact shadow, or a soft one if it has none. "soft": always a drawn one. "none" |
| `speed` | player | 1.5 x height | walking, px per second |
| `name` | neighbour | "Friend 1", ... | shown on the card |
| `lines` | neighbour | ["..."] | sentences, one per tap, round and round |

The player gets idle, walk, and a cheer (or a hop if the rig has no arms). A neighbour gets idle and a wave (or a hop).

## Areas

`{"x": 800, "name": "Apple Market", "note": "Bunting and ripe fruit"}`

An area begins at its `x` and ends where the next begins. The sign shows its `name` and the card its `note`. With two or more areas the card has a button that walks to the middle of the next one; while the postcard is out of reach in another area, the button walks to the postcard instead.

## The flyer

| Key | Default | Meaning |
|---|---|---|
| `image` | required | a picture with real transparency, trimmed to its paint; used as it is |
| `spots` | one spot, at `x`, `y` | [[x, y], ...] places it hovers. After a catch it comes back at another |
| `x`, `y` | 1080, 227 | the one spot when there are no `spots` |
| `width` | its own width if 200 or less, else 96 | drawn width in view px |
| `messages` | the `caught` text | one per catch, in turn |
| `respawn` | 12 | seconds until it is back |

## Particles

`{"style": "petals", "count": 16}`. `style` is `petals`, `leaves`, `fireflies`, `snow` or `sparkles`. `count` 0 to 300 (16), `color` "#rrggbb", `depth` 0 to 3 (1.15).

## Words

`text` replaces any of these, for another language or voice. `title`, `areas`, `lines` and `messages` carry the rest.

| Key | English | Where |
|---|---|---|
| `hint` | Tap the planks or hold an arrow to walk | the hint |
| `look` | Drag the sky to look around | the hint |
| `center` | Center view | button |
| `release` | Hold an arrow to walk, let go to stop | card, in a place with no note |
| `stroll` | Stroll to {name} | card button |
| `hello` | Say hello | button, neighbour with one line |
| `chat` | Chat | button, neighbour with more |
| `catch` | Catch the flying postcard! | card title |
| `reach` | It is close: tap it, or press the button. | card |
| `grab` | Catch it | card button |
| `seen` | Last seen near {name}. | card, postcard far away |
| `caught` | A postcard for you! | title of the letter |
| `thanks` | Thank you! | button of the letter |

Without `flyer.messages`, the letter's text is the `caught` line.

## What the page does

**Walk**

| Do | Happens |
|---|---|
| hold an arrow button, or Left / Right, or A / D | walks while held, between the `walk` limits |
| click or tap the planks (from a little above the ground line down) | walks there; a ring marks the spot |
| Enter on an arrow button that has the focus | one step of 160 px |
| the card's "Stroll to ..." button | walks to the middle of the next area, or to the postcard while it is out of reach |
| tap a neighbour | walks up and greets; "Chat" shows the next line |

**Look**

| Do | Happens |
|---|---|
| drag the sky | pans; dragging up or down peeks a little and springs back |
| mouse wheel | pans |
| "Center view" (shows when the view is away), C or Home | back to the player. Walking does the same |

**Postcard**

| Do | Happens |
|---|---|
| tap it | the player walks there and catches it |
| "Catch it" on the card | the same, when it is near or in your area |
| Space, Enter or E | presses the card's button; also catches a postcard very close by |
| "Thank you!", Escape, or walking | closes the letter. It closes by itself after 9 s |

**The card** shows one thing, in this order: an open letter; the neighbour you stand by; a postcard nearby or in your area; the area. It can lie over the postcard: drag the sky to get the postcard clear, or use the card's button.

**Counters** count postcards caught and neighbours met. Each is hidden when the scene has none.

**Turning.** With `facing` left or right in its rig, the player is mirrored to walk the other way, and a neighbour turns to you when you stand by it. A front view never turns.

**Screens.** A wide window shows the card and counters over the top right of the picture. An upright one (a phone) shows the picture on top and the card under it. The view gets wider or narrower to fit, as far as the layers reach.

**Reduce motion** (a system setting) stops drifting layers and particles. Living regions, idle loops and the postcard still move.
