"""Steam and vapour as one voxel cloud per frame for the Flight 16 film (Ram's notes, Dec 25, 2026).

Dozens of puffs that overlap were slow to render as separate volumes, and read as separate balls. Here every puff of a
bank is written into one grid: each carries its own cauliflower noise with it as it moves, and the largest value wins,
so the bank has one lumpy skin. The shader adds the finest detail and lights it. The grid goes through a temporary
OpenVDB file, which Cycles reads.
"""
from __future__ import annotations

import math
import os
import tempfile

import numpy as np

try:
    import bpy
    import openvdb

    from flight16_sky import _G
except ImportError:                   # pragma: no cover - outside Blender
    bpy = openvdb = _G = None

TILE = 96
_tiles = {}


def noise_tile(seed=4):
    """A repeating block of billowed noise, 0 to 1: round lumps with sharp creases between them, like cumulus."""
    if seed in _tiles:
        return _tiles[seed]
    rnd = np.random.default_rng(seed)
    out, total = np.zeros((TILE,) * 3, np.float32), 0.0
    for cells, amp in ((3, 0.85), (6, 0.70), (12, 0.52), (24, 0.34)):
        lat = rnd.uniform(-1.0, 1.0, (cells,) * 3).astype(np.float32)
        x = np.arange(TILE) * cells / TILE
        i0 = np.floor(x).astype(int)
        f = (x - i0).astype(np.float32)
        f = f * f * (3 - 2 * f)
        i1 = (i0 + 1) % cells
        v = lat
        for ax in range(3):
            sh = [1, 1, 1]
            sh[ax] = TILE
            w = f.reshape(sh)
            v = np.take(v, i0, axis=ax) * (1 - w) + np.take(v, i1, axis=ax) * w
        out += amp * (1.0 - np.abs(v) * 2.2)
        total += amp
    lo, hi = np.percentile(out, (1, 99))
    _tiles[seed] = np.clip((out - lo) / (hi - lo), 0.0, 1.0)
    return _tiles[seed]


def field(puffs, lo, voxel, shape, t=0.0, rough=0.75):
    """The bank as a grid of values: above about 0.25 is inside. Each puff is (x, y, z, rx, ry, rz, seed)."""
    grid = np.zeros(shape, np.float32)
    tile = noise_tile()
    for n, (x, y, z, rx, ry, rz, seed) in enumerate(puffs):
        c, r = np.array((x, y, z)), np.array((rx, ry, rz)) * 1.25
        a = np.maximum(0, np.floor((c - r - lo) / voxel).astype(int))
        b = np.minimum(shape, np.ceil((c + r - lo) / voxel).astype(int) + 1)
        if (b <= a).any():
            continue
        ax = [(np.arange(a[k], b[k]) * voxel + lo[k] - c[k]) / (r[k] / 1.25) for k in range(3)]
        d = np.sqrt(ax[0][:, None, None] ** 2 + ax[1][None, :, None] ** 2 + ax[2][None, None, :] ** 2)
        # The noise rides with the puff and swells with it: about three big lumps across.
        size = TILE / 3.0
        off = np.array([(seed * 37.7) % TILE, (seed * 91.3) % TILE, (seed * 53.9 + 5.0 * t) % TILE])
        ix = [((ax[k] * size * (rx, ry, rz)[k] / max(rx, 1e-3) + off[k]).astype(int)) % TILE for k in range(3)]
        lump = tile[np.ix_(*ix)]
        v = np.clip(1.0 - d + rough * (lump - 0.55), 0.0, 1.0).astype(np.float32)
        sl = tuple(slice(a[k], b[k]) for k in range(3))
        np.maximum(grid[sl], v, out=grid[sl])
    return grid


def mat_cloud(name, density, fires=(), reach=13.0, fine=0.22, sky_light=(0.165, 0.178, 0.20)):
    """White cumulus. With `fires` (points in world metres) it burns yellow-orange round them, in patches, and the steam
    low down and deep inside the bank is stained brown, as at a real liftoff."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    m["exhaust"] = True
    g = _G(m.node_tree)
    pos = g.node("ShaderNodeNewGeometry").outputs["Position"]
    att = g.node("ShaderNodeAttribute")
    att.attribute_name = "bank"
    n = g.node("ShaderNodeTexNoise")
    n.noise_dimensions, n.name = "4D", "Churn"
    m["churn_node"], m["churn_rate"] = "Churn", 0.6
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value = fine, 6.0, 0.66
    g.put(n.inputs["Vector"], pos)
    v = g.math("ADD", att.outputs["Fac"], g.math("MULTIPLY", g.math("SUBTRACT", n.outputs["Fac"], 0.5), 0.85))
    dens = g.math("MULTIPLY", g.smooth(v, 0.21, 0.28, 0.0, density), g.math("GREATER_THAN", att.outputs["Fac"], 0.02))
    # Skylight, less of it down in the creases (the render doesn't trace light from puff to puff).
    crease = g.smooth(g.math("ADD", n.outputs["Fac"], g.math("MULTIPLY", att.outputs["Fac"], -0.35)), 0.22, 0.52, 0.25, 1.15)
    col, body = g.scale_rgb(sky_light, g.math("MULTIPLY", crease, 0.62 if fires else 1.0)), (0.985, 0.985, 0.99, 1.0)
    if fires:
        heat = g.node("ShaderNodeValue")
        heat.name, m["heat_node"] = "Heat", "Heat"
        near = 1.0e4
        for f in fires:
            near = g.math("MINIMUM", near, g.vmath("DISTANCE", pos, f))
        # The fire shows through in patches, between lumps that stay dark, and not as an even glow.
        p = g.node("ShaderNodeTexNoise")
        p.inputs["Scale"].default_value, p.inputs["Detail"].default_value, p.inputs["Distortion"].default_value = 0.09, 6.0, 0.8
        g.put(p.inputs["Vector"], pos)
        patch = g.smooth(p.outputs["Fac"], 0.42, 0.66, 0.12, 1.3)
        core = g.math("MULTIPLY", g.math("EXPONENT", g.math("DIVIDE", near, -reach)), patch)
        halo = g.math("MULTIPLY", g.math("EXPONENT", g.math("DIVIDE", near, -reach * 2.6)), patch)
        fire = g.add_rgb(g.scale_rgb((1.0, 0.27, 0.004), g.math("MULTIPLY", core, 14.0)),
                         g.scale_rgb((1.0, 0.16, 0.0), g.math("MULTIPLY", halo, 0.55)))
        col = g.add_rgb(g.scale_rgb(fire, heat.outputs[0]), col)
        zz = g.node("ShaderNodeSeparateXYZ", Vector=pos).outputs["Z"]
        low = g.math("SUBTRACT", 1.0, g.smooth(g.math("ADD", zz, g.math("MULTIPLY", g.math("SUBTRACT", p.outputs["Fac"], 0.5), 130.0)), 25.0, 85.0))
        body = g.mix(g.math("MULTIPLY", low, 0.85), body[:3], (0.70, 0.52, 0.34))
    vol = g.node("ShaderNodeVolumePrincipled")
    vol.inputs["Anisotropy"].default_value = -0.1
    vol.inputs["Density Attribute"].default_value = ""
    g.put(vol.inputs["Color"], body)
    g.put(vol.inputs["Density"], dens)
    g.put(vol.inputs["Emission Color"], col)
    g.put(vol.inputs["Emission Strength"], dens)
    g.nt.links.new(vol.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Volume"])
    return m


class Cloud:
    """One bank. `sources` are functions of time that return puffs; the box and voxel size are in metres."""

    def __init__(self, name, lo, hi, voxel, mat, sources, rough=0.75, parent=None):
        self.name, self.lo, self.voxel, self.sources, self.rough = name, np.array(lo, float), voxel, sources, rough
        self.shape = tuple(int(math.ceil((b - a) / voxel)) for a, b in zip(lo, hi))
        self.dir = tempfile.mkdtemp(prefix="f16cloud_")
        self.parent = parent
        self.mat, self.ob, self.n, self.path = mat, None, 0, None

    def set(self, *when):
        puffs = [p for s in self.sources for p in s(*when)]
        grid = field(puffs, self.lo, self.voxel, self.shape, when[0], self.rough)
        if self.ob:
            data = self.ob.data
            bpy.data.objects.remove(self.ob, do_unlink=True)
            bpy.data.volumes.remove(data)
            self.ob = None
            os.unlink(self.path)
        if not puffs or grid.max() < 0.05:
            return
        vdb = openvdb.FloatGrid()
        vdb.copyFromArray(grid, tolerance=0.004)
        vdb.name = "bank"
        vdb.transform = openvdb.createLinearTransform([[self.voxel, 0, 0, 0], [0, self.voxel, 0, 0], [0, 0, self.voxel, 0],
                                                       [*self.lo, 1]])
        self.n += 1
        self.path = os.path.join(self.dir, f"{self.name}{self.n}.vdb")
        openvdb.write(self.path, grids=[vdb])
        data = bpy.data.volumes.new(self.name)
        data.filepath = self.path
        data.materials.append(self.mat)
        self.ob = bpy.data.objects.new(self.name, data)
        bpy.context.collection.objects.link(self.ob)
        self.ob.parent = self.parent
