#!/usr/bin/env python3
"""Create a Takedawn installed-mod skeleton with a valid mod.toml.

Usage:
  scaffold_mod.py --out MODS_DIR --id example.car-pack --name "Example Car Pack"
                  [--version 1.0.0] [--author NAME] [--description TEXT]
                  [--files] [--textures] [--alpha auto|original|png]
                  [--folder NAME] [--force]

Creates MODS_DIR/<folder>/mod.toml (folder defaults to the id), plus empty
files/ and/or textures/ (with pack.toml) when requested. Refuses values the
game would reject, so the generated manifest is always accepted.
"""
import argparse
import re
import sys
import unicodedata
from pathlib import Path

ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
VER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+-]{0,31}$")
BAD_TEXT_CATS = {"Cc", "Zl", "Zp"}
# Unicode bidi controls: marks, embeddings, overrides, isolates
BIDI = set("\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u061c")


def text_problem(label, value, max_bytes):
    if len(value.encode("utf-8")) > max_bytes:
        return f"{label} is longer than {max_bytes} bytes"
    for ch in value:
        if unicodedata.category(ch) in BAD_TEXT_CATS or ch in BIDI:
            return f"{label} contains a control, line-break or text-direction character (U+{ord(ch):04X})"
    return None


def toml_str(value):
    """Basic one-line TOML string; the game's reader takes basic strings."""
    out = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{out}"'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="mods folder to create the mod in")
    ap.add_argument("--id", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--version")
    ap.add_argument("--author")
    ap.add_argument("--description")
    ap.add_argument("--files", action="store_true", help="create an empty files/ folder")
    ap.add_argument("--textures", action="store_true", help="create textures/ with pack.toml")
    ap.add_argument("--alpha", choices=["auto", "original", "png"], default="auto")
    ap.add_argument("--folder", help="subfolder name (default: the id). Name plays no part in load order")
    ap.add_argument("--force", action="store_true", help="overwrite an existing mod.toml")
    a = ap.parse_args()

    errs = []
    if not ID_RE.match(a.id):
        errs.append("id must be 1-64 of a-z 0-9 . _ - and start with a letter or digit")
    if (p := text_problem("name", a.name, 128)):
        errs.append(p)
    if a.version is not None and not VER_RE.match(a.version):
        errs.append("version must be up to 32 of A-Z a-z 0-9 . + - and start with a letter or digit")
    if a.author is not None and (p := text_problem("author", a.author, 128)):
        errs.append(p)
    if a.description is not None and (p := text_problem("description", a.description, 1024)):
        errs.append(p)
    folder = a.folder or a.id
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", folder) or folder.endswith("."):
        errs.append("folder name should be plain ASCII letters/digits/._- (no spaces, no trailing dot)")
    if errs:
        for e in errs:
            print("error:", e, file=sys.stderr)
        return 2

    mod_dir = Path(a.out) / folder
    manifest = mod_dir / "mod.toml"
    if manifest.exists() and not a.force:
        print(f"error: {manifest} exists (use --force to overwrite)", file=sys.stderr)
        return 2
    mod_dir.mkdir(parents=True, exist_ok=True)

    lines = [f"id = {toml_str(a.id)}", f"name = {toml_str(a.name)}"]
    if a.version:
        lines.append(f"version = {toml_str(a.version)}")
    if a.author:
        lines.append(f"author = {toml_str(a.author)}")
    if a.description:
        lines.append(f"description = {toml_str(a.description)}")
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    made = [str(manifest)]
    if a.files:
        d = mod_dir / "files"
        d.mkdir(exist_ok=True)
        made.append(str(d) + "/")
    if a.textures:
        d = mod_dir / "textures"
        d.mkdir(exist_ok=True)
        pack = d / "pack.toml"
        if not pack.exists() or a.force:
            pack.write_text(f'alpha = "{a.alpha}"\ncompress = "auto"\n', encoding="utf-8", newline="\n")
        made.append(str(pack))

    print("Created:")
    for m in made:
        print("  ", m)
    print("\nNext: add files under files/ (mirroring the disc) and/or PNGs under textures/,")
    print("then run validate_mod.py on it and restart the game.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
