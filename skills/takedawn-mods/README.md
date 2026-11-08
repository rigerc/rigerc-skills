# Takedawn Mods skill

Create, validate, package and troubleshoot Takedawn mod-folder overlays and PNG texture packs.

## Requirements

Python 3.11+; Python standard library only.

## Quick start

```bash
python scripts/modtool.py init ./my-mod --id example.my-mod --name "My Mod" --kind both
# Add replacement files to my-mod/files/<original-disc-relative-path>
# and/or dumped hash-named PNGs to my-mod/textures/
python scripts/modtool.py validate ./my-mod
python scripts/modtool.py package ./my-mod --output ./my-mod.zip
python -m unittest discover -s tests -v
```

To validate all installed mods and identify duplicate manifest IDs:

```bash
python scripts/modtool.py validate /path/to/mods
```

Legacy standalone interfaces remain available:

```bash
python scripts/scaffold_mod.py --out /path/to/mods --id example.mod --name "Example Mod" --textures
python scripts/validate_mod.py /path/to/mods
```

## Scope and limitations

The skill can scaffold and statically validate replacement mods, but it cannot generate real texture hashes without an in-game dump, verify binary replacement compatibility, fully decode PNGs (the check is structural: signature, header, size, alpha flag), or add new cars/tracks/menu slots. Keep original copyrighted assets and dumps private. Validate against actual Takedawn gameplay before distributing anything.

Read `SKILL.md`, then `references/layout-and-limits.md` and `references/texture-packs.md` for detailed rules.
