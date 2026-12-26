"""Cut the Starbase production site, Boca Chica Village and the road to the pads out of OpenStreetMap into one small
JSON the rollout film reads (tools/blender/starbase_map.json). Metres, x east and y north, from the Gigabay's centre
(EPSG:32614), so it lines up with the USGS/NAIP aerial tile that tools/terrain/build_terrain.py makes.

  venv/bin/python tools/blender/build_starbase_map.py terrain-cache/starbase_osm.json tools/blender/starbase_map.json

(c) OpenStreetMap contributors, ODbL 1.0.
"""
import json
import sys

from pyproj import Transformer

GIGABAY = 1413320503
NAMES = {1413320503: "gigabay", 984432804: "megabay1", 1174313744: "megabay2", 793507091: "starfactory"}
KEEP = ("building", "highway", "man_made", "barrier", "natural", "landuse", "leisure", "amenity")


def main(src, dst):
    els = json.load(open(src))["elements"]
    to = Transformer.from_crs(4326, 32614, always_xy=True)
    nodes = {e["id"]: to.transform(e["lon"], e["lat"]) for e in els if e["type"] == "node"}
    ways = {e["id"]: e for e in els if e["type"] == "way"}
    gb = [nodes[n] for n in ways[GIGABAY]["nodes"][:-1]]
    x0 = (min(p[0] for p in gb) + max(p[0] for p in gb)) / 2
    y0 = (min(p[1] for p in gb) + max(p[1] for p in gb)) / 2
    out = {"$comment": "(c) OpenStreetMap contributors, ODbL 1.0. Metres east/north of the Gigabay's centre.",
           "origin_utm14n": [round(x0, 2), round(y0, 2)], "ways": []}
    for e in ways.values():
        t = e.get("tags", {})
        name = NAMES.get(e["id"])
        kind = next((k for k in KEEP if k in t), None)
        if not (kind or name) or t.get("highway") in ("footway", "path", "track"):
            continue
        pts = [[round(nodes[n][0] - x0, 1), round(nodes[n][1] - y0, 1)] for n in e["nodes"] if n in nodes]
        if len(pts) < 2:
            continue
        if kind not in ("highway",) and not all(-900 < x < 1300 and -900 < y < 1300 for x, y in pts):
            continue                                       # the launch site has its own model (flight16_site.py)
        h = str(t.get("height", "")).split()
        out["ways"].append({"id": e["id"], "name": name or t.get("name", ""), "kind": kind or "building",
                            "type": t.get(kind, "") if kind else "", "h": float(h[0]) if h else None, "pts": pts})
    json.dump(out, open(dst, "w"), separators=(",", ":"))
    print(len(out["ways"]), "ways")


if __name__ == "__main__":
    main(*sys.argv[1:3])
