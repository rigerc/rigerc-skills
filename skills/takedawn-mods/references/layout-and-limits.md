# Layout, ordering and refusal rules

Read this when a replacement file is not being picked up, when choosing paths and names, or when several mods supply the same file. Source: `docs/mod-folders.md` ("Layout", "Installed mods", "What is refused").

## Contents
- Mirroring the disc
- Case handling
- Which file wins
- Limits
- When the disc's file is read instead (refusals)
- Folder-path rules
- What is not checked
- Trust model

## Mirroring the disc

A mod folder mirrors the disc. To replace `Tracks\US\C3_V1\static.dat`, the mod holds `files/Tracks/US/C3_V1/static.dat` (or `Tracks/US/C3_V1/static.dat` directly in a mod folder as a loose file). Use forward slashes in docs and scripts; they are the same on every OS.

Disc files are matched as the game opens them via `D:\` or `\Device\CdRom0\` paths. A file the mod folder does not have is read from the disc.

## Case handling

Names match without regard to case, as on the disc (the game itself asks for some files in a different case than the disc has).

On volumes that do not fold case (Linux, Steam Deck ext4, case-sensitive macOS volumes), each path part is taken as the game writes it if the folder has it, else the one entry differing only in case.

If a folder has two or more entries that differ only in case (`Data` and `DATA`) and **none** is spelled as the game asks, that file is refused and the disc's is used (logged once). Give every name exactly one spelling.

## Which file wins

When several places have the same file:

1. Folders in `TAKEDAWN_MODS` order (first named wins).
2. Within a folder: its loose files first, then its installed mods in order of `id` (byte order: `a.mod` before `b.mod`). The subfolder's name plays no part.
3. The default mods folder is read after `TAKEDAWN_MODS` folders. The per-user `generated-mods` folder (written by tools like "Sharper menu pictures") comes after those; `TAKEDAWN_GENERATED_MODS` names another folder, empty turns it off.

Mods that are off take no part. A folder named twice (same path, link, junction or short name) is taken once at its first position but still counts toward the limit of eight.

At start the log lists conflicts (first 32 then a count). Conflicts are computed from mods' file lists; loose-file vs loose-file overlaps and loose files vs a mod without a list are not reported.

## Limits

- 8 folders in `TAKEDAWN_MODS`.
- 64 mods total (valid or not), taken folder by folder, subfolders in byte order; the log names the first one left out.
- A folder with more than 1024 entries is not searched for mods.
- A mod with more than 4096 files, or folders nested more than eight levels below `files`, gets no file list: lookups go to disk instead (slower; logged).
- `mod-list.toml`: at most 256 ids kept; the file must be ≤ 64 KiB and have `disabled` as a list of strings, otherwise every mod stays on and the file is kept as `mod-list.toml.bad` on the next write.
- `mod.toml` ≤ 8 KiB.

## When the disc's file is read instead (refusals)

The replacement is ignored when:

- the folder has no such file, or the name is a folder;
- anything below the mod folder is a link: symlink, and on Windows a junction or any reparse point (the mod folder itself may be reached through links; its full path is resolved once at start);
- the file is not a regular file (pipe, device);
- a path part is `.` or `..`, ends in a dot or a space, or contains a drive, `:`, one of `< > " | ? *`, a control character, or any byte that is not plain ASCII;
- two names in a folder differ only in case and none matches the game's spelling;
- the resulting full host path is too long: more than **255** characters on Windows (the toolkit prefixes `\\?\`) or **259** elsewhere.

A mod whose own folder path is so long that no file below it would fit is invalid. Keep mod folders short (for example `D:\Mods\car-pack`, not deep nested download folders).

These rules are identical on every system so a mod that works on one works on the others. A check on Windows with a short name can therefore catch a problem that a Linux-only test would miss; validate with `scripts/validate_mod.py` regardless of the author's OS.

## Folder-path rules

- The mod folder's own path may contain any letters (an accented user name is fine) on most systems. On Windows the toolkit reads the path in the guest's code page, so such a folder is used by its short 8.3 name; on a volume with short names disabled it is ignored.
- On Windows the folder must be on a drive letter (`C:\...`). Network shares (`\\server\share`) and `\\?\` / `\\.\` paths are ignored.
- Elsewhere a `\` or control character in the folder's path is not allowed.
- A folder that does not exist is ignored (logged as `ignored (not a folder)`).
- A mod's subfolder reached through its short 8.3 name on Windows counts as loose files, not a mod.

## What is not checked

Nothing verifies the replacement is a valid file of its kind. A damaged or mismatched file can make the game draw garbage, show magenta, stall or crash. Replace a file only with one made for the same file of the same disc (NTSC-U, manifest `81dc20fd647fb0b1`) and keep its size unless the format allows otherwise.

Verification coverage in the upstream doc is strongest for a `static.dat` replacement in a Silver Lake (`US/C3_V1`) Single Event race on Windows. Other files in a race are described as "not checked", and Linux/Steam Deck/macOS/Android runs of the game with mod folders are not yet verified end to end. Say so honestly if a user hits trouble outside that path.

## Trust model

The checks run when the game opens a file; there is a small check-then-open window if someone can change the folder while the game runs. A mod folder is trusted as much as the files in it. Nothing in it is executed. Lists of a mod's files are made at start, so files added while the game runs appear from the next start.
