---
name: takedawn-mods
description: Create, scaffold, validate and debug mods for Takedawn, the unofficial native static-recompilation port of Burnout 3 Takedown (github.com/xenophobentx/takedawn). Covers mod folders (TAKEDAWN_MODS, the default mods folder), mod.toml manifests, replacing disc files such as Tracks/US/C3_V1/static.dat, texture packs (hash-named PNGs, pack.toml), mod-list.toml, the MODS page and "[MOD]" log lines. Use this skill whenever the user mentions Takedawn mods, a Burnout 3 mod folder, replacing or retexturing Burnout 3 / Takedawn game files, texture packs or texrep_dump for Burnout 3, or wants a mod.toml, even if they never say "skill" or name the doc.
---

# Takedawn mods

Takedawn runs the original Xbox *Burnout 3: Takedown* as a native program. Its mod system is a **file overlay**: the game looks for each file it opens in the mod folders first and falls back to the disc's copy. Nothing is written to the game data, and switching a mod off restores the original.

Source of truth: `docs/mod-folders.md` in the Takedawn repo (`https://raw.githubusercontent.com/xenophobentx/takedawn/main/docs/mod-folders.md`). This skill is a distilled snapshot. If the user reports behaviour that disagrees with it, or asks about something not covered here, fetch the current doc (bash `curl` to raw.githubusercontent.com works) before answering.

## What mods can and cannot do

Set expectations first, because most wrong requests come from assuming more power than exists:

- **Can:** replace a file the game already loads (a track's `static.dat` with its textures/props, a menu file, a race's data), and replace individual textures via a texture pack (each side up to 8192 pixels and at most 33,554,432 pixels in total, so 8192x4096 is fine but 8192x8192 is not).
- **Cannot:** add new tracks, cars or menu entries; run code (nothing in a mod folder is executed, the game only reads it); change a replaced file's format limits. A replaced file keeps the size its format allows, so to show a texture larger than the original use a texture pack, not a file swap.
- **Not validated by the game:** the game's own loaders read the replacement. A wrong or damaged file shows garbage, the magenta missing-texture colour, stalls or crashes. Replacements must be made from the same file on the **NTSC-U Xbox disc** that Takedawn installs (manifest `81dc20fd647fb0b1`).

## Choose the mod shape

| Goal | Shape |
|---|---|
| Swap one or more disc files | `files/` mirroring the disc layout |
| Re-skin textures (HD art, recolours) | `textures/` folder of PNGs named by texture hash |
| Both | One mod with `files/` and `textures/` |
| Quick local experiment | Loose files in a mod folder, no `mod.toml` |

Prefer an **installed mod** (own subfolder + `mod.toml`) for anything the user will keep or share: it appears on the in-game MODS page, can be toggled, has a stable id for ordering, and is reported in conflict logs. Loose files work but cannot be toggled and always load before installed mods.

## Workflow

1. **Clarify the goal**: which files or textures, and which platform the user tests on (this decides where the mod goes, see "Installing").
2. **Scaffold**: `python scripts/modtool.py init <mods-folder>/<subfolder> --id <author.mod-name> --name "Display Name" --kind files|textures|both`. It writes `mod.toml` and the empty `files/` and/or `textures/` skeleton. Do this instead of hand-writing the manifest; the manifest rules are strict.
3. **Populate**:
   - File replacements: put each file at the same relative path as on the disc under `files/`, e.g. `files/Tracks/US/C3_V1/static.dat`. Read `references/layout-and-limits.md` for the path rules.
   - Texture packs: the user must generate the names by dumping from the running game; Claude cannot compute texture hashes. Read `references/texture-packs.md` for the dump command and pack format.
4. **Validate**: `python scripts/modtool.py validate <mod-or-mods-folder>`. It checks the manifest against the format rules, path rules, case collisions, links, PNG names/sizes, and `pack.toml`. The PNG check is structural only (signature, header, dimensions, alpha flag): it does not decode the image or verify chunk checksums, so a PNG that passes can still fail to load in the game. Re-save suspect files with an image tool and confirm the texture changes in game. Fix everything it reports as ERROR; WARN items are things the game tolerates but you probably do not want.
5. **Package (optional)**: `python scripts/modtool.py package <mod-subfolder> --output <mod-name>.zip`. This validates first (errors block it), then zips only `mod.toml`, `files/` and the texture PNGs/`pack.toml` the game actually reads, with the mod folder as the single top-level folder. Anything left out (stray notes, misnamed PNGs) is listed so nothing disappears silently. Keep private copyrighted game assets out of redistributed ZIPs: the tool cannot tell a modified disc file from original content.
6. **Install and enable** (below), start the game, check the log.
7. **Debug** using the log lines in "Checking it works".

## mod.toml

Located at `<mod>/mod.toml` (lower case on every OS; `MOD.TOML` is not a manifest). UTF-8, at most 8 KiB. Only these top-level keys are read, all strings:

```toml
id = "example.car-pack"        # required: 1-64 of a-z 0-9 . _ -, starting with a letter or digit
name = "Example Car Pack"      # required, up to 128 bytes
version = "1.0.0"              # optional, up to 32 of A-Z a-z 0-9 . + -, starting with a letter or digit
author = "Someone"             # optional, up to 128 bytes
description = "What it does."  # optional, up to 1024 bytes
```

Things that make a mod **invalid** (it is listed in the log and replaces nothing):

- missing `id` or `name`; a duplicate key; a known key that is not a string (including a table like `[version]`); a `\u0000` escape anywhere.
- Any TOML construct outside the supported subset, **anywhere in the file, under any key**: inline tables (`a = { b = 1 }`), arrays of tables (`[[a]]`), nested arrays, dates/times, multi-line strings (`"""`).
- Control characters, line breaks, Unicode line/paragraph separators or bidi-control marks in `name`, `author` or `description`.
- `mod.toml` or the mod's subfolder or `files` folder being a link/junction, `mod.toml` not a regular file, or `files` and `Files` both present.
- An `id` shared with another mod: **both** are refused.

Unknown extra keys and tables written in the supported subset are ignored, so forward-compatible manifests are fine. The `id` also fixes load order (byte order), not the folder name, so pick ids deliberately: `a.mod` loads and wins before `b.mod`.

## Layout

```
MyMods/                              <- a folder named in TAKEDAWN_MODS, or the default mods folder
    Tracks/US/C3_V1/static.dat       <- loose file (works, no toggle)
    car-pack/
        mod.toml
        files/Tracks/US/C3_V1/static.dat
        textures/
            pack.toml                <- optional
            7f43ae6699b33558.png
    sound-pack/
        mod.toml
        files/Sound/...
```

Only subfolders **one level** below a mod folder are checked for `mod.toml`. At most 64 mods are taken per run and a folder with more than 1024 entries is not searched.

## Installing

The game reads mods at start; every change (new mod, edited file, toggled mod) takes effect on the **next start**.

| Platform | Default mods folder (read automatically if it exists) |
|---|---|
| Linux / Steam Deck | `~/.local/share/takedawn/mods` |
| macOS | `~/Library/Application Support/Takedawn/mods` |
| Windows | `%APPDATA%\Takedawn\mods` |
| Portable mode (Windows) | `data/mods` next to the program |
| Android | `mods` in the app's files folder: `/sdcard/Android/data/io.github.xenophobentx.takedawn/files/mods` (via adb or USB; no permission needed) |

Create the folder if missing; each mod gets its own subfolder.

`TAKEDAWN_MODS` names **additional** folders, read **before** the default one, separated by `;` on every OS (not `:`), up to eight. First folder wins on a duplicate file. Setting it empty (`TAKEDAWN_MODS=`) turns the default folder off. Relative paths resolve from where the game starts.

Per-platform ways to set it:

- Windows (cmd): `set TAKEDAWN_MODS=D:\Mods\A;D:\Mods\B` then run `Takedawn.exe`.
- Linux: `TAKEDAWN_MODS="$HOME/takedawn-mods/MyMod" ./burnout3`, or a `TAKEDAWN_MODS=...` line in `launch.env` in the install root for the installer's launcher.
- Steam Deck (Game Mode has no shell): Properties → Launch Options: `TAKEDAWN_MODS="/home/deck/takedawn-mods/MyMod" %command%`. Keep the folder in the home folder or SD card, not the game's install folder. The default folder needs no variable at all, which is usually simpler.
- macOS: Finder/Dock launches get no shell variables, so either use the default folder or start `/Applications/Takedawn.app/Contents/MacOS/Takedawn` from Terminal with the variable set. Never put mods inside the `.app` bundle (it breaks the code-signing seal). Desktop/Documents/Downloads may need Terminal granted access.
- Android: use the default `mods` folder; extra folders go in a `TAKEDAWN_MODS=` line in `env.txt` in the same files folder (only folders the app may read).

### Turning mods on and off

Every installed mod is on unless `mod-list.toml` (beside `settings.toml`, in the save folder if none) lists it:

```toml
disabled = ["example.car-pack", "example.sound-pack"]
```

Normally the user toggles mods in the game: **Takedawn settings (F1, or Back+Start) → Mods tab** (saves immediately), or the game's own **Settings menu → MODS** page (press A on APPLY to save). Both show the same state. To choose between two mods that supply the same file, switch one off; the order itself is fixed. `TAKEDAWN_MOD_LIST=<file>` points at another list (empty value: no list, all on). `TAKEDAWN_MODS_MENU=0` hides the MODS page.

## Checking it works

At every start the log lists folders and mods (stderr; `RECOMP_STDIO_LOG=<file>` writes it to a file; Android: `takedawn.log` in the files folder, or logcat tag `takedawn`):

```
[MOD] folder 1: D:\Mods\MyMod
[MOD] ignored (not a folder): D:\Mods\Typo
[MOD] mod example.car-pack 1.0.0: D:\Mods\MyMod\car-pack
[MOD] mod ignored (mod.toml: id is missing): D:\Mods\MyMod\broken
[MOD] conflict: tracks/us/c3_v1/static.dat: mod example.car-pack over mod example.other-pack, folder 2
```

Turn on diagnostic logging (settings → Advanced → Diagnostic logging, then restart, or `RECOMP_LOG_DIAG=1`) to also get one line per replaced file:
`[MOD] D:\tracks\US\C3_V1\static.dat -> <host path of your file>`. If the file the user expects is not in that list, the replacement is not being found: re-check path spelling, that the mod is on, and `references/layout-and-limits.md`.

Quick triage:

| Symptom | Likely cause |
|---|---|
| Nothing changes, no `[MOD]` lines | No mod folder: default folder missing, or `TAKEDAWN_MODS=` set empty |
| `ignored (not a folder)` | Typo or non-existent path (Windows: network shares and `\\?\` paths are ignored) |
| `mod ignored (mod.toml: ...)` | Manifest invalid; run `modtool.py validate` |
| Mod listed `(off)` | It is in `mod-list.toml` `disabled` |
| Mod present, file never listed with diagnostic logging | Wrong relative path/case collision/refused path (link, bad characters, too long) |
| MODS line missing in the game's Settings | Generated code predates the MODS marks (no `regen.sh` after update), or `TAKEDAWN_MODS_MENU=0`, or no mod folder; the Takedawn settings Mods tab still works |
| Garbage, magenta, stall or crash | Replacement is not a valid file for that slot of the NTSC-U disc |

## Hard rules to follow when helping

- **Never distribute or ask for game data.** Dumped textures and disc files are the game's own copyrighted pictures: the doc says to keep them on the user's machine. Help users build mods that carry only their own modified/new content; do not offer to host, upload or share extracted disc files, and do not tell users to attach them to issues.
- Do not claim a mod can add tracks, cars, menu items or executable behaviour.
- Do not invent texture hashes or disc paths. Hashes come from `texrep_dump`; disc paths come from the user's own install or the doc.
- Keep mod folders on a local, case-consistent path with plain ASCII names below the mod root (details in `references/layout-and-limits.md`).
- Always tell the user a restart is needed after changes.

## Bundled resources

- `scripts/modtool.py`: unified `init`, `validate` and `package` CLI; preferred for everyday use.
- `scripts/scaffold_mod.py`: create a new installed-mod skeleton with a valid `mod.toml` (standalone legacy interface).
- `scripts/validate_mod.py`: lint a mod, or a whole mods folder, against the documented rules (standalone interface; stdlib only, Python 3.11+).
- `tests/test_modtool.py`: regression tests (`python -m unittest discover -s tests`) covering scaffold, manifests, duplicate IDs, path and link rules, PNG problems, case-variant folders, and archive safety.
- `README.md`: quick-start commands.
- `references/layout-and-limits.md`: path-refusal rules, case handling, ordering/limits, long-path and Windows specifics.
- `references/texture-packs.md`: pack format, naming, dumping with `texrep_dump`, alpha/compress settings, memory and cache behaviour, debug switches.
