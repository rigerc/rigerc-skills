# Texture packs

Read this when the user wants to replace or upscale textures. Source: `docs/mod-folders.md` ("Texture packs").

## Contents
- How it works
- Pack layout
- File names and how to get them
- Size, mips, filtering
- Alpha and compression (`pack.toml`)
- Precedence
- Memory, cache and debug switches
- Limits on what can be replaced
- What the validator does not check
- Recommended workflow

## How it works

A mod may carry a `textures` folder of PNG files. When the game loads a texture that has a matching file in a pack, it draws the PNG instead, **at the PNG's own size**. Files are named by the **content hash of the texture they replace** (the same approach as Dolphin and PCSX2 texture packs), so no disc file is touched. A texture shows the original for a moment on first sight until its replacement is decoded on worker threads.

## Pack layout

```
MyPack/
    mod.toml
    textures/
        pack.toml                               <- optional
        7f43ae6699b33558.png                    <- a texture
        81ad2f599a7fe2fe-708d8ee4b91dfab8.png   <- a paletted (P8) texture
```

A pack is a mod like any other: listed on the MODS page, toggled there, ordered by `id`. One mod can hold both `files/` and `textures/`. A mod **folder's own** `textures` folder (beside the mods) is a pack as well. The folder must be named `textures`; on case-folding volumes any case works, elsewhere give it once in any case.

## File names and how to get them

- `<hash>.png`: 16 hex digits, the hash of the texture's bytes in the game's memory (level 0, as the console stores it).
- Paletted (P8) textures: `<hash>-<palette>.png`. The game recolours one set of indices with several palettes and each palette is its own picture. A P8 texture with no file for its palette falls back to `<hash>.png` if present.
- Hex digits and `.png` may be either case. Any other name (`readme.txt`, `.png.bak`) is ignored.

**Claude cannot compute these hashes.** The user has to dump them from their own game:

```
RECOMP_DEBUG=texrep_dump=/path/to/dump ./burnout3
```

- Windows: set `RECOMP_DEBUG` the same way before running `Takedawn.exe`.
- macOS: start the executable inside the app from Terminal (`/Applications/Takedawn.app/Contents/MacOS/Takedawn`).
- Then play to the screens wanted; a track's textures are written when the track loads. Each texture the game loads is written once, as the game decoded it, with the exact pack file name.
- `index.tsv` in the dump folder has one line per file: hash, palette hash (0 if none), width, height, format number, levels.
- `RECOMP_DEBUG=texrep_dump_mips` additionally writes lower levels as `<name>_m<level>.png`. They are **not** part of a pack; do not copy them in.

Edit or upscale the PNGs, and copy only the ones changed into the mod's `textures` folder under the **same names**. Files left out are not replaced.

**The dumped files are the game's own pictures: keep them on the user's machine.** Do not publish them with the mod; ship only the user's modified output where the user has the rights to do so.

## Size, mips, filtering

- Each side at most 8192 pixels, and width x height at most 8192 x 4096 = 33,554,432 pixels. So 8192x4096 and 4096x4096 are fine, but a full 8192x8192 PNG exceeds the area limit.
- The scale is read per texture from the PNG against the original: 2x, 3x, 4x, a PNG 4x wide and 2x high, even smaller than the original. Different textures in one pack may have different scales.
- Lower mip levels are generated at load (2x2 average per channel). A texture the game draws with a single level still gets levels down to its own size.
- The game's filtering, wrapping and coordinates stay unchanged. The game's blur limit moves down with scale, so a PNG 4x as large starts two levels up.
- Alpha-tested draws (trees, fences) get mip levels that preserve as many texels above the alpha test as level 0 has (setting `alpha_mips`).

## Alpha and compression (`pack.toml`)

`textures/pack.toml`, both keys optional, anything else ignored:

```toml
alpha = "auto"       # auto (default), original or png
compress = "auto"    # auto (default) or off
```

- `alpha = "auto"`: use the PNG's alpha when the file has an alpha channel; otherwise use the original's alpha scaled up smoothly.
- `alpha = "original"`: always the original's alpha (the PNG's own is ignored). Use for upscaler output that cannot produce alpha.
- `alpha = "png"`: use the file's alpha; a file with none is fully opaque.
- Colours under alpha 0 are **never changed**. The game uses some alpha as a mask (car shine, cut-outs) and still reads colour there, so whatever the editing tool left under transparent pixels is what the game draws. Preserve or sensibly fill that colour data when editing.
- `compress = "auto"`: large pictures are compressed to BC1 (no alpha) or BC3 (alpha) when the GPU supports it (a quarter to an eighth of the size). `off` keeps them uncompressed. Pictures under 128x128 are never compressed. Android drivers mostly cannot read BC textures, so packs there stay uncompressed.

## Precedence

If a texture is in several packs, the first pack in file order wins: each folder named in `TAKEDAWN_MODS` in turn, within it its own `textures` folder, then its mods by `id`. A pack that is off is not looked at. A tool-generated pack (for example the "Sharper menu pictures" upscaler writing `takedawn.ai-upscaled-art` into `generated-mods`) is listed like any other and comes after `TAKEDAWN_MODS` folders, so a user's own pack with the same texture wins over it when it is earlier in order.

## Memory, cache and debug switches

- A pack of 4x art for every menu and loading picture is about 840 MB raw and 210 MB compressed.
- Compressed results are cached in a `texpack` folder beside the shader cache (up to 4 GB), so later starts do not re-decode PNGs.
- GPU memory kept for packs is capped: 1 GB, **256 MB on Steam Deck and Android**. Over the cap, the least recently used pack texture reverts to the original and reloads if used again. On low-memory devices advise smaller scales (2x rather than 4x) and fewer textures.
- Debug switches via `RECOMP_DEBUG=`: `texpack_cap_mb=<n>`, `texpack_swap_mb=<n>` (bytes uploaded per frame, default 24), `texpack_compress=0`, `texpack_log` (a line per texture), `texpack=<folder>[;<folder>]` (load packs without the mod system, handy for quick testing).

## Limits on what can be replaced

- The dump covers every texture loaded from game memory, HUD to road signs.
- **Not replaceable** (and not written by the dump): video frames, screen copies, cube maps.
- Textures the game reads as **signed data** (water bumps) are dumped but a pack does not replace them.

## What the validator does not check

`validate_mod.py` / `modtool.py validate` treat PNGs structurally: PNG signature, IHDR, width/height against the limits above, and whether the file has an alpha channel or `tRNS` chunk. It does **not** decode the pixel data or verify chunk CRCs, and it cannot know whether a file name is a hash the game will ever ask for. Passing validation therefore means "nothing the documented rules refuse", not "Takedawn will load this". If a texture does not appear, re-export the PNG with a standard tool, then use `RECOMP_DEBUG=texpack_log` in the game to see whether it was picked up.

## Recommended workflow

1. Scaffold a mod with `--textures` (`scripts/scaffold_mod.py`).
2. User runs the game once with `texrep_dump`, plays to the screens being modded, and quits.
3. Use `index.tsv` to find textures by size/format; edit or upscale those PNGs elsewhere.
4. Copy only changed PNGs into `textures/` with identical names. Add a `pack.toml` if the art lacks alpha (`alpha = "original"`).
5. Run `scripts/validate_mod.py`, install the mod, start the game, confirm the pack appears on the MODS page and the log.
6. If a texture is not replaced: check the name (and palette suffix for P8), that it is not on the not-replaceable list, that the mod is on, and try `RECOMP_DEBUG=texpack_log`.
