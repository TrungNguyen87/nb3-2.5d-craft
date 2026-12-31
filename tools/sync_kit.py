#!/usr/bin/env python3
"""python3 tools/sync_kit.py [--check]    give every skill its own copy of what it shares

The files in the repository root are the originals. Each skill has to work when
its folder is copied alone, so it carries its own copy of the whole kit, the
launcher, the shared guides and the sample art it uses. Change the original, run
this, commit both (git stores identical files once). --check changes nothing and
exits 1 when a copy is missing, differs or is left over.
"""
import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SHARED = ["kit", "scripts", "requirements.txt", "LICENSE",
          "references/style-lock.md", "references/prompts.md", "references/rigging.md",
          "references/motion.md", "references/troubleshooting.md"]
SKILLS = {
    "nb3-chibi-scene-craft": ["samples/scene", "samples/chibi/hero.png", "samples/chibi/hero.rig.json",
                              "samples/chibi/robot.png", "samples/chibi/robot.rig.json"],
    "nb3-chibi-prop-craft": ["samples/props"],
    "nb3-chibi-paperdoll-craft": ["samples/wardrobe"],
}
# inside these folders of a skill, a file without an original is a leftover
MIRRORED = ["kit", "scripts", "samples"]


def files_in(path):
    """The files at or under path, without caches."""
    found = sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path]
    return [p for p in found if "__pycache__" not in p.parts and p.suffix != ".pyc"]


def wanted():
    """(original, copy) for every file a skill should carry."""
    for skill, extra in SKILLS.items():
        for entry in SHARED + extra:
            for f in files_in(ROOT / entry):
                yield f, ROOT / "skills" / skill / f.relative_to(ROOT)


def stale():
    """Copies that are missing or differ from their original."""
    return [(a, b) for a, b in wanted() if not b.is_file() or a.read_bytes() != b.read_bytes()]


def leftovers():
    """Files in a skill's mirrored folders that no longer have an original."""
    keep = {b for _, b in wanted()}
    return [f for skill in SKILLS for name in MIRRORED if (ROOT / "skills" / skill / name).is_dir()
            for f in files_in(ROOT / "skills" / skill / name) if f not in keep]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="only report what is out of step")
    args = parser.parse_args(argv)
    missing = sorted({str(a.relative_to(ROOT)) for a, _ in wanted() if not a.is_file()})
    if missing:
        print("missing originals:", ", ".join(missing), file=sys.stderr)
        return 2
    changed, extra = stale(), leftovers()
    for source, copy in changed:
        print(("differs: " if args.check else "copied: ") + str(copy.relative_to(ROOT)))
        if not args.check:
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, copy)
    for f in extra:
        print(("left over: " if args.check else "removed: ") + str(f.relative_to(ROOT)))
        if not args.check:
            f.unlink()
    if not changed and not extra:
        print("every skill has the current files")
    return 1 if args.check and (changed or extra) else 0


if __name__ == "__main__":
    sys.exit(main())
