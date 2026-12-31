#!/usr/bin/env python3
"""Cut out, rig and animate a painted chibi. `python3 chibi.py -h` lists the commands."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "kit"))

try:
    from puppet.cli import main
except ModuleNotFoundError as error:
    if error.name not in ("numpy", "scipy", "PIL"):
        raise
    sys.exit(f"{error.name} is missing. Install the three libraries the kit uses:  python3 -m pip install numpy scipy pillow")

if __name__ == "__main__":
    sys.exit(main())
