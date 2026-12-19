#!/usr/bin/env python3
r"""Fetch openly licensed media for the Unreal project and write the credits manifest.

Run this on your own PC. Media files go to unreal/ExternalMedia/ (git-ignored) and are never committed.
The manifest unreal/StarshipLanding/Content/Data/MediaManifest.json is metadata only; the in-game
Credits screen (Tab) is built from it. Items with "noncommercial": true (SpaceX Flickr photos are
CC BY-NC 2.0) must not appear in any video you monetise.

Rules enforced here:
  * Only licences in media_sources.json "allowed_licenses" are accepted. Anything else is rejected.
  * Videos are never downloaded: fetch must be "link_only" for every video (SpaceX videos are links only).
  * Licences are re-checked at fetch time where the host exposes them (Flickr page or API, Sketchfab API,
    Wikimedia Commons API). A mismatch rejects the item.

Usage:
  pip install requests
  python tools/media/fetch_media.py                    # verify + download everything allowed
  python tools/media/fetch_media.py --metadata-only    # rewrite the manifest without network access
  python tools/media/fetch_media.py --only model       # just the 3D models (needs SKETCHFAB_API_TOKEN)

Sketchfab models: --only model reads SKETCHFAB_API_TOKEN from the environment (never printed or stored),
calls GET https://api.sketchfab.com/v3/models/{uid}/download with "Authorization: Token ...", and downloads
the glTF zip straight away because its URL expires after 300 s. The two vehicle models are then unzipped and
baked by prepare_sketchfab.py into unreal/ExternalMedia/sketchfab/<folder>/SM_*_prepared.glb, which
tools/unreal/import_vehicles.py imports as /Game/Vehicles/SM_Starship and /Game/Vehicles/SM_SuperHeavy.

Optional environment variables (never commit them):
  FLICKR_API_KEY        uses flickr.photos.getInfo for licence checks instead of scraping the photo page
  SKETCHFAB_API_TOKEN   your Sketchfab API token (sketchfab.com/settings/password); needed to download models
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SOURCES = HERE / "media_sources.json"
OUT_DIR = REPO / "unreal" / "ExternalMedia"
MANIFEST = REPO / "unreal" / "StarshipLanding" / "Content" / "Data" / "MediaManifest.json"
USER_AGENT = "StarshipLandingMediaFetch/1.0 (personal non-commercial game project)"

# Flickr licence ids: https://www.flickr.com/services/api/flickr.photos.licenses.getInfo.html
FLICKR_LICENSES = {
    "0": "All Rights Reserved", "1": "CC BY-NC-SA 2.0", "2": "CC BY-NC 2.0", "3": "CC BY-NC-ND 2.0",
    "4": "CC BY 2.0", "5": "CC BY-SA 2.0", "6": "CC BY-ND 2.0", "7": "No known copyright restrictions",
    "8": "United States Government Work", "9": "CC0 1.0", "10": "Public Domain Mark 1.0",
}


def license_family(text: str) -> str | None:
    """Normalise a licence string to a family in the allow-list vocabulary, or None if not open."""
    t = text.lower().replace("_", "-")
    if "all rights reserved" in t or "standard youtube" in t:
        return None
    if re.search(r"\bnd\b|no-?deriv", t):
        return None  # no-derivatives: we crop, scale and composite, so ND does not fit
    m = re.search(r"cc[ -]?by(-nc)?(-sa)?", t) or re.search(r"licenses/by(-nc)?(-sa)?/", t)
    if m:
        return "CC BY" + ("-NC" if m.group(1) else "") + ("-SA" if m.group(2) else "")
    if "cc attribution" in t or t.strip() == "by":
        return "CC BY"
    if "cc0" in t:
        return "CC0"
    if re.search(r"\bmit\b", t):
        return "MIT"
    if "public domain" in t or "no known copyright" in t:
        return "Public domain"
    if "government work" in t or "us government" in t or "u.s. government" in t:
        return "US Government work"
    if "nasa" in t:
        return "NASA media guidelines"
    return None


def is_noncommercial(text: str) -> bool:
    fam = license_family(text)
    return fam is None or "-NC" in fam


def check_item(item: dict, allowed: list[str]) -> list[str]:
    """Static checks that need no network. Returns a list of problems (empty means OK)."""
    problems = []
    for key in ("id", "kind", "title", "page_url", "license", "credit", "fetch"):
        if not item.get(key):
            problems.append(f"missing {key}")
    if item.get("kind") == "video" and item.get("fetch") != "link_only":
        problems.append("videos are link-only; never download or rehost them")
    if item.get("fetch") == "link_only" and item.get("download_url"):
        problems.append("link_only item must not have a download_url")
    if item.get("fetch") == "download" and not item.get("download_url"):
        problems.append("download item needs download_url")
    if item.get("fetch") == "download":
        fam = license_family(item.get("license", ""))
        if fam is None or fam not in allowed:
            problems.append(f"licence not allowed: {item.get('license')}")
    if is_noncommercial(item.get("license", "")) != bool(item.get("noncommercial")):
        problems.append("noncommercial flag does not match the licence")
    return problems


def _session():
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    return s


def verify_flickr(sess, item: dict) -> str:
    photo_id = item["page_url"].rstrip("/").split("/")[-1]
    key = os.environ.get("FLICKR_API_KEY")
    if key:
        r = sess.get("https://api.flickr.com/services/rest/", params={
            "method": "flickr.photos.getInfo", "api_key": key, "photo_id": photo_id, "format": "json", "nojsoncallback": 1}, timeout=60)
        r.raise_for_status()
        return FLICKR_LICENSES.get(str(r.json()["photo"]["license"]), "unknown")
    html = sess.get(item["page_url"], timeout=60).text
    m = re.search(r"creativecommons\.org/licenses/([a-z-]+)/([\d.]+)", html)
    return f"CC {m.group(1).upper()} {m.group(2)}" if m else "unknown"


def verify_sketchfab(sess, item: dict) -> str:
    r = sess.get(f"https://api.sketchfab.com/v3/models/{item['sketchfab_uid']}", timeout=60)
    r.raise_for_status()
    lic = (r.json().get("license") or {})
    return lic.get("label") or lic.get("slug") or "unknown"


def verify_commons(sess, item: dict) -> str:
    r = sess.get("https://commons.wikimedia.org/w/api.php", params={
        "action": "query", "titles": item["commons_title"], "prop": "imageinfo", "iiprop": "extmetadata|url", "format": "json"}, timeout=60)
    r.raise_for_status()
    page = next(iter(r.json()["query"]["pages"].values()))
    info = page["imageinfo"][0]
    item.setdefault("download_url", info["url"])
    return info["extmetadata"].get("LicenseShortName", {}).get("value", "unknown")


VERIFIERS = {"flickr": verify_flickr, "sketchfab": verify_sketchfab, "commons": verify_commons}


def download(sess, url: str, dest: Path, headers: dict | None = None) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    with sess.get(url, stream=True, timeout=300, headers=headers or {}) as r:
        r.raise_for_status()
        tmp = dest.with_suffix(dest.suffix + ".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                h.update(chunk)
        tmp.replace(dest)
    return h.hexdigest()


def fetch_sketchfab(sess, item: dict, out: Path) -> tuple[Path, str] | None:
    token = os.environ.get("SKETCHFAB_API_TOKEN")
    if not token:
        print(f"  skip {item['id']}: set SKETCHFAB_API_TOKEN to download (or download glTF by hand from {item['page_url']})")
        return None
    r = sess.get(f"https://api.sketchfab.com/v3/models/{item['sketchfab_uid']}/download",
                 headers={"Authorization": f"Token {token}"}, timeout=60)
    r.raise_for_status()
    url = r.json()["gltf"]["url"]
    dest = out / "models" / f"{item['id']}.zip"
    return dest, download(sess, url, dest)


# Vehicle models baked for import: item id -> (output folder under ExternalMedia/sketchfab, subtree root node, label)
PREPARE = {
    "sketchfab-starship-block3-clarence365": ("clarence365-block3", "Starship Block 3 V4_13", "SM_Starship"),
    "sketchfab-superheavy-v3-ijsz23": ("ijsz23-superheavy-v3", "Superheavy v3_36", "SM_SuperHeavy"),
}


def prepare_model(item: dict, zip_path: Path, out: Path) -> Path:
    """Unzip a Sketchfab glTF download and bake the vehicle part into <folder>/SM_*_prepared.glb."""
    import subprocess
    import zipfile
    folder, root_name, label = PREPARE[item["id"]]
    dest_dir = out / "sketchfab" / folder
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dest_dir)
    prepared = dest_dir / f"{label}_prepared.glb"
    subprocess.run([sys.executable, str(HERE / "prepare_sketchfab.py"), str(dest_dir), root_name, str(prepared), label],
                   check=True)
    return prepared


def manifest_entry(item: dict) -> dict:
    keep = ("id", "kind", "title", "page_url", "license", "license_url", "credit", "commercial_ok", "noncommercial", "fetch", "notes")
    e = {k: item.get(k) for k in keep}
    e["downloaded"] = False
    return e


def build_manifest(doc: dict, results: dict[str, dict] | None = None) -> dict:
    results = results or {}
    items, rejected = [], []
    for it in doc["items"]:
        e = manifest_entry(it)
        e.update(results.get(it["id"], {}))
        (rejected if e.get("rejected") else items).append(e)
    nc = sum(1 for e in items if e["noncommercial"])
    return {
        "$comment": "Generated by tools/media/fetch_media.py from tools/media/media_sources.json. Metadata only; "
                    "media files live in unreal/ExternalMedia (git-ignored). noncommercial=true: do not monetise.",
        "schemaVersion": 1,
        "counts": {"items": len(items), "noncommercial": nc, "rejected": len(rejected)},
        "items": items,
        "rejected": rejected,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sources", type=Path, default=SOURCES)
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    ap.add_argument("--manifest", type=Path, default=MANIFEST)
    ap.add_argument("--metadata-only", action="store_true", help="no network; rewrite the manifest from the sources file")
    ap.add_argument("--only", choices=["image", "texture", "model", "video"], help="limit to one kind")
    ap.add_argument("--no-prepare", action="store_true", help="download models but skip baking the prepared GLBs")
    args = ap.parse_args(argv)

    doc = json.loads(args.sources.read_text(encoding="utf-8"))
    allowed = doc["allowed_licenses"]
    bad = {it["id"]: p for it in doc["items"] if (p := check_item(it, allowed))}
    if bad:
        for k, p in bad.items():
            print(f"invalid source {k}: {'; '.join(p)}", file=sys.stderr)
        return 2

    results: dict[str, dict] = {}
    if not args.metadata_only:
        sess = _session()
        for it in doc["items"]:
            if args.only and it["kind"] != args.only:
                continue
            if it["fetch"] == "link_only":
                continue
            res: dict = {}
            try:
                if it.get("verify") in VERIFIERS:
                    found = VERIFIERS[it["verify"]](sess, it)
                    res["verified_license"] = found
                    res["verified_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
                    if license_family(found) != license_family(it["license"]):
                        res["rejected"] = f"licence at source is '{found}', expected '{it['license']}'"
                        print(f"  REJECT {it['id']}: {res['rejected']}")
                        results[it["id"]] = res
                        continue
                if it["fetch"] == "sketchfab":
                    got = fetch_sketchfab(sess, it, args.out)
                    if got:
                        res.update(downloaded=True, local_path=str(got[0].relative_to(args.out)), sha256=got[1])
                        if it["id"] in PREPARE and not args.no_prepare:
                            prepared = prepare_model(it, got[0], args.out)
                            res["prepared_path"] = str(prepared.relative_to(args.out))
                else:
                    ext = Path(it["download_url"].split("?")[0]).suffix or ".bin"
                    dest = args.out / f"{it['kind']}s" / f"{it['id']}{ext}"
                    sha = download(sess, it["download_url"], dest)
                    res.update(downloaded=True, local_path=str(dest.relative_to(args.out)), sha256=sha)
                print(f"  ok {it['id']}")
            except Exception as exc:  # keep going; record the failure
                res["error"] = str(exc)[:200]
                print(f"  fail {it['id']}: {res['error']}")
            results[it["id"]] = res

    manifest = build_manifest(doc, results)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    c = manifest["counts"]
    print(f"manifest: {args.manifest} ({c['items']} items, {c['noncommercial']} non-commercial, {c['rejected']} rejected)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
