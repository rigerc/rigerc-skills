#!/usr/bin/env python3
"""Validate a Takedawn mod, or a whole mods folder, against the rules in
docs/mod-folders.md. Standard library only (Python 3.11+ for tomllib).

Usage:
  validate_mod.py PATH [--quiet]

PATH is either one mod (a folder holding mod.toml), or a mods folder (what
TAKEDAWN_MODS names, or the default mods folder) containing loose files and/or
mod subfolders. Prints ERROR / WARN lines and a summary; exit status 1 if any
ERROR was found.

ERROR = the game would reject the mod or ignore the file (disc file used).
WARN  = accepted, but probably not what you want (ignored names, slow paths).

PNG checks are structural only: signature, IHDR, dimensions and an alpha flag.
Pixel data is not decoded and chunk CRCs are not verified, so a PNG that passes
can still fail to load in the game.
"""
import argparse
import datetime
import os
import re
import stat
import struct
import sys
import unicodedata
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python < 3.11
    tomllib = None

ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
VER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+-]{0,31}$")
TEX_RE = re.compile(r"^[0-9a-fA-F]{16}(-[0-9a-fA-F]{16})?\.[pP][nN][gG]$")
BAD_CATS = {"Cc", "Zl", "Zp"}
BIDI = set("\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u061c")
FORBIDDEN_CHARS = set('<>:"|?*\\')
MAX_MANIFEST = 8 * 1024
MAX_PATH_WIN = 255
MAX_PATH_OTHER = 259
MAX_MODS = 64
MAX_LISTED_FILES = 4096
MAX_LIST_DEPTH = 8
MAX_DIR_ENTRIES = 1024
MAX_TEX_SIDE = 8192
MAX_TEX_AREA = 8192 * 4096


class Report:
    def __init__(self, quiet=False):
        self.errors = 0
        self.warns = 0
        self.quiet = quiet

    def error(self, where, msg):
        self.errors += 1
        print(f"ERROR {where}: {msg}")

    def warn(self, where, msg):
        self.warns += 1
        print(f"WARN  {where}: {msg}")

    def info(self, msg):
        if not self.quiet:
            print(msg)


def is_link(p):
    try:
        if os.path.islink(p):
            return True
        isj = getattr(os.path, "isjunction", None)
        return bool(isj and isj(p))
    except OSError:
        return False


def lstat_mode(p):
    try:
        return os.lstat(p).st_mode
    except OSError:
        return None


# ---------------------------------------------------------------- mod.toml

def scan_toml_subset(text):
    """Find constructs the game's reader refuses anywhere in the file."""
    problems = []
    depth = 0
    for lineno, line in enumerate(text.splitlines(), 1):
        i, code = 0, []
        stop = False
        while i < len(line):
            c = line[i]
            if c == "#":
                break
            if c in "\"'":
                if line.startswith(c * 3, i):
                    problems.append((lineno, "multi-line string (triple quotes)"))
                    stop = True
                    break
                j = i + 1
                while j < len(line):
                    if c == '"' and line[j] == "\\":
                        j += 2
                        continue
                    if line[j] == c:
                        break
                    j += 1
                code.append('""')
                i = j + 1
                continue
            code.append(c)
            i += 1
        if stop:
            break  # rest of the file is string content; already an error
        s = "".join(code)
        st = s.strip()
        if depth == 0 and st.startswith("[["):
            problems.append((lineno, "array of tables ([[...]])"))
            continue
        if depth == 0 and st.startswith("["):
            continue  # a table header
        for ch in s:
            if ch == "{":
                problems.append((lineno, "inline table ({...})"))
            elif ch == "[":
                depth += 1
                if depth >= 2:
                    problems.append((lineno, "nested array"))
            elif ch == "]":
                depth = max(0, depth - 1)
    return problems


def walk_values(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from walk_values(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk_values(v)
    else:
        yield obj


def text_problem(label, value, max_bytes):
    if len(value.encode("utf-8")) > max_bytes:
        return f"{label} is longer than {max_bytes} bytes"
    for ch in value:
        if unicodedata.category(ch) in BAD_CATS or ch in BIDI:
            return f"{label} has a control, line-break or text-direction character (U+{ord(ch):04X})"
    return None


def check_manifest(mod_dir, rep):
    """Returns (id or None, dict or None). Reports problems."""
    mf = mod_dir / "mod.toml"
    where = str(mf)
    mode = lstat_mode(mf)
    if mode is None:
        rep.error(where, "mod.toml is not readable")
        return None, None
    if is_link(mf) or not stat.S_ISREG(mode):
        rep.error(where, "mod.toml must be a regular file (not a link, folder or device)")
        return None, None
    raw = mf.read_bytes()
    bad = False
    if len(raw) > MAX_MANIFEST:
        rep.error(where, f"mod.toml is {len(raw)} bytes; the limit is {MAX_MANIFEST} (8 KiB)")
        bad = True
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        rep.error(where, f"mod.toml is not valid UTF-8 ({e})")
        return None, None
    if "\x00" in text or re.search(r"\\u0000|\\U00000000", text):
        rep.error(where, "a NUL character or \\u0000 escape appears in the file")
        bad = True
    for lineno, what in sorted(set(scan_toml_subset(text))):
        rep.error(where, f"line {lineno}: {what} is not supported and makes the whole file invalid")
        bad = True

    data = None
    if tomllib is None:
        rep.warn(where, "Python 3.11+ needed for full TOML parsing; skipped key checks")
        return None, None
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        rep.error(where, f"not valid TOML or has a duplicate key: {e}")
        return None, None
    for v in walk_values(data):
        if isinstance(v, (datetime.datetime, datetime.date, datetime.time)):
            rep.error(where, "a date or time value is not supported and makes the whole file invalid")
            bad = True
            break

    for key in ("id", "name", "version", "author", "description"):
        if key in data and not isinstance(data[key], str):
            rep.error(where, f"'{key}' must be a string")
            bad = True
    mod_id = data.get("id") if isinstance(data.get("id"), str) else None
    if mod_id is None and "id" not in data:
        rep.error(where, "id is missing")
        bad = True
    elif mod_id is not None and not ID_RE.match(mod_id):
        rep.error(where, "id must be 1-64 of a-z 0-9 . _ - and start with a letter or digit")
        bad = True
    if "name" not in data:
        rep.error(where, "name is missing")
        bad = True
    for key, limit in (("name", 128), ("author", 128), ("description", 1024)):
        if isinstance(data.get(key), str):
            p = text_problem(key, data[key], limit)
            if p:
                rep.error(where, p)
                bad = True
    if isinstance(data.get("version"), str) and not VER_RE.match(data["version"]):
        rep.error(where, "version must be up to 32 of A-Z a-z 0-9 . + - and start with a letter or digit")
        bad = True
    return (mod_id if not bad else mod_id), (None if bad else data)


# ------------------------------------------------------------ path checks

def check_name(name):
    """Return a problem string for one path part, or None."""
    if name in (".", ".."):
        return "path part is . or .."
    if name.endswith(".") or name.endswith(" "):
        return "name ends in a dot or a space"
    for ch in name:
        o = ord(ch)
        if o < 32 or o == 127:
            return "name has a control character"
        if o > 127:
            return f"name has a non-ASCII character ({ch!r}); the game refuses it"
        if ch in FORBIDDEN_CHARS:
            return f"name has a character not allowed in a path ({ch!r})"
    return None


def check_tree(root, rep, label, skip_top=None, texture_dir_ok=False):
    """Walk a folder of replacement files. Returns number of regular files."""
    count = 0
    deepest = 0
    root_len = len(str(root.resolve()))

    def visit(d, depth):
        nonlocal count, deepest
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError as e:
            rep.error(str(d), f"cannot list folder: {e}")
            return
        seen = {}
        for e in entries:
            p = Path(e.path)
            if depth == 0 and skip_top and skip_top(e.name):
                continue
            seen.setdefault(e.name.lower(), []).append(e.name)
        for key, names in seen.items():
            if len(names) > 1:
                rep.error(str(d), f"names differ only in case ({', '.join(names)}); give each name one spelling")
        for e in entries:
            if depth == 0 and skip_top and skip_top(e.name):
                continue
            p = Path(e.path)
            prob = check_name(e.name)
            if prob:
                rep.error(str(p), f"{prob}; the disc's file is used instead")
                continue
            if is_link(p):
                rep.error(str(p), "is a link/junction; anything below a mod folder that is a link is refused")
                continue
            mode = lstat_mode(p)
            if mode is None:
                continue
            if stat.S_ISDIR(mode):
                deepest = max(deepest, depth + 1)
                visit(p, depth + 1)
            elif stat.S_ISREG(mode):
                count += 1
                full = len(str(p.resolve()))
                if full > MAX_PATH_OTHER:
                    rep.error(str(p), f"full path is {full} characters; limit is {MAX_PATH_WIN} on Windows and {MAX_PATH_OTHER} elsewhere")
                elif full > MAX_PATH_WIN:
                    rep.warn(str(p), f"full path is {full} characters; refused on Windows (limit {MAX_PATH_WIN})")
            else:
                rep.error(str(p), "not a regular file (pipe, device, socket)")

    visit(root, 0)
    if count > MAX_LISTED_FILES:
        rep.warn(label, f"{count} files (> {MAX_LISTED_FILES}): no file list is made, lookups go to disk (slower)")
    if deepest > MAX_LIST_DEPTH:
        rep.warn(label, f"folders nested {deepest} levels deep (> {MAX_LIST_DEPTH}): no file list is made (slower)")
    return count


# --------------------------------------------------------- texture packs

def png_info(path):
    """Return (w, h, has_alpha) or raise ValueError."""
    with open(path, "rb") as f:
        if f.read(8) != b"\x89PNG\r\n\x1a\n":
            raise ValueError("not a PNG (bad signature)")
        length, ctype = struct.unpack(">I4s", f.read(8))
        if ctype != b"IHDR" or length < 13:
            raise ValueError("first chunk is not IHDR")
        w, h, bitdepth, color = struct.unpack(">IIBB", f.read(10))
        f.read(length - 10 + 4)  # rest of IHDR + CRC
        has_alpha = color in (4, 6)
        while True:  # look for tRNS before IDAT
            head = f.read(8)
            if len(head) < 8:
                break
            length, ctype = struct.unpack(">I4s", head)
            if ctype == b"tRNS":
                has_alpha = True
                break
            if ctype in (b"IDAT", b"IEND"):
                break
            f.seek(length + 4, 1)
    return w, h, has_alpha


def check_textures(tex_dir, rep):
    mode = lstat_mode(tex_dir)
    if is_link(tex_dir):
        rep.error(str(tex_dir), "textures folder is a link/junction")
        return
    alpha_mode = "auto"
    pack = None
    for e in sorted(os.scandir(tex_dir), key=lambda e: e.name):
        if e.name.lower() == "pack.toml":
            pack = Path(e.path)
    if pack is not None and tomllib is not None:
        try:
            cfg = tomllib.loads(pack.read_text(encoding="utf-8"))
            alpha_mode = cfg.get("alpha", "auto")
            if alpha_mode not in ("auto", "original", "png"):
                rep.warn(str(pack), f"alpha = {alpha_mode!r}; expected auto, original or png")
                alpha_mode = "auto"
            if cfg.get("compress", "auto") not in ("auto", "off"):
                rep.warn(str(pack), f"compress = {cfg['compress']!r}; expected auto or off")
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            rep.warn(str(pack), f"pack.toml could not be read ({e})")

    names = {}
    n_png = 0
    for e in sorted(os.scandir(tex_dir), key=lambda e: e.name):
        p = Path(e.path)
        if e.name.lower() == "pack.toml":
            continue
        if is_link(p):
            rep.error(str(p), "is a link/junction; refused")
            continue
        m = lstat_mode(p)
        if m is not None and stat.S_ISDIR(m):
            rep.warn(str(p), "subfolder inside textures/: the doc only describes PNGs directly in textures/")
            continue
        if not TEX_RE.match(e.name):
            rep.warn(str(p), "name is not <16 hex>.png or <16 hex>-<16 hex>.png: the game ignores it")
            continue
        low = e.name.lower()
        if low in names:
            rep.error(str(p), f"same texture name as {names[low]} apart from case")
        names[low] = e.name
        n_png += 1
        try:
            w, h, has_alpha = png_info(p)
        except (ValueError, OSError, struct.error) as ex:
            rep.error(str(p), f"unreadable PNG: {ex}")
            continue
        if w == 0 or h == 0:
            rep.error(str(p), "PNG has zero width or height")
        elif w > MAX_TEX_SIDE or h > MAX_TEX_SIDE or w * h > MAX_TEX_AREA:
            rep.error(str(p), f"{w}x{h}: each side must be <= {MAX_TEX_SIDE} and width x height <= {MAX_TEX_AREA} pixels (8192x4096)")
        if alpha_mode == "png" and not has_alpha:
            rep.warn(str(p), "pack alpha = png but this PNG has no alpha: it will be fully opaque")
    if n_png == 0:
        rep.warn(str(tex_dir), "no texture PNGs found")
    return n_png


# ------------------------------------------------------------- one mod

def find_children(mod_dir, lower_name, rep):
    found = []
    try:
        for e in os.scandir(mod_dir):
            if e.name.lower() == lower_name:
                found.append(Path(e.path))
    except OSError:
        pass
    return found


def validate_mod(mod_dir, rep):
    rep.info(f"\n== mod: {mod_dir}")
    mod_id, data = check_manifest(mod_dir, rep)
    if len(str(mod_dir.resolve())) > MAX_PATH_OTHER - 12:
        rep.error(str(mod_dir), "mod folder path is so long that few or no files below it would fit")
    if is_link(mod_dir):
        rep.error(str(mod_dir), "mod subfolder is a link/junction")

    files_dirs = find_children(mod_dir, "files", rep)
    if len(files_dirs) > 1:
        rep.error(str(mod_dir), f"'files' appears more than once ({', '.join(p.name for p in files_dirs)}): the mod is invalid")
    for fd in files_dirs:
        if is_link(fd):
            rep.error(str(fd), "files folder is a link/junction: the mod is invalid")
        elif stat.S_ISDIR(lstat_mode(fd) or 0):
            n = check_tree(fd, rep, str(fd))
            if n == 0:
                rep.warn(str(fd), "files folder is empty")
            rep.info(f"   files: {n} file(s)")
        else:
            rep.warn(str(fd), "'files' is not a folder")
    tex_dirs = find_children(mod_dir, "textures", rep)
    if len(tex_dirs) > 1:
        rep.warn(str(mod_dir), "'textures' appears more than once; give it once (matters on case-sensitive volumes)")
    for td in tex_dirs[:1]:
        if stat.S_ISDIR(lstat_mode(td) or 0):
            n = check_textures(td, rep)
            rep.info(f"   textures: {n or 0} PNG(s)")
    if not files_dirs and not tex_dirs and data is not None:
        rep.warn(str(mod_dir), "mod has neither a files/ nor a textures/ folder: it replaces nothing")

    # anything else at the top of the mod folder is ignored
    for e in os.scandir(mod_dir):
        if e.name.lower() not in ("files", "textures", "mod.toml") and e.name.lower() != "readme.md":
            rep.info(f"   note: {e.name} is not read by the game")
    return mod_id, data


# ---------------------------------------------------------- mods folder

def validate_folder(folder, rep):
    rep.info(f"== mods folder: {folder}")
    try:
        entries = sorted(os.scandir(folder), key=lambda e: e.name.encode("utf-8"))
    except OSError as e:
        rep.error(str(folder), f"cannot list: {e}")
        return
    if len(entries) > MAX_DIR_ENTRIES:
        rep.warn(str(folder), f"{len(entries)} entries (> {MAX_DIR_ENTRIES}): the game does not search this folder for mods")
    mods = []
    mod_names = set()
    for e in entries:
        p = Path(e.path)
        if is_link(p) or not stat.S_ISDIR(lstat_mode(p) or 0):
            continue
        # a subfolder is a mod when it has an entry named exactly mod.toml
        child_names = set(os.listdir(p))
        if "mod.toml" in child_names:
            mods.append(p)
            mod_names.add(e.name)
        elif any(n.lower() == "mod.toml" for n in child_names):
            rep.warn(str(p), "has a differently-cased mod.toml: only lower-case 'mod.toml' is a manifest, so this is loose files")
    if len(mods) > MAX_MODS:
        rep.warn(str(folder), f"{len(mods)} mods; only the first {MAX_MODS} (by folder name, byte order) are taken")
    if (folder / "mod.toml").exists():
        rep.warn(str(folder / "mod.toml"), "a mod.toml directly in the mods folder is not a manifest; it is a loose file")

    # loose files: everything except mod subfolders and the folder's own textures/
    def skip(name):
        return name in mod_names or name.lower() == "textures"

    loose = check_tree(folder, rep, str(folder), skip_top=skip)
    rep.info(f"   loose files: {loose}")
    for e in entries:
        if e.name.lower() == "textures" and stat.S_ISDIR(lstat_mode(e.path) or 0):
            n = check_textures(Path(e.path), rep)
            rep.info(f"   folder's own textures pack: {n or 0} PNG(s)")

    ids = {}
    results = []
    for p in mods[:MAX_MODS]:
        mod_id, data = validate_mod(p, rep)
        results.append((p, mod_id, data))
        if mod_id:
            ids.setdefault(mod_id, []).append(p)
    for mid, ps in ids.items():
        if len(ps) > 1:
            for p in ps:
                rep.error(str(p), f"id '{mid}' is also used by {', '.join(q.name for q in ps if q != p)}: both mods are refused")
    ok = [(mid, p) for p, mid, data in results if mid and data is not None and len(ids.get(mid, [])) == 1]
    if ok:
        rep.info("\nLoad order within this folder (loose files first, then by id; first wins):")
        for mid, p in sorted(ok, key=lambda t: t[0].encode("utf-8")):
            rep.info(f"   {mid}   ({p.name})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path")
    ap.add_argument("--quiet", action="store_true", help="only print ERROR/WARN lines and the summary")
    a = ap.parse_args()
    rep = Report(a.quiet)
    root = Path(a.path)
    if not root.is_dir():
        print(f"error: {root} is not a folder", file=sys.stderr)
        return 2
    if (root / "mod.toml").exists():
        validate_mod(root, rep)
    else:
        validate_folder(root, rep)
    print(f"\n{rep.errors} error(s), {rep.warns} warning(s)")
    if rep.errors == 0:
        print("OK: nothing the game would refuse." if rep.warns == 0 else "OK, with warnings.")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
