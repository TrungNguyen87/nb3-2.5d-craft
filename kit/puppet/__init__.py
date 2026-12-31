"""puppet: make a still painting move without repainting it.

A character or prop painted on a flat background is cut out, described by a small
rig (parts, pivots, eyes, glows) and deformed frame by frame. Every pixel of every
frame comes from the painting itself, so the look stays exactly the same.

    matte   take the picture off its background, losslessly
    rig     parts and pivots: proposed automatically, corrected in a JSON file
    motion  idle, walk, run, hop, wave, cast, sleep, sway... as part transforms
    warp    a soft-skinned triangle mesh
    effects blinking, pulsing glows, floating sparkles, ground shadow
    puppet  one rigged picture, rendered at any moment of any clip
    export  frames, sprite sheets with metadata, GIF, WebP, APNG, MP4
    relief  the same painting inflated into a textured 3D model (GLB), moving too

Needs numpy, scipy and Pillow. Nothing else.
"""

__version__ = "1.0.0"
