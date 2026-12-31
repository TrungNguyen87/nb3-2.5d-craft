"""Finding and loading the pictures and rigs that the commands work on."""

import json
from pathlib import Path

import numpy as np
from PIL import Image

from . import matte, rig as rigs


def load_picture(path, bg=None, method="auto", shadows=True, open_at=(), keep_at=()):
    """A picture file, or a folder written by `cutout`, as figure / shadow / backdrop.

    Returns the same dict as matte.separate. A folder is read as it is, so a cut
    that was touched up by hand is respected.
    """
    path = Path(path)
    if not path.is_dir():
        if not path.is_file():
            raise FileNotFoundError(f"no picture at {path}")
        return matte.separate(path, bg=bg, shadows=shadows, method=method, open_at=open_at, keep_at=keep_at)
    if bg or method != "auto" or len(open_at) or len(keep_at):
        raise ValueError(f"{path} is a folder, already cut: give --bg, --method, --open and --keep "
                         "with the picture file to the cutout command")
    if not (path / "figure.png").is_file():
        raise FileNotFoundError(f"{path} has no figure.png: make it with the cutout command")
    figure = np.array(Image.open(path / "figure.png").convert("RGBA"))
    shadow = np.zeros_like(figure)
    if shadows and (path / "shadow.png").is_file():
        shadow = np.array(Image.open(path / "shadow.png").convert("RGBA"))
    backdrop = None
    if (path / "backdrop.png").is_file():
        backdrop = np.array(Image.open(path / "backdrop.png").convert("RGB"), np.float32)
    report = {}
    if (path / "report.json").is_file():
        report = json.loads((path / "report.json").read_text(encoding="utf-8"))
    return {"figure": figure, "shadow": shadow, "backdrop": backdrop, "report": report}


def rig_path_for(picture, given=None):
    """The rig that belongs to a picture: the one given, or one lying beside it."""
    if given:
        return Path(given)
    picture = Path(picture)
    beside = [picture / "rig.json"] if picture.is_dir() else \
        [picture.with_suffix(".rig.json"), picture.parent / "rig.json"]
    for candidate in beside:
        if candidate.is_file():
            return candidate
    return None


def load_rig(picture, figure, given=None, view="front", facing=None):
    """(rig, where it came from). Without a rig file one is proposed from the figure."""
    path = rig_path_for(picture, given)
    if path is None:
        return rigs.propose(figure, view, facing), None
    rig = rigs.load(path)
    size = [figure.shape[1], figure.shape[0]]
    if list(rig["size"]) != size:
        raise rigs.RigError(f"{path} was made for a {rig['size'][0]}x{rig['size'][1]} picture, "
                            f"this one is {size[0]}x{size[1]}")
    return rig, path
