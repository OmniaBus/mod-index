# mod-index

Central index of OmniaBus mod releases ([ADR 0015][adr0015], CDN per [ADR 0016][adr0016]).

Every package lives in its author's own repository and is released there as one
`<id>-<version>.zip` asset. This repository only holds **entries** that point at those
releases (repository, tag, commit, archive sha256). After review and merge, the `publish`
workflow copies each archive to the CDN by its hash and writes the compact index the game's
mod browser reads:

| What | URL |
|------|-----|
| Index (unsigned in phase 1: sha256 + HTTPS) | `https://cdn-mods.omniabus.org/v0/index.json` |
| Archives (content-addressed, immutable) | `https://cdn-mods.omniabus.org/v0/packages/<sha256>.zip` |

The formats the game reads are defined in the game repository:
[`docs/formats/mod-index-v0/`][formats] (`index.schema.json`, `entry.schema.json`,
`package-manifest.schema.json`).

**Modders:** see [CONTRIBUTING.md](CONTRIBUTING.md) — how to prepare, release and submit a
package. Listing rules: [POLICY.md](POLICY.md).

## Layout

| Path | Purpose |
|------|---------|
| `packages/<publisher>/<id>/<version>.json` | One entry per package version (generated, never hand-edited except `yanked`) |
| `withdrawals/<publisher>/<id>/<version>.json` | Withdrawal notices `{reason, date}` (maintainers only, final) |
| `namespaces/<publisher>.toml` | Which GitHub accounts may publish `<publisher>.*` |
| `policy/licenses.toml`, `policy/limits.toml` | Licence allow-list, size limits, file and package types |
| `tools/omnia_index.py` | Pack, check, fetch, generate/verify entries, build the index, mirror (stdlib only) |
| `tools/test_omnia_index.py` | Unit tests (`python3 -m unittest discover -s tools -p 'test_*.py'`) |
| `tools/sync_vectors.py` | Sync/check the vendored archive vectors (`tests/fixtures/archives/`, a copy of the game's `vectors.json` pinned to an omniabus commit) |
| `tools/test_vectors.py` | Runs every shared archive vector against the archive validator |
| `.github/workflows/validate.yml` | Checks of every pull request (no secrets) |
| `.github/workflows/publish.yml` | After merge: archives to the CDN by hash, then `v0/index.json` |
| `.github/workflows/index-helper.yml` | Release → entry → pull request (dispatch, issue form, poll) |
| `.github/workflows/poll-releases.yml` | Hourly: new releases of listed repositories (off until enabled) |
| `action/action.yml` | Reusable action for package repositories (pack, check, attach to the release) |
| `examples/package-release.yml` | Release workflow for a package repository |

## What the checks do

`validate` runs on every pull request with a read-only token and no secrets:

- **entries** — with the tools and policy of the *base* commit: every entry matches the
  schema (mirrored in `omnia_index.py`), the path matches id and version, the publisher
  namespace exists and the repository owner (by numeric account id) may publish under it,
  published entries are unchanged except `yanked`, nothing is deleted, withdrawals are
  final, dependencies resolve to listed non-yanked versions. Each **new** entry is verified
  against its release: the release is downloaded again (tag → commit, asset name, size cap),
  the **sha256 and size must equal the entry**, the archive passes the safety rules (safe
  paths, regular files, file-type allow-list = the game installer's, size and compression
  limits, glTF JSON limits), the licence expression is on the allow-list (a code licence is
  required when Lua is present; no NC/ND), and every Lua script is parsed with `luac5.4`,
  its globals checked against the sandbox API (no `io`, `os`, `debug`, `load`, `require`, …).
  The step summary lists every file and the full Lua sources for the reviewer; the artifact
  `index-preview` holds the `index.json` this pull request would publish.
- **type validation** — `vehicle`/`bus` packages go through the game's
  `tools/validate_bus_package.py` (JSON Schemas, ADR 0013); unknown types fail.
- **load test** — every new archive goes through the game's reusable workflow
  `OmniaBus/omniabus/.github/workflows/check-package.yml` (game built from source at
  `GAME_REF`, default `main`): unpacked with the installer's rules, then
  `--check-package` loads the model, the definition and the Lua scripts inside the sandbox.
  Yank-only pull requests are not load-tested (a broken release must stay yankable).
- **tools** — the unit tests, including the schema tests against the game's format files.

## Publishing and dry runs

`publish` runs on pushes to `main` that touch entries, withdrawals, namespaces or policy,
weekly, and by hand. It needs the CDN credentials of the `publish` environment (below).
**Without any of them it does not fail:** it posts a notice and runs as a **dry run** — entries checked, every archive downloaded and verified, the
index built, nothing uploaded or deleted. The would-be `index.json` and a list of the CDN
changes are attached as the artifact **`index-dry-run`**. A dry run can also be requested
with *Actions → publish → Run workflow → dry-run*. A **partial** configuration (some of the
five variables/secrets set, others missing) fails the run with the missing names, so a typo
can never silently stop publishing or withdrawals.

Locally:

```sh
python3 tools/omnia_index.py check-entries --root .
python3 tools/omnia_index.py build-index --root . --out /tmp/index.json
GITHUB_TOKEN=... python3 tools/omnia_index.py verify-entry \
  packages/omniabus/omniabus.bus-linz-ag/0.1.0.json --root . --download /tmp/dl --luac luac5.4
```

## Maintainer setup

Steps that need an owner of the `OmniaBus` organisation. Until they are done, pull request
checks work, `publish` dry-runs, and the index helper checks a requested release but opens
no pull request (a warning, plus a comment on the listing-request issue; the checked entry is
an artifact of the run). Entries can be added by hand-made pull requests: generate them with
`omnia_index.py fetch` + `entry` (CONTRIBUTING.md).

1. **Cloudflare R2 (CDN, ADR 0016).**
   1. R2 → create bucket **`omniabus-mods`**.
   2. Bucket → Settings → Custom domains → connect **`cdn-mods.omniabus.org`** (the zone is
      already on Cloudflare). Leave the `r2.dev` public URL disabled.
   3. R2 → *Manage R2 API tokens* → **Create API token**: permission **Object Read &
      Write**, *Apply to specific buckets only* → `omniabus-mods`, TTL as you like (renew
      before it expires). Note the **Access Key ID**, the **Secret Access Key** and the
      **S3 endpoint** `https://<account-id>.r2.cloudflarestorage.com`. The token must not
      have access to the world bucket (`omniabus-cdn`) or account-level admin rights.
      Object Read & Write is enough: `publish` never creates or checks the bucket
      (rclone's `no_check_bucket`).
2. **GitHub environment `publish`** (*Settings → Environments → New environment*):
   - Deployment branches and tags: **Selected branches → `main`** only.
   - Optional: required reviewers (then every publish waits for an approval).
   - Environment **variables**: `CDN_PROVIDER` = `Cloudflare`, `CDN_ENDPOINT` = the S3
     endpoint above, `CDN_BUCKET` = `omniabus-mods`.
   - Environment **secrets**: `CDN_ACCESS_KEY_ID`, `CDN_SECRET_ACCESS_KEY`.
   - **No repository-level secrets** in this repository: pull requests from branches of this
     repository (the index bot's) could read them.
   - Then *Actions → publish → Run workflow* (without dry-run) once and check
     `https://cdn-mods.omniabus.org/v0/index.json`.
3. **Teams and labels:** teams `index-maintainers` and `index-reviewers` in the
   organisation (used by `.github/CODEOWNERS`); labels `listing-request`, `report`.
4. **Ruleset on `main`** (*Settings → Rules → Rulesets → New branch ruleset*, target the
   default branch, enforcement active):
   - restrict deletions, block force pushes;
   - require a pull request, 1 approval, **require review from Code Owners**, dismiss stale
     approvals on new commits;
   - require status checks: **`entries`**, **`tools`**, **`load test`** (all from
     `validate`), branches up to date;
   - no bypass list (not even the index bot).
5. **Actions settings** (*Settings → Actions → General*): workflow permissions **read
   repository contents** (default token read-only); fork pull request workflows: **require
   approval for all outside collaborators**. *Settings → Code security*: private
   vulnerability reporting **on**.
6. **Index bot (optional, later):** a GitHub App `omniabus-index-bot` installed only on
   `mod-index` with permissions contents (write), pull requests (write), issues (write),
   metadata (read). Environment **`index-bot`** (deployment branches: `main`) with variable
   `INDEX_BOT_APP_ID` and secret `INDEX_BOT_PRIVATE_KEY`. Then set the **repository
   variable** `INDEX_POLL` = `true` to turn on the hourly poll of listed repositories.
7. **Optional variables:** `GAME_REF` (repository variable) selects the omniabus branch, tag
   or commit whose validators and game build the checks use (default `main`). The load
   test's workflow file itself is always `check-package.yml@main` (a `uses:` reference
   cannot come from a variable); pin it to a commit in `validate.yml` if `main` of the game
   should no longer be trusted implicitly.

## Licence

Entries, policy, documentation and tools in this repository: [CC0-1.0](LICENSE). The listed
packages keep their own licences.

[adr0015]: https://github.com/OmniaBus/omniabus/blob/main/docs/decisions/0015-package-format-and-mod-index.md
[adr0016]: https://github.com/OmniaBus/omniabus/blob/main/docs/decisions/0016-content-delivery.md
[formats]: https://github.com/OmniaBus/omniabus/tree/main/docs/formats/mod-index-v0
