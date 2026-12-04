#!/usr/bin/env python3
"""Vendored archive vectors: sync with, and check against, the game repository.

The game installer (omniabus game/mods/package_archive.gd, tools/fetch_official_packages.py)
and this index's archive validator must accept and refuse exactly the same archives. The shared
cases live upstream in omniabus tests/fixtures/archives/vectors.json; a copy pinned to one
omniabus commit lives in tests/fixtures/archives/ (vectors.json + vectors.pin.json), and
tools/test_vectors.py runs every case against omnia_index.inspect_archive.

  sync_vectors.py sync COMMIT [--from DIR]   copy the file at COMMIT (40 hex digits) and pin it;
                                             DIR = a local omniabus checkout (default: download)
  sync_vectors.py check [--ref REF]          the copy matches its pin; with --ref, also the file
                                             upstream at REF (a commit, or "pinned" for the pin)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "tests" / "fixtures" / "archives"
VECTORS = DIR / "vectors.json"
PIN = DIR / "vectors.pin.json"
REPOSITORY = "OmniaBus/omniabus"
UPSTREAM_PATH = "tests/fixtures/archives/vectors.json"
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
REF_RE = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")
MAX_BYTES = 4 * 1024 * 1024


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(ref: str) -> bytes:
    """The upstream file at `ref` (a commit or a branch), over HTTPS from the public repository."""
    if not REF_RE.fullmatch(ref) or ".." in ref or "//" in ref or ref[0] in "/-" or ref.endswith("/"):
        raise SystemExit(f"bad ref {ref!r}")
    url = f"https://raw.githubusercontent.com/{REPOSITORY}/{ref}/{UPSTREAM_PATH}"
    req = urllib.request.Request(url, headers={"User-Agent": "omniabus-mod-index-sync-vectors"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read(MAX_BYTES + 1)
            break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if attempt == 2:
                raise SystemExit(f"cannot fetch {url}: {e} (network problem, not a content mismatch)")
            time.sleep(2 * (attempt + 1))
    if len(data) > MAX_BYTES:
        raise SystemExit(f"{url}: larger than {MAX_BYTES} bytes")
    return data


def from_checkout(game: Path, commit: str) -> bytes:
    out = subprocess.run(["git", "-C", str(game), "show", f"{commit}:{UPSTREAM_PATH}"],
                         check=True, capture_output=True)
    return out.stdout


def load_pin() -> dict:
    pin = json.loads(PIN.read_text("utf-8"))
    if set(pin) != {"repository", "commit", "path", "sha256"}:
        raise SystemExit(f"{PIN}: expected exactly repository, commit, path, sha256")
    if pin["repository"] != REPOSITORY or pin["path"] != UPSTREAM_PATH or not COMMIT_RE.fullmatch(pin["commit"]):
        raise SystemExit(f"{PIN}: not a pin of {REPOSITORY}:{UPSTREAM_PATH} at a full commit hash")
    return pin


def cmd_sync(commit: str, game: Path | None) -> int:
    if not COMMIT_RE.fullmatch(commit):
        print("COMMIT must be a full 40-digit lowercase hex commit hash", file=sys.stderr)
        return 2
    data = from_checkout(game, commit) if game else download(commit)
    json.loads(data)  # must at least be JSON
    VECTORS.write_bytes(data)
    PIN.write_text(json.dumps({"repository": REPOSITORY, "commit": commit, "path": UPSTREAM_PATH,
                               "sha256": sha256(data)}, indent=2) + "\n", "utf-8")
    print(f"vendored {UPSTREAM_PATH} at {commit} ({sha256(data)})")
    return 0


def cmd_check(ref: str | None) -> int:
    pin = load_pin()
    mine = VECTORS.read_bytes()
    problems = []
    if sha256(mine) != pin["sha256"]:
        problems.append(f"{VECTORS.name} does not match its pin (sha256 {sha256(mine)}, pinned {pin['sha256']}); "
                        "edit it only via sync_vectors.py sync")
    if ref:
        target = pin["commit"] if ref == "pinned" else ref
        upstream = download(target)
        if upstream != mine:
            problems.append(f"{VECTORS.name} differs from upstream at {target} (sha256 {sha256(upstream)}); "
                            "run: tools/sync_vectors.py sync <commit>")
    for p in problems:
        print(f"error: {p}", file=sys.stderr)
    if not problems:
        print(f"ok: vectors match the pin {pin['commit']}" + (f" and upstream {ref}" if ref else ""))
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sync")
    s.add_argument("commit")
    s.add_argument("--from", dest="game", type=Path)
    c = sub.add_parser("check")
    c.add_argument("--ref", help="also compare with upstream at this commit/branch ('pinned' = the pin)")
    a = ap.parse_args(argv)
    return cmd_sync(a.commit, a.game) if a.cmd == "sync" else cmd_check(a.ref)


if __name__ == "__main__":
    sys.exit(main())
