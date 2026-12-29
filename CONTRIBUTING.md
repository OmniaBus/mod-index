# Submitting a package to the mod index

This guide is for modders who want their OmniaBus package listed in the in-game mod browser.
The rules behind it are in [POLICY.md](POLICY.md) and [ADR 0015][adr0015].

In short: **your package stays in your own GitHub repository.** You publish a release with
the package archive there; the index only records *which* release (repository, tag, commit)
and the archive's sha256. After review, the archive is mirrored to
`cdn-mods.omniabus.org` and offered to players.

## 1. Prepare the package

- Today the index lists **vehicles of kind `bus`** (package format: [ADR 0013][adr0013],
  [`docs/formats/bus-package-v0.md`][busformat]). A complete example:
  [OmniaBus/bus-linz-ag][linz].
- `package.toml` at the package root needs at least `format_version`, `id`, `name`,
  `version`, `type = "vehicle"`, `kind = "bus"`, `license`, `authors` and `definition`.
  Recommended: `description`, `homepage`, `repository`, `game_version` (e.g. `">=0.1"`).
- **Id:** `<publisher>.<name>`, lowercase letters, digits, `-` and `_`, e.g.
  `jane.citaro-g`. Your first listing creates the namespace `jane` and binds it to your
  GitHub account (or organisation); later versions must come from a repository of that
  account. Pick a publisher name that is yours — not the name of an operator, manufacturer or
  another modder.
- **Version:** SemVer `MAJOR.MINOR.PATCH` (optionally `-pre.1`), no `+build`. A listed version
  can never change; fixes are new versions.
- **Licence:** an SPDX expression in `license`, with the licence texts in the archive
  (`LICENSE`, `LICENSES/*.txt`). Allowed: OSI licences or CC0-1.0 for Lua code (required if
  you ship scripts); CC0-1.0, CC-BY-3.0/4.0, CC-BY-SA-3.0/4.0 for models, textures and other
  assets; ODbL-1.0 for OpenStreetMap-derived data. **No NonCommercial (NC) or NoDerivatives
  (ND) licences.** Example: `license = "CC-BY-SA-4.0 AND MIT"`.
- **Files:** only `.toml`, `.lua`, `.glb`, `.png`, `.jpg`/`.jpeg`, `.webp`, `.wav`, `.md`, `.txt`
  and licence/readme files (`LICENSE`, `README`, `CREDITS`, `NOTICE`, `AUTHORS`, `COPYING`; with
  no suffix, `.txt`/`.md`, or an SPDX id tail like `LICENSE-GPL-3.0-or-later` — so name the
  GNU `COPYING.LESSER` file `COPYING.LESSER.txt` or `COPYING-LESSER`). No
  Godot resources, no executables, no nested archives, no Lua bytecode, no symlinks. Images
  in the model: PNG, JPEG or WebP (no KTX2). Sounds: WAV only, at most 8 MiB per file (export
  Ogg or MP3 as WAV; recording guide in the game's `docs/formats/bus-package-v0.md`).
  Limits: 256 MiB per archive, 512 MiB unpacked, 2000 files, 256 KiB per Lua script
  ([`policy/limits.toml`](policy/limits.toml)).
- **Lua scripts** may only use the script API (ADR 0013): the safe standard functions
  (`math`, `string`, `table`, `utf8`, `pairs`, `pcall`, …) and the game's `vehicle`, `timer`
  and `omnia`. `io`, `os`, `debug`, `load`, `require`, `dofile` and friends do not exist in
  the sandbox; a script that reads them is refused.
- Dependencies (none needed for buses today): `[dependencies]` with Cargo-style
  requirements, e.g. `"jane.sounds" = "^1.2"`. They must already be listed.

## 2. Check it like the index does

Add the game's reusable check to your repository's CI (it builds the game and loads your
package headless with `--check-package`):

```yaml
# .github/workflows/check.yml
on: [push, pull_request]
jobs:
  check:
    uses: OmniaBus/omniabus/.github/workflows/check-package.yml@main
```

Locally, with a checkout of [OmniaBus/omniabus][game] and Godot 4.7.2:

```sh
python3 omniabus/tools/validate_bus_package.py path/to/package
godot --headless --path omniabus/game --import
godot --headless --path omniabus/game -- --check-package path/to/package
```

and with this repository (archive rules, licence, Lua API; needs `luac5.4`):

```sh
python3 tools/omnia_index.py pack path/to/package --out-dir /tmp/out --tag v1.0.0
python3 tools/omnia_index.py check-archive /tmp/out/<id>-1.0.0.zip --luac luac5.4
```

## 3. Release it

1. Tag the commit `v<version>` (exactly the `version` of `package.toml`, e.g. `v1.0.0`).
2. Create a GitHub release on that tag with **one** asset named **`<id>-<version>.zip`**
   (e.g. `jane.citaro-g-1.0.0.zip`): `package.toml` at the zip root (no wrapping folder),
   real file contents (if you use Git LFS, check out with LFS before packing — no pointer
   files).
3. Easiest: let CI pack and attach it with the index's action — see
   [`examples/package-release.yml`](examples/package-release.yml). It produces a
   reproducible archive and runs the same checks as the index.

Do not replace or re-upload an asset after submitting: the index pins its sha256, and a
changed asset fails verification.

### A compliant archive

The game's installer reads the archive strictly, and the index refuses everything it would
refuse:

- **No archive comment** — the end record must be the last 22 bytes of the file.
- **No ZIP64** — no file of 4 GiB or more, at most 65535 entries (well above the limits).
  The check scans the last 64 KiB for the ZIP64 signatures, like the game; in the rare case
  that file data happens to contain them, change the file order or compression.
- **Nothing between the central directory and the end record**, and every local header
  must match its central directory entry (name, compression method, sizes).
- **Portable ASCII names**: every path segment matches `^[A-Za-z0-9._+-][A-Za-z0-9._+ -]*$`
  (letters, digits, `.` `_` `+` `-`, and spaces inside a name; no segment starts with a space
  or ends in a space or `.`). Non-ASCII names — `ü`, `ß`, `u` + a combining mark from macOS
  tools — are refused rather than normalised, because Unicode case folding differs between
  file systems.
- **No Windows reserved names**: `CON`, `PRN`, `AUX`, `NUL`, `COM0`–`COM9`, `LPT0`–`LPT9`,
  `CONIN$`, `CONOUT$` as the part before the first `.`, also with spaces before the extension
  (`PRN .txt`).
- **No names that collide on case-insensitive file systems** (`Door.png` and `door.png`).
- **A plain end record**: disk numbers 0, the entry counts of the end record equal each other
  and the entries of the central directory.
- Only stored or deflated entries, regular files, no encryption.

The safe way is the packer of this repository — it writes exactly such archives,
reproducibly (same input, same sha256), and checks them:

```sh
python3 tools/omnia_index.py pack path/to/package --out-dir /tmp/out --tag v1.0.0
```

Python's `zipfile` also produces compliant archives as long as you add no comment and the
names are fine. Other archivers may add comments, Unicode-path extra fields or ZIP64
records; avoid the macOS Finder's *Compress* (it adds `__MACOSX/` and `.DS_Store` entries
and may store decomposed names). Whatever you use, run `check-archive` on the result:

```sh
python3 tools/omnia_index.py check-archive <id>-<version>.zip --luac luac5.4
```

## 4. Submit it

**By hand** (always works; today the way to go, while the index bot is not set up): generate
the entry with the tools of this repository and open a pull request with just that file:

```sh
export GITHUB_TOKEN=...   # any token; raises the GitHub API rate limit
python3 tools/omnia_index.py fetch --repo https://github.com/jane/citaro-g --tag v1.0.0 --out-dir /tmp/rel
python3 tools/omnia_index.py entry /tmp/rel/jane.citaro-g-1.0.0.zip --source /tmp/rel/source.json --root . --luac luac5.4
# -> packages/jane/jane.citaro-g/1.0.0.json
```

**Issue form** — *Issues → New issue → List a package release* with your repository URL and
the release tag. The index helper downloads the asset, checks it and (once the index bot
is set up) opens the pull request with the generated entry; until then it only reports the
check result on the issue and a maintainer commits the entry. Only the repository owner
(or a public member of the owning organisation) can request a listing.

A first listing of a new publisher also needs `namespaces/<publisher>.toml` (maintainers
add it in review; see [`namespaces/omniabus.toml`](namespaces/omniabus.toml)).

**New versions** of a listed package: publish the release; the hourly poll of listed
repositories opens the pull request (once enabled — until then the manual way or the issue
form).

Never edit generated entry fields by hand: CI regenerates the entry from the release and
rejects any difference.

## 5. Review

Every entry pull request runs the `validate` checks (entry, release verification, archive
rules, licence, Lua API, the game's validator and headless load test) and needs a review
by an index reviewer who is not an author of the package. The reviewer reads the file list
and the full Lua sources in the check summary and looks at what CI cannot judge: licence
and authorship plausibility, names, content. First listings and new namespaces need a
maintainer. After the merge, the `publish` workflow mirrors the archive and updates the
index; players see it at the next index refresh.

## Yanking a broken release

If a listed version is broken, open a pull request that adds a `yanked` notice to its
entry (the only field that may change):

```json
"yanked": { "reason": "Doors do not open with game 0.2", "date": "2026-12-04T12:00:00Z" }
```

A yanked version is no longer offered for new installs; players who have it installed, and
maps or multiplayer sessions pinned to it, keep working. Remove the field again to un-yank.
Legal or security removals (**withdrawals**) are done by maintainers only — see
[POLICY.md](POLICY.md). Report security problems privately (*Security → Report a
vulnerability*).

[adr0013]: https://github.com/OmniaBus/omniabus/blob/main/docs/decisions/0013-bus-package-format.md
[adr0015]: https://github.com/OmniaBus/omniabus/blob/main/docs/decisions/0015-package-format-and-mod-index.md
[busformat]: https://github.com/OmniaBus/omniabus/blob/main/docs/formats/bus-package-v0.md
[game]: https://github.com/OmniaBus/omniabus
[linz]: https://github.com/OmniaBus/bus-linz-ag
