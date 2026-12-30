"""Air rushing through the falling booster's grid fins, for the Flight 16 film (Ram's note, Dec 30, 2026).

Falling tail first through damp air, each fin drags vapour behind it (SpaceX's Flight 5 film: a pale trail from every
fin). Close up, the air squeezes through the lattice: every diamond hole sends out its own jet, the webs leave thin dark
gaps between them, and a few metres on the jets shred and run together. The jets leave square to the fin, so when it turns
on its shaft they swing with it and are then bent back along the fall. That sideways push is what steers the booster. The
fin's edges roll the air up into thin vortices, stronger the harder it turns.

The field is worked out on a voxel grid in the fin's own axes: u out along the shaft from the hull, v across, h up along
the hull from the fin (downstream, as the booster falls engines first).
"""
from __future__ import annotations

import math

import numpy as np

import flight16_cloud as cloud

SPEED = 26.0                 # m/s the wisps run at in the picture: the real 300 m/s would only strobe at 24 frames a second
BEND = 3.2                   # metres over which the deflected jets bend back along the fall
STREAK = 4.0                 # how many times longer than wide the wisps are


def _sample(tile, x, y, z):
    n = tile.shape[0]
    return tile[np.floor(x).astype(np.int32) % n, np.floor(y).astype(np.int32) % n, np.floor(z).astype(np.int32) % n]


def _soft(x, a, b):
    q = np.clip((x - a) / (b - a), 0.0, 1.0)
    return q * q * (3.0 - 2.0 * q)


def sideways(h, deg):
    """How far across (in v) the air has been thrown h metres past a fin turned by deg."""
    return -math.tan(math.radians(deg)) * BEND * (1.0 - np.exp(-np.maximum(h, 0.0) / BEND))


def air(u, v, h, s, deg, fin, seed=0):
    """How much vapour there is, 0 to about 1, at (u, v, h) metres, s seconds into the shot, with the fin turned by deg.
    `fin` is starship_scene.GRID_FIN."""
    span, wid, pitch = fin["span"], fin["w"], fin["cell"] / math.sqrt(2.0)
    lump, fine = cloud.noise_tile(4), cloud._fbm_tile(96, 21)
    turn = min(1.0, abs(deg) / 14.0)
    run = h - SPEED * s                                                   # rides along with the air
    past = np.maximum(h, 0.0)
    # The jets waver, more the further they get.
    sway = np.minimum(1.0, 0.05 * past + 0.018 * past ** 2)
    du = sway * (_sample(fine, u * 9.0 + 11.0 + seed, v * 9.0, run * 4.0) - 0.5) * 2.0
    dv = sway * (_sample(fine, u * 9.0 + 53.0 + seed, v * 9.0 + 31.0, run * 4.0) - 0.5) * 2.0
    uu, vv = u + du, v + dv - sideways(h, deg)
    # Which hole it came through, and how near that hole's middle.
    mid = (0.30 + span) / 2
    a, b = (uu - vv - mid) / pitch, (uu + vv - mid) / pitch
    ia, ib = np.floor(a), np.floor(b)
    off2 = (a - ia - 0.5) ** 2 + (b - ib - 0.5) ** 2
    wide = 0.15 + 0.045 * past
    jet = np.exp(-off2 / (2.0 * wide * wide))
    beat = _sample(lump, ia * 17.0 + ib * 29.0 + seed, ib * 13.0, run * 5.5 + ia * 7.0)      # each hole puffs on its own
    wisp = _sample(fine, uu * 26.0, vv * 26.0 + seed, run * 26.0 / STREAK)
    rag = cloud._fbm_tile(96, 33, billow=True)
    curl = _sample(rag, uu * 15.0, vv * 15.0 + seed, run * 9.0)              # round rolls, more of them further on
    k = np.clip(past / 5.0, 0.0, 1.0)
    tatter = _soft(0.60 * beat + 0.75 * ((1 - k) * wisp + k * curl), 0.70, 1.02)
    # Only behind the lattice itself: a stretched octagon, its outline softening downstream.
    edge = 0.05 + 0.10 * past
    half = wid * np.interp(uu, [0.30, 1.30, span - 1.0, span], [0.20, 0.5, 0.5, 0.27])
    inside = _soft(half - np.abs(vv), -edge, edge) * _soft(uu - 0.35, -edge, edge) * _soft(span - 0.05 - uu, -edge, edge)
    after = _soft(h, 0.0, 0.45) * np.exp(-past / 3.0)
    out = inside * jet * tatter * after * (0.62 + 0.38 * turn)
    # Just ahead of the fin the air piles up: a thin veil of fine streaks, on the side that meets the air when it turns.
    lean = 0.5 - 0.5 * np.clip(v / (wid / 2), -1.0, 1.0) * math.copysign(1.0, deg) * turn
    veil = np.exp(-((h + 0.62) / 0.24) ** 2) * inside * _soft(wisp, 0.45, 0.95)
    out = out + 0.55 * veil * lean * (0.35 + 0.65 * turn)
    # The vortices rolling off the two side edges.
    for side in (-1.0, 1.0):
        ph = side * (2.1 * run) + seed
        rr = 0.10 + 0.05 * past
        cu = 0.55 * span + rr * np.cos(ph)
        cv = side * wid * 0.5 + sideways(h, deg) + rr * np.sin(ph)
        core = np.exp(-(((uu - cu) / 1.4) ** 2 + ((v - cv) / (0.07 + 0.030 * past)) ** 2))
        out = out + 0.75 * turn * core * _soft(h, 0.0, 0.5) * np.exp(-past / 7.0) * (0.4 + 0.6 * wisp)
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def mat_air(name="FinAir", density=0.38, sky_light=(0.22, 0.26, 0.33)):
    """Thin white vapour: sunlit, with the sky's blue in its shaded side."""
    bpy = cloud.bpy
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    m["exhaust"] = True
    g = cloud._G(m.node_tree)
    att = g.node("ShaderNodeAttribute")
    att.attribute_name = "bank"
    dens = g.math("MULTIPLY", att.outputs["Fac"], density)
    vol = g.node("ShaderNodeVolumePrincipled")
    vol.inputs["Anisotropy"].default_value = 0.25
    vol.inputs["Density Attribute"].default_value = ""
    g.put(vol.inputs["Color"], (0.985, 0.988, 0.995, 1.0))
    g.put(vol.inputs["Density"], dens)
    g.put(vol.inputs["Emission Color"], (*sky_light, 1.0))
    g.put(vol.inputs["Emission Strength"], dens)
    g.nt.links.new(vol.outputs[0], g.node("ShaderNodeOutputMaterial").inputs["Volume"])
    return m


class FinAir(cloud.Cloud):
    """The air through one fin, at angle `deg0` round the hull and height zf in the parent's axes. set(s, deg) per frame."""

    def __init__(self, name, deg0, zf, hull_r, fin, mat, voxel=0.07, length=11.0, parent=None, seed=0):
        a = math.radians(deg0)
        self.d, self.t = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
        r0 = hull_r + fin["gap"]
        reach, side = (r0 - 0.4, r0 + fin["span"] + 1.2), fin["w"] / 2 + 1.4
        xs = [q * self.d[0] + w * self.t[0] for q in reach for w in (-side, side)]
        ys = [q * self.d[1] + w * self.t[1] for q in reach for w in (-side, side)]
        super().__init__(name, (min(xs), min(ys), zf - 1.6), (max(xs), max(ys), zf + length), voxel, mat, (), 0.0, parent)
        ax = [self.lo[k] + voxel * np.arange(self.shape[k], dtype=np.float32) for k in range(3)]
        x, y = ax[0][:, None, None], ax[1][None, :, None]
        self.u = (x * self.d[0] + y * self.d[1] - r0).astype(np.float32)
        self.v = (x * self.t[0] + y * self.t[1]).astype(np.float32)
        self.h = (ax[2][None, None, :] - zf).astype(np.float32)
        self.fin, self.seed = fin, seed

    def grid(self, s, deg):
        u, v, h = np.broadcast_arrays(self.u, self.v, self.h)
        return air(u, v, h, s, deg, self.fin, self.seed)
