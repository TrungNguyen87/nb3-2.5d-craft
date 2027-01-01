"""puppet: make a still painting move without repainting it.

A character, prop or scene painted by an image generator is cut out, described by a small
rig (parts, pivots, eyes, glows) and deformed frame by frame. Every pixel of every frame
comes from the painting itself, and the rest frame is the painting, so the look stays.

    matte     take a picture off its flat backdrop: figure, floor shadow, backdrop
    rig       parts and pivots: proposed automatically, corrected in a JSON file
    motion    idle, walk, run, hop, wave, attack, cast, sleep, sway... as part transforms
    warp      a soft-skinned triangle mesh
    effects   blinking, pulsing glows, floating sparkles, flames, ground shadow
    puppet    one rigged picture, rendered at any moment of any clip
    export    frames, sprite sheets with metadata, GIF, WebP, APNG, MP4
    files     read a picture (or a cutout folder) and its rig
    relief    the same painting inflated into a textured 3D model (GLB) and an HTML viewer
    living    make a still scene move: water, foliage, flames, clouds, mills, weather
    lift      take a painted thing out of its picture, and fill where it stood
    cast      characters painted in a scene that breathe and wave, and walkers through it
    scene     a walkable 2.5D side-view page from layer paintings
    sheets    cut a sheet of painted props into separate props and make them move
    wardrobe  dress one painted body in painted items; every outfit moves
    cli       the commands below

Commands, as `python scripts/chibi.py <command>` (each takes -h):

    cutout, rig, overlay, animate, check, clips     one character or prop
    relief                                          a 3D model of it
    living init|overlay|animate|check               a still scene, moving
    scene init|preview|build                        a playable page
    sheets cut|check|animate                        a sheet of props
    wardrobe place|render|matrix|check              outfits

Needs numpy, scipy and Pillow. Nothing else. The HTML pages work from file://.
"""

__version__ = "1.0.0-dev"
