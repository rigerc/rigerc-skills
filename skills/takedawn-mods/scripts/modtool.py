#!/usr/bin/env python3
"""Unified Takedawn mod CLI: init, validate, package (Python 3.11+)."""
import argparse
import os
import stat
import sys
import zipfile
from pathlib import Path

import scaffold_mod
import validate_mod


def init(a):
    dest = Path(a.directory)
    if not dest.name or dest.name in ('.', '..'):
        raise ValueError('provide a named mod directory')
    if dest.exists() and dest.is_symlink():
        raise ValueError('mod directory cannot be a symbolic link')
    args = ['--out', str(dest.parent), '--folder', dest.name, '--id', a.id, '--name', a.name]
    for field in ('version', 'author', 'description'):
        val = getattr(a, field)
        if val is not None:
            args += ['--' + field, val]
    if a.kind in ('files', 'both'):
        args.append('--files')
    if a.kind in ('textures', 'both'):
        args += ['--textures', '--alpha', a.alpha]
    if a.force:
        args.append('--force')
    old = sys.argv
    try:
        sys.argv = ['scaffold_mod.py', *args]
        return scaffold_mod.main()
    finally:
        sys.argv = old


def validate(a):
    return run_validator(Path(a.path), a.quiet)


def run_validator(path, quiet=False):
    if not path.is_dir() or path.is_symlink():
        print(f'error: not a normal directory: {path}', file=sys.stderr)
        return 2
    report = validate_mod.Report(quiet)
    if (path / 'mod.toml').is_file():
        validate_mod.validate_mod(path, report)
    else:
        validate_mod.validate_folder(path, report)
    print(f'\n{report.errors} error(s), {report.warns} warning(s)')
    if not report.errors:
        print('OK: nothing the game would refuse.' if not report.warns else 'OK, with warnings.')
    return 1 if report.errors else 0


def collect_package_files(root):
    """Return (included, skipped): lists of (path, archive_rel) and of relative names.

    Folder names are matched without regard to case, as the game does, so a
    mod that uses Files/ or Textures/ is packaged like one using files/.
    Only what the game reads is included: mod.toml, everything under files/,
    and under textures/ just pack.toml and correctly named PNGs.
    """
    included, skipped = [], []

    def add(p):
        included.append((p, Path(root.name) / p.relative_to(root)))

    for top in sorted(root.iterdir(), key=lambda e: e.name):
        low = top.name.lower()
        if top.name == 'mod.toml':
            add(top)
        elif low == 'files' and top.is_dir():
            for base, _dirs, names in os.walk(top, followlinks=False):
                for n in names:
                    add(Path(base) / n)
        elif low == 'textures' and top.is_dir():
            for e in sorted(top.iterdir(), key=lambda e: e.name):
                if e.is_file() and (e.name.lower() == 'pack.toml' or validate_mod.TEX_RE.match(e.name)):
                    add(e)
                else:
                    skipped.append(e.relative_to(root).as_posix())
        else:
            skipped.append(top.relative_to(root).as_posix())
    return included, skipped


def package(a):
    root = Path(a.directory)
    if not root.is_dir() or root.is_symlink() or not (root / 'mod.toml').is_file():
        raise ValueError('package requires an installed mod directory containing mod.toml (not a symlink)')
    output = Path(a.output).resolve()
    if output.is_relative_to(root.resolve()):
        raise ValueError('write the archive outside the mod directory')
    if output.exists() and not a.force:
        raise ValueError(f'output exists: {output} (use --force)')
    if run_validator(root, quiet=True) != 0:
        raise ValueError('refusing to package: validation failed')
    for base, dirs, names in os.walk(root, followlinks=False):
        for name in dirs + names:
            p = Path(base) / name
            mode = p.lstat().st_mode
            if stat.S_ISLNK(mode) or not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise ValueError(f'unsafe entry (link or special file): {p}')
    contents, skipped = collect_package_files(root)
    if len(contents) <= 1:
        print('warning: the mod has no files or textures; the archive holds only mod.toml', file=sys.stderr)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for p, rel in sorted(contents, key=lambda pair: pair[1].as_posix()):
            archive.write(p, rel.as_posix())
    print(f'Packaged {len(contents)} file(s) into {output}')
    if skipped:
        print('Left out (not read by the game):')
        for name in skipped:
            print(f'   {name}')
    print('Install by extracting the top-level mod folder into your Takedawn mods root.')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('init', help='scaffold installed mod')
    p.add_argument('directory')
    p.add_argument('--id', required=True)
    p.add_argument('--name', required=True)
    p.add_argument('--version', default='1.0.0')
    p.add_argument('--author')
    p.add_argument('--description')
    p.add_argument('--kind', choices=('files', 'textures', 'both'), default='both')
    p.add_argument('--alpha', choices=('auto', 'original', 'png'), default='auto')
    p.add_argument('--force', action='store_true')
    p.set_defaults(run=init)
    p = sub.add_parser('validate', help='validate one installed mod or mods root')
    p.add_argument('path')
    p.add_argument('--quiet', action='store_true')
    p.set_defaults(run=validate)
    p = sub.add_parser('package', help='validate and ZIP installed mod')
    p.add_argument('directory')
    p.add_argument('--output', required=True)
    p.add_argument('--force', action='store_true')
    p.set_defaults(run=package)
    a = parser.parse_args(argv)
    try:
        return a.run(a)
    except (ValueError, OSError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
