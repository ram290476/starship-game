#!/usr/bin/env python3
"""Bake a Sketchfab glTF download into one GLB for Unreal import.

Keeps one subtree (the ship or the booster part), applies the world transforms, centres the result
horizontally on the origin with its base at Y=0 (glTF Y-up; Unreal's glTF importer turns that into
+Z up with the base at the pivot), merges primitives per material and embeds the textures.
Needs numpy.
"""
import json, struct, sys
from pathlib import Path
import numpy as np

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

def load(gltf_path):
    g = json.loads(Path(gltf_path).read_text())
    bufs = [(Path(gltf_path).parent / b["uri"]).read_bytes() for b in g["buffers"]]
    return g, bufs

def read_acc(g, bufs, idx):
    a = g["accessors"][idx]
    bv = g["bufferViews"][a["bufferView"]]
    dt = np.dtype(CT[a["componentType"]]); n = NC[a["type"]]
    stride = bv.get("byteStride") or dt.itemsize * n
    base = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    raw = bufs[bv.get("buffer", 0)]
    arr = np.ndarray((a["count"], n), dtype=dt, buffer=raw, offset=base, strides=(stride, dt.itemsize)).astype(np.float64)
    return arr

def local_matrix(n):
    if "matrix" in n:
        return np.array(n["matrix"], dtype=np.float64).reshape(4, 4).T
    M = np.eye(4)
    if "rotation" in n:
        x, y, z, w = n["rotation"]
        M[:3, :3] = [[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]]
    if "scale" in n:
        M[:3, :3] = M[:3, :3] @ np.diag(n["scale"])
    if "translation" in n:
        M[:3, 3] = n["translation"]
    return M

def collect(g, root_pred):
    nodes = g["nodes"]
    roots = [i for i, n in enumerate(nodes) if root_pred(n.get("name", ""))]
    if len(roots) != 1:
        raise SystemExit(f"expected one root, found {roots}")
    out = []
    def walk(i, M):
        n = nodes[i]; M = M @ local_matrix(n)
        if "mesh" in n:
            out.append((n["mesh"], M, n.get("name")))
        for c in n.get("children", []):
            walk(c, M)
    walk(roots[0], np.eye(4))
    return out

def build(src_dir, root_name, dst, label):
    src_dir = Path(src_dir)
    g, bufs = load(src_dir / "scene.gltf")
    items = collect(g, lambda nm: nm == root_name)
    groups = {}
    for mesh_idx, M, _ in items:
        L = M[:3, :3]
        N = np.linalg.inv(L).T
        flip = np.linalg.det(L) < 0
        for p in g["meshes"][mesh_idx]["primitives"]:
            pos = read_acc(g, bufs, p["attributes"]["POSITION"])
            pos = pos @ L.T + M[:3, 3]
            nrm = read_acc(g, bufs, p["attributes"]["NORMAL"]) @ N.T
            nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
            idx = read_acc(g, bufs, p["indices"]).astype(np.int64).reshape(-1, 3)
            if flip:
                idx = idx[:, [0, 2, 1]]
            uvs = {k: read_acc(g, bufs, v) for k, v in p["attributes"].items() if k.startswith("TEXCOORD_")}
            tan = None
            if "TANGENT" in p["attributes"]:
                t = read_acc(g, bufs, p["attributes"]["TANGENT"])
                tv = t[:, :3] @ L.T
                tv /= np.maximum(np.linalg.norm(tv, axis=1, keepdims=True), 1e-12)
                tan = np.concatenate([tv, t[:, 3:4] * (-1 if flip else 1)], axis=1)
            grp = groups.setdefault(p.get("material", -1), {"pos": [], "nrm": [], "uv": {}, "tan": [], "idx": [], "count": 0})
            grp["idx"].append(idx.reshape(-1) + grp["count"]); grp["count"] += len(pos)
            grp["pos"].append(pos); grp["nrm"].append(nrm); grp["tan"].append(tan)
            for k, v in uvs.items(): grp["uv"].setdefault(k, []).append(v)
    # recentre: horizontal centre of bounds at origin, base at y=0
    allp = np.concatenate([np.concatenate(v["pos"]) for v in groups.values()])
    mn, mx = allp.min(0), allp.max(0)
    shift = np.array([-(mn[0] + mx[0]) / 2, -mn[1], -(mn[2] + mx[2]) / 2])
    blob = bytearray(); views = []; accs = []
    def add_view(data, target=None):
        while len(blob) % 4: blob.append(0)
        v = {"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)}
        if target: v["target"] = target
        blob.extend(data); views.append(v); return len(views) - 1
    def add_acc(arr, typ, target, mnmax=False):
        arr = np.ascontiguousarray(arr.astype(np.float32))
        a = {"bufferView": add_view(arr.tobytes(), target), "componentType": 5126, "count": len(arr), "type": typ}
        if mnmax:
            a["min"] = arr.min(0).astype(float).tolist(); a["max"] = arr.max(0).astype(float).tolist()
        accs.append(a); return len(accs) - 1
    prims = []; used_mats = []
    for mat, grp in groups.items():
        pos = np.concatenate(grp["pos"]) + shift
        attrs = {"POSITION": add_acc(pos, "VEC3", 34962, True), "NORMAL": add_acc(np.concatenate(grp["nrm"]), "VEC3", 34962)}
        for k in sorted(grp["uv"]):
            attrs[k] = add_acc(np.concatenate(grp["uv"][k]), "VEC2", 34962)
        if all(t is not None for t in grp["tan"]):
            attrs["TANGENT"] = add_acc(np.concatenate(grp["tan"]), "VEC4", 34962)
        idx = np.concatenate(grp["idx"]).astype(np.uint32)
        accs.append({"bufferView": add_view(idx.tobytes(), 34963), "componentType": 5125, "count": len(idx), "type": "SCALAR"})
        pr = {"attributes": attrs, "indices": len(accs) - 1, "mode": 4}
        if mat >= 0:
            pr["material"] = len(used_mats); used_mats.append(mat)
        prims.append(pr)
    # materials and images actually used
    mats = [json.loads(json.dumps(g["materials"][m])) for m in used_mats]
    tex_ids = set()
    def texrefs(m):
        pbr = m.get("pbrMetallicRoughness", {})
        for k in ("baseColorTexture", "metallicRoughnessTexture"):
            if k in pbr: yield pbr[k]
        for k in ("normalTexture", "emissiveTexture", "occlusionTexture"):
            if k in m: yield m[k]
    for m in mats:
        for t in texrefs(m): tex_ids.add(t["index"])
    tex_map = {t: i for i, t in enumerate(sorted(tex_ids))}
    textures = []; img_ids = []
    for t in sorted(tex_ids):
        tex = dict(g["textures"][t]); img_ids.append(tex["source"]); textures.append(tex)
    img_map = {s: i for i, s in enumerate(sorted(set(img_ids)))}
    images = []
    for s in sorted(set(img_ids)):
        im = g["images"][s]
        data = (src_dir / im["uri"]).read_bytes()
        mime = "image/jpeg" if im["uri"].lower().endswith((".jpg", ".jpeg")) else "image/png"
        images.append({"mimeType": mime, "bufferView": add_view(data), "name": Path(im["uri"]).stem})
    for tex in textures:
        tex["source"] = img_map[tex["source"]]
    for m in mats:
        for t in texrefs(m): t["index"] = tex_map[t["index"]]
    out = {"asset": {"version": "2.0", "generator": "starship-game prepare_sketchfab.py", "extras": g.get("asset", {}).get("extras", {})},
           "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": label, "mesh": 0}],
           "meshes": [{"name": label, "primitives": prims}], "materials": mats,
           "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    if textures:
        out["textures"] = textures; out["images"] = images
        if "samplers" in g: out["samplers"] = g["samplers"]
    ext = set()
    for m in mats:
        ext.update(m.get("extensions", {}).keys())
    if ext: out["extensionsUsed"] = sorted(ext)
    js = json.dumps(out, separators=(",", ":")).encode()
    while len(js) % 4: js += b" "
    while len(blob) % 4: blob.append(0)
    with open(dst, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack("<II", len(blob), 0x004E4942)); f.write(blob)
    size = mx - mn
    tris = sum(len(np.concatenate(v["idx"])) // 3 for v in groups.values())
    print(f"{label}: {len(prims)} primitives, {tris} tris, source size xyz {[round(float(s), 3) for s in size]}, materials {len(mats)}, images {len(images)} -> {dst}")

if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
