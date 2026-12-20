#!/usr/bin/env python3
"""Fetch the CC0 surface textures the site look's photoreal materials use (Poly Haven).

Run this on your own machine (this repo never commits texture files):
  python3 tools/media/fetch_look_textures.py            # download what is missing
  python3 tools/media/fetch_look_textures.py --dry-run  # list what would be fetched

Reads unreal/StarshipLanding/Content/Data/LookTextures.json. For each slot it asks the Poly Haven API for the
first candidate asset that exists, downloads its 2k diffuse, roughness and DirectX normal JPGs into
unreal/ExternalMedia/textures/look/<slot>/ (git-ignored), and writes fetched.json there with the asset id,
licence and source page for each slot (the credits). tools/unreal/build_look_materials.py imports them when
present. Poly Haven assets are CC0 1.0, so no attribution is required; the game credits them anyway.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SPEC = REPO / "unreal" / "StarshipLanding" / "Content" / "Data" / "LookTextures.json"
OUT = REPO / "unreal" / "ExternalMedia" / "textures" / "look"
USER_AGENT = "StarshipLandingLookTextures/1.0 (personal game project)"


def load_spec(path: Path = SPEC) -> dict:
    return json.loads(path.read_text())


def local_paths(slot: str, out: Path = OUT) -> dict[str, Path]:
    """Where each map of a slot lives on disk; build_look_materials.py reads the same names."""
    return {kind: out / slot / f"{slot}_{kind}.jpg" for kind in ("diffuse", "roughness", "normal")}


def _get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def pick_urls(files: dict, spec: dict) -> dict[str, str] | None:
    """From a Poly Haven /files/{id} answer, the 2k JPG url of each map, or None if one is missing."""
    res = spec.get("resolution", "2k")
    urls = {}
    for kind, key in spec["maps"].items():
        try:
            urls[kind] = files[key][res]["jpg"]["url"]
        except (KeyError, TypeError):
            return None
    return urls


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    tmp = dest.with_suffix(".part")
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 16):
            f.write(chunk)
    tmp.replace(dest)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    spec = load_spec()
    api = spec["source"]["api"]
    fetched: dict[str, dict] = {}
    for slot, info in spec["slots"].items():
        paths = local_paths(slot)
        chosen = None
        for asset in info["candidates"]:
            try:
                urls = pick_urls(_get_json(api.format(id=asset)), spec)
            except (urllib.error.URLError, json.JSONDecodeError) as e:
                print(f"  {slot}: {asset} not available ({e})")
                continue
            if urls:
                chosen = (asset, urls)
                break
        if not chosen:
            print(f"! {slot}: no candidate available; its material builds untextured")
            continue
        asset, urls = chosen
        for kind, url in urls.items():
            if paths[kind].exists():
                continue
            print(f"  {slot}: {kind} <- {url}")
            if not args.dry_run:
                _download(url, paths[kind])
        fetched[slot] = {"asset": asset, "license": spec["source"]["license"],
                         "page": f"{spec['source']['site']}/a/{asset}", "tileM": info["tileM"]}
        print(f"ok {slot}: {asset}")
    if not args.dry_run:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "fetched.json").write_text(json.dumps(fetched, indent=2) + "\n")
    return 0 if fetched else 1


if __name__ == "__main__":
    sys.exit(main())
