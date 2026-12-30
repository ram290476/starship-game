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

    def grid(self, *when):
        puffs = [p for s in self.sources for p in s(*when)]
        return field(puffs, self.lo, self.voxel, self.shape, when[0], self.rough)

    def set(self, *when):
        grid = self.grid(*when)
        if self.ob:
            data = self.ob.data
            bpy.data.objects.remove(self.ob, do_unlink=True)
            bpy.data.volumes.remove(data)
            self.ob = None
            os.unlink(self.path)
        if grid.max() < 0.05:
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


# --- Fog over the whole site while the propellant loads --------------------------------------------------------------------
def _fbm_tile(n=256, seed=9, billow=False, first=5):
    """A repeating block of fractal noise, mean 0.5: `billow` folds it into round lumps, as in a cauliflower cloud."""
    key = ("fbm", n, seed, billow, first)
    if key in _tiles:
        return _tiles[key]
    rnd = np.random.default_rng(seed)
    out, cells, amp = np.zeros((n,) * 3, np.float32), first, 1.0
    while cells < n / 3:
        v = rnd.uniform(-1.0, 1.0, (cells,) * 3).astype(np.float32)
        x = np.arange(n, dtype=np.float32) * cells / n
        i0 = np.floor(x).astype(int)
        f = x - i0
        f = f * f * f * (f * (f * 6 - 15) + 10)
        for ax in range(3):
            sh = [1, 1, 1]
            sh[ax] = n
            w = f.reshape(sh)
            v = np.take(v, i0 % cells, axis=ax) * (1 - w) + np.take(v, (i0 + 1) % cells, axis=ax) * w
        out += amp * ((1.0 - 2.4 * np.abs(v)) if billow else v)
        cells, amp = int(round(cells * 2.1)), amp * 0.56
    lo, hi = np.percentile(out[::4, ::4, ::4], (1, 99))
    _tiles[key] = np.clip((out - lo) / (hi - lo), -0.1, 1.1).astype(np.float32)
    return _tiles[key]


def _slide(tile, shape, off):
    """The tile, repeated over `shape` and moved by `off` voxels, blended between voxels so that it glides."""
    v = tile
    for ax in range(3):
        i = np.floor(-off[ax]).astype(int)
        f = np.float32(-off[ax] - i)
        idx = (np.arange(shape[ax]) + i) % tile.shape[ax]
        v = np.take(v, idx, axis=ax) * (1 - f) + np.take(v, (idx + 1) % tile.shape[ax], axis=ax) * f
    return v


def _step(x, a, b):
    x = np.clip((x - a) / (b - a), 0.0, 1.0)
    return x * x * (3 - 2 * x)


FOG = {"dense": 0.30, "thin": 0.020, "speed": 7.0, "rise": 1.6}     # per metre at the farm and far downwind; m/s


def fog_shape(x, y, src, spread, wind=(-1.0, 0.0)):
    """The bank's height over the ground and how far it has thinned (0 thick, 1 rags), at ground points x, y.

    Flight 16 webcast, T-15:41 to T-2:40: one bank pours off the farm, wraps the tower's foot and covers the apron, then
    draws out downwind in two long arms whose edges lift and fray. spread, 0 to 1: how far it has got."""
    dx, dy = x - src[0], y - src[1]
    s = dx * wind[0] + dy * wind[1]
    c = -dx * wind[1] + dy * wind[0]
    s, c = s + 11.0 * np.sin(c / 24.0 + 2.0) + 6.0 * np.sin(c / 9.5), c + 13.0 * np.sin(s / 29.0 + 1.0) + 6.0 * np.sin(s / 11.0)   # ragged edges
    front = 40.0 + 470.0 * spread
    half = 46.0 + 0.36 * np.maximum(s, 0.0)
    across = np.abs(c + 0.05 * s) / half
    arms = 1.0 - 0.75 * _step(s, 190.0, 420.0) * (1.0 - _step(across, 0.10, 0.60))     # the gap between the arms
    side = 1.0 - _step(across, 0.55, 1.15)
    ends = _step(s, -100.0, -30.0) * (1.0 - _step(s, front - 90.0, front))
    tall = 13.0 + 4.0 * np.exp(-((s - 25.0) / 45.0) ** 2)          # it lies on the ground (Ram, Dec 30), deepest by the farm
    thin = np.clip(0.75 * _step(s, 60.0, 400.0) + 0.55 * _step(across, 0.45, 1.05) + 0.4 * (1.0 - ends), 0.0, 1.0)
    return tall * side * ends * arms * min(1.0, 0.35 + 1.6 * spread), thin


class FogBank:
    """The loading fog as one grid per frame, with its light worked out on the grid: how much sun gets through to each
    point and how much sky it sees. The render then only has to look through it, so sunlit tops come out white, folds
    and undersides blue-grey, and thin edges glow, without the cost of light bouncing in a volume."""

    def __init__(self, lo, hi, voxel, grade, src, sun, name="FogBank", clear=None):
        self.lo, self.voxel, self.grade, self.src = np.array(lo, float), voxel, grade, src
        self.shape = tuple(int(math.ceil((b - a) / voxel)) for a, b in zip(lo, hi))
        self.sun, self.name = np.array(sun, float), name
        self.dir, self.n, self.ob, self.path = tempfile.mkdtemp(prefix="f16fog_"), 0, None, None
        ax = [np.arange(n) * voxel + self.lo[k] for k, n in enumerate(self.shape)]
        self.x, self.y = np.meshgrid(ax[0], ax[1], indexing="ij")
        self.z = (ax[2] - grade).astype(np.float32)
        self.clear = clear(self.x, self.y).astype(np.float32) if clear else 1.0    # 0 where the camera needs a clear view
        self.mat = mat_fog(name)

    def fields(self, t, spread):
        """Shape (0 to 1), thinness, density per metre."""
        h, thin = fog_shape(self.x, self.y, self.src, spread)
        h = np.maximum(h * self.clear, 0.01).astype(np.float32)[:, :, None]
        thin = thin.astype(np.float32)[:, :, None]
        z = self.z[None, None, :]
        v, d = self.voxel, FOG["speed"]
        big = _slide(_fbm_tile(192, 5, False, 3), self.shape, (-0.55 * d * t / v, 0.6 * t / v, 0.4 * t / v))
        lump = _slide(_fbm_tile(256, 11, True, 11), self.shape, (-d * t / v, -0.8 * t / v, FOG["rise"] * t / v))
        knob = _slide(_fbm_tile(256, 20, True, 5), self.shape, (-1.1 * d * t / v, 0.9 * t / v, 1.3 * FOG["rise"] * t / v))
        lump = 0.62 * lump + 0.38 * knob                              # cauliflower: knobs on the big heads
        rag = _slide(_fbm_tile(256, 3, False, 7), self.shape, (-1.5 * d * t / v, 1.1 * t / v, 1.2 * t / v))
        h = h * (0.55 + 0.85 * big)                                   # hills and hollows in the top
        tex = lump * (1 - thin) + (0.35 * lump + 0.65 * rag) * thin
        env = 1.0 - z / h
        shape = np.minimum(env, 0.75) * 0.9 + (tex - 0.66) * (1.25 + 0.2 * thin)
        shape = np.where(z < -0.5, 0.0, shape)
        width = 0.07 + 0.55 * thin
        dens = _step(shape, 0.12, 0.12 + width) * (FOG["dense"] * (1 - thin) ** 2 + FOG["thin"])
        return np.clip(shape, 0.0, 1.0), np.broadcast_to(thin, self.shape), dens.astype(np.float32)

    def light(self, dens):
        """Share of the sun and of the sky that reaches each voxel."""
        k = int(np.argmax(np.abs(self.sun)))                         # march plane by plane away from the sun
        a = np.moveaxis(dens, k, 0)
        toward = self.sun[k] > 0
        rest = [i for i in range(3) if i != k]
        shift = [self.sun[i] / abs(self.sun[k]) for i in rest]
        step = self.voxel / abs(self.sun[k])
        tau, cur = np.empty_like(a), np.zeros(a.shape[1:], np.float32)
        order = range(a.shape[0] - 1, -1, -1) if toward else range(a.shape[0])
        for i in order:
            for ax, sh in enumerate(shift):                          # the plane nearer the sun, slid along the ray
                j = int(math.floor(sh))
                f = np.float32(sh - j)
                cur = _shift(cur, j, ax) * (1 - f) + _shift(cur, j + 1, ax) * f
            tau[i] = cur + 0.5 * a[i] * step
            cur = cur + a[i] * step
        tau = np.moveaxis(tau, 0, k)
        sun = 0.70 * np.exp(-0.55 * tau) + 0.24 * np.exp(-0.16 * tau) + 0.06 * np.exp(-0.04 * tau)   # deeper light, scattered on
        up = np.cumsum(dens[:, :, ::-1], axis=2)[:, :, ::-1] * self.voxel
        amb = 0.25 + 0.75 * (0.6 * np.exp(-0.25 * up) + 0.4 * np.exp(-0.05 * up))
        full = np.minimum(dens / (0.5 * FOG["dense"]), 1.0)          # the bank as a solid, for its relief
        near, wide = _blur(full, 2), _blur(full, 6)
        gx, gy, gz = np.gradient(near)
        size = np.sqrt(gx * gx + gy * gy + gz * gz) + 0.03
        face = -(gx * self.sun[0] + gy * self.sun[1] + gz * self.sun[2]) / size
        crease = np.clip(1.55 - 1.35 * wide, 0.22, 1.15)              # knobs stand in the open, folds see each other
        sun = sun * (0.30 + 0.70 * np.clip(0.45 + 0.75 * face, 0.0, 1.0)) * crease
        return sun.astype(np.float32), (amb * (0.35 + 0.65 * crease)).astype(np.float32)

    def set(self, t, spread=1.0):
        shape, thin, dens = self.fields(t, spread)
        sun, amb = self.light(dens)
        if self.ob:
            data = self.ob.data
            bpy.data.objects.remove(self.ob, do_unlink=True)
            bpy.data.volumes.remove(data)
            self.ob = None
            os.unlink(self.path)
        inside = shape > 0.02
        grids = []
        for name, a in (("bank", shape), ("thin", thin), ("sunlit", sun), ("skylit", amb)):
            g = openvdb.FloatGrid()
            g.copyFromArray(np.where(inside, np.maximum(a, 0.004), 0.0).astype(np.float32), tolerance=0.002)
            g.name = name
            g.transform = openvdb.createLinearTransform([[self.voxel, 0, 0, 0], [0, self.voxel, 0, 0], [0, 0, self.voxel, 0],
                                                         [*self.lo, 1]])
            grids.append(g)
        self.n += 1
        self.path = os.path.join(self.dir, f"{self.name}{self.n}.vdb")
        openvdb.write(self.path, grids=grids)
        data = bpy.data.volumes.new(self.name)
        data.filepath = self.path
        data.materials.append(self.mat)
        self.ob = bpy.data.objects.new(self.name, data)
        bpy.context.collection.objects.link(self.ob)


def _blur(a, r):
    """Box mean over 2r + 1 voxels each way."""
    for ax in range(3):
        pad = [(r + 1, r) if k == ax else (0, 0) for k in range(3)]
        c = np.cumsum(np.pad(a, pad, mode="edge"), axis=ax, dtype=np.float64)
        n = a.shape[ax]
        hi, lo = [slice(None)] * 3, [slice(None)] * 3
        hi[ax], lo[ax] = slice(2 * r + 1, 2 * r + 1 + n), slice(0, n)
        a = ((c[tuple(hi)] - c[tuple(lo)]) / (2 * r + 1)).astype(np.float32)
    return a


def _shift(a, j, ax):
    """a moved so that index i reads i + j, zeros beyond the edge."""
    if j == 0:
        return a
    out = np.zeros_like(a)
    n = a.shape[ax]
    if abs(j) >= n:
        return out
    src, dst = [slice(None)] * 2, [slice(None)] * 2
    src[ax], dst[ax] = (slice(j, n), slice(0, n - j)) if j > 0 else (slice(0, n + j), slice(-j, n))
    out[tuple(dst)] = a[tuple(src)]
    return out


FOG_LIGHT = {"sun": (2.0, 1.90, 1.76), "sky": (0.17, 0.23, 0.33)}     # radiance of fully lit fog, sun and sky parts


def mat_fog(name):
    """Looks through a FogBank: density from its shape with fine noise at the skin, and the light worked out for it."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    m["exhaust"] = True
    g = _G(m.node_tree)

    def attr(k):
        a = g.node("ShaderNodeAttribute")
        a.attribute_name = k
        return a.outputs["Fac"]
    shape, thin, sun, sky = (attr(k) for k in ("bank", "thin", "sunlit", "skylit"))
    n = g.node("ShaderNodeTexNoise")
    n.noise_dimensions, n.name = "4D", "Churn"
    m["churn_node"], m["churn_rate"] = "Churn", 0.5
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value = 0.30, 5.0, 0.62
    g.put(n.inputs["Vector"], g.node("ShaderNodeNewGeometry").outputs["Position"])
    v = g.math("ADD", shape, g.math("MULTIPLY", g.math("SUBTRACT", n.outputs["Fac"], 0.5), 0.34))
    top = g.math("ADD", 0.19, g.math("MULTIPLY", thin, 0.55))
    x = g.math("MINIMUM", 1.0, g.math("MAXIMUM", 0.0, g.math("DIVIDE", g.math("SUBTRACT", v, 0.12), g.math("SUBTRACT", top, 0.12))))
    x = g.math("MULTIPLY", g.math("MULTIPLY", x, x), g.math("SUBTRACT", 3.0, g.math("MULTIPLY", x, 2.0)))
    solid = g.math("SUBTRACT", 1.0, thin)
    dens = g.math("MULTIPLY", x, g.math("ADD", FOG["thin"], g.math("MULTIPLY", FOG["dense"], g.math("MULTIPLY", solid, solid))))
    dens = g.math("MULTIPLY", dens, g.math("GREATER_THAN", shape, 0.02))
    col = g.add_rgb(g.scale_rgb(FOG_LIGHT["sun"], sun), g.scale_rgb(FOG_LIGHT["sky"], sky))
    ab = g.node("ShaderNodeVolumeAbsorption")
    ab.inputs["Color"].default_value = (0, 0, 0, 1)
    g.put(ab.inputs["Density"], dens)
    em = g.node("ShaderNodeEmission")
    g.put(em.inputs["Color"], col)
    g.put(em.inputs["Strength"], dens)
    add = g.node("ShaderNodeAddShader")
    g.nt.links.new(ab.outputs[0], add.inputs[0])
    g.nt.links.new(em.outputs[0], add.inputs[1])
    g.nt.links.new(add.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Volume"])
    return m
