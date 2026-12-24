"""Re-entry plasma for the Flight 16 film's ship: a glowing sheath hugging the tiled (windward) side and one glowing
envelope that wraps the ship's edges and streams far behind it, all in the ship's own frame so the film can place the
ship anyway.

What the flight cameras show on Starship re-entries (Flights 4 to 11 broadcasts): an orange-pink glow that wraps the
windward edges and the aft flaps, turning to magenta and violet as it streams away behind the ship, against a dark
sky. The shapes and colours here are drawn after those views; the brightness curve over time is a game assumption.

The ship's tiled side faces +X (starship_scene.build_ship). During hypersonic entry the ship flies belly first at a
high angle of attack (ENTRY_AOA_DEG, a game assumption near the published 60-70 degrees), so in the ship's frame the
air arrives from +X and a little from the nose (+Z) and leaves toward -X and the tail.
"""
from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import starship_scene as ss

ENTRY_AOA_DEG = 60.0                      # angle between the ship's long axis and its velocity (game assumption)
R = ss.VEHICLE["diameter"] / 2
H = ss.VEHICLE["ship_h"]
SHEATH_OFF = 1.3                          # how far the bright sheath stands off the tiles (stand-off of the shock)
SHEATH_COLOR = (1.0, 0.30, 0.26)          # orange-pink at the windward face
WAKE_COLOR = (0.95, 0.15, 0.48)           # magenta-violet downstream


def flow_dir(aoa_deg=ENTRY_AOA_DEG):
    """Direction the air moves past the ship, in the ship's frame (from the tiles toward the leeward side, aftward)."""
    a = math.radians(aoa_deg)
    return Vector((-math.sin(a), 0.0, -math.cos(a)))


def _sheath_material():
    """Emission that is strongest where the sheath is seen edge-on, so it outlines the ship rather than hiding it."""
    m = bpy.data.materials.get("PlasmaSheath") or bpy.data.materials.new("PlasmaSheath")
    nt, out = ss._nodes(m)
    N, Lk = nt.nodes.new, nt.links.new
    em = N("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*SHEATH_COLOR, 1)
    em.inputs["Strength"].default_value = 0.0
    m["strength_node"] = em.name
    tr = N("ShaderNodeBsdfTransparent")
    lw = N("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    pw = N("ShaderNodeMath")                                 # Facing is 0 face-on and 1 edge-on
    pw.operation = "POWER"
    pw.inputs[1].default_value = 1.6
    Lk(lw.outputs["Facing"], pw.inputs[0])
    tc = N("ShaderNodeTexCoord")
    noise = N("ShaderNodeTexNoise")                          # flicker and streaks in the glow
    noise.noise_dimensions = "4D"
    m["noise_node"] = noise.name
    noise.inputs["Scale"].default_value = 0.35
    noise.inputs["Detail"].default_value = 6.0
    Lk(tc.outputs["Object"], noise.inputs["Vector"])
    nr = N("ShaderNodeMapRange")
    nr.inputs["From Min"].default_value, nr.inputs["From Max"].default_value = 0.3, 0.7
    nr.inputs["To Min"].default_value, nr.inputs["To Max"].default_value = 0.45, 1.0
    Lk(noise.outputs["Fac"], nr.inputs["Value"])
    mul = N("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    Lk(pw.outputs[0], mul.inputs[0])
    Lk(nr.outputs["Result"], mul.inputs[1])
    mix = N("ShaderNodeMixShader")
    Lk(mul.outputs[0], mix.inputs["Fac"])
    Lk(tr.outputs["BSDF"], mix.inputs[1])
    Lk(em.outputs["Emission"], mix.inputs[2])
    Lk(mix.outputs["Shader"], out.inputs["Surface"])
    ss.setp(m, "blend_method", "BLEND")
    return m


def _sheath_mesh(off=SHEATH_OFF):
    """An open shell over the windward half, standing off the tiles, from the skirt up over the nose."""
    bm = bmesh.new()
    z_og = H * 0.68
    zs = [0.4 + (z_og - 0.4) * k / 10 for k in range(10)] + [z_og + (H + 0.6 - z_og) * k / 14 for k in range(15)]
    segs, a0, a1 = 28, -math.radians(100), math.radians(100)
    rows = []
    for z in zs:
        rr = (ss.ogive_r(min(z, H - 0.01), R, H, z_og) if z < H else 0.0) + off * (1.0 - 0.25 * max(0.0, (z - z_og) / (H - z_og)))
        rows.append([bm.verts.new((rr * math.cos(a0 + (a1 - a0) * i / segs),
                                   rr * math.sin(a0 + (a1 - a0) * i / segs), z)) for i in range(segs + 1)])
    for ra, rb in zip(rows, rows[1:]):
        for i in range(segs):
            bm.faces.new((ra[i], ra[i + 1], rb[i + 1], rb[i]))
    return bm


class _Math:
    """Small helper for chains of shader math nodes."""

    def __init__(self, nt):
        self.nt = nt

    def op(self, operation, a, b=None, c=None):
        n = self.nt.nodes.new("ShaderNodeMath")
        n.operation = operation
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = float(v)
            else:
                self.nt.links.new(v, n.inputs[i])
        return n.outputs[0]

    def smooth(self, lo, hi, v):
        """0 below lo, 1 above hi (or the reverse when lo > hi), smooth in between."""
        n = self.nt.nodes.new("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP"
        n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = lo, hi
        self.nt.links.new(v, n.inputs["Value"])
        return n.outputs["Result"]


def _envelope_material(aoa_deg, clear=None):
    """One glowing gas round the ship and streaming behind it, in the envelope object's frame (z downstream, x along
    the ship's long axis as seen by the air, y across). It starts as a thin bright layer just ahead of the tiles,
    wraps the ship's edges, and streams back as one sheet that widens, turns from orange to pink and violet, and
    fades. Streaks run along the flow. Directly behind the hull, near the body, it is dim: the glow outlines the ship.
    clear: (point, radius) in the envelope's frame that stays free of glow, for an onboard camera."""
    name = "PlasmaEnvelope" if clear is None else "PlasmaEnvelopeOnboard"
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, out = ss._nodes(m)
    N, Lk = nt.nodes.new, nt.links.new
    M = _Math(nt)
    a = math.radians(aoa_deg)
    tc = N("ShaderNodeTexCoord")
    sep = N("ShaderNodeSeparateXYZ")
    Lk(tc.outputs["Object"], sep.inputs["Vector"])
    x, y, z = sep.outputs["X"], sep.outputs["Y"], sep.outputs["Z"]
    # Distance downstream of the windward face: the face is a slanted line in this frame.
    sp = M.op("ADD", M.op("MULTIPLY_ADD", x, 1.0 / math.tan(a), z), R / math.sin(a))
    spos = M.op("MAXIMUM", sp, 0.0)
    half_x = 26.0 * math.sin(a) + 1.0                      # half the ship's length as the air sees it
    wx = M.op("MULTIPLY_ADD", spos, 0.08, half_x + 1.0)    # the sheet widens downstream
    wy = M.op("MULTIPLY_ADD", spos, 0.14, R + 1.8)
    q = M.op("ADD", M.op("POWER", M.op("DIVIDE", x, wx), 2.0), M.op("POWER", M.op("DIVIDE", y, wy), 2.0))
    across = M.op("POWER", M.smooth(1.0, 0.15, q), 1.3)
    start = M.smooth(-2.2, 0.2, sp)                        # the shock layer stands just off the tiles
    fade = M.op("EXPONENT", M.op("MULTIPLY", spos, -1.0 / 24.0))
    # Dim close behind the hull, so the edges and the stream carry the light.
    q_ship = M.op("ADD", M.op("POWER", M.op("DIVIDE", x, half_x), 2.0), M.op("POWER", M.op("DIVIDE", y, R + 0.6), 2.0))
    inside = M.smooth(1.3, 0.7, q_ship)
    behind = M.op("MULTIPLY", M.smooth(1.0, 3.0, sp), M.smooth(40.0, 8.0, sp))
    hollow = M.op("SUBTRACT", 1.0, M.op("MULTIPLY", M.op("MULTIPLY", inside, behind), 0.88))
    # The bright layer right at the shock, ahead of the tiles and round the edges.
    shock = M.op("MULTIPLY_ADD", M.smooth(3.5, 0.3, sp), 4.0, 1.0)
    # Streaks along the flow: noise stretched along z, so the gas looks drawn out, not puffy.
    mp = N("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.55, 0.55, 0.035)
    Lk(tc.outputs["Object"], mp.inputs["Vector"])
    noise = N("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    m["noise_node"] = noise.name
    noise.inputs["Scale"].default_value = 1.0
    noise.inputs["Detail"].default_value = 5.0
    noise.inputs["Roughness"].default_value = 0.5
    Lk(mp.outputs["Vector"], noise.inputs["Vector"])
    streak = M.smooth(0.3, 0.7, noise.outputs["Fac"])
    streak = M.op("MULTIPLY_ADD", streak, 0.7, 0.3)      # streaky but never broken into separate blobs
    dens = M.op("MULTIPLY", M.op("MULTIPLY", across, start), M.op("MULTIPLY", fade, hollow))
    dens = M.op("MULTIPLY", M.op("MULTIPLY", dens, shock), streak)
    if clear is not None:
        cx, cy, cz = clear[0]
        d2 = M.op("ADD", M.op("ADD", M.op("POWER", M.op("SUBTRACT", x, cx), 2.0),
                                     M.op("POWER", M.op("SUBTRACT", y, cy), 2.0)),
                  M.op("POWER", M.op("SUBTRACT", z, cz), 2.0))
        dens = M.op("MULTIPLY", dens, M.smooth(clear[1] ** 2, (clear[1] * 2.2) ** 2, d2))
    # Colour by distance downstream: orange-white at the shock, pink, then violet.
    ramp = N("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.0, (1.0, 0.66, 0.42, 1)
    els[1].position, els[1].color = 0.45, (0.42, 0.16, 0.90, 1)
    mid = els.new(0.045)
    mid.color = (*SHEATH_COLOR, 1)
    mid2 = els.new(0.16)
    mid2.color = (*WAKE_COLOR, 1)
    Lk(M.op("DIVIDE", spos, 110.0), ramp.inputs["Fac"])
    em = N("ShaderNodeEmission")
    Lk(ramp.outputs["Color"], em.inputs["Color"])
    gain = M.op("MULTIPLY", dens, 1.0)
    m["shape_node"] = gain.node.name
    Lk(gain, em.inputs["Strength"])
    Lk(em.outputs["Emission"], out.inputs["Volume"])
    return m


def _envelope(ship_root, aoa_deg, clear=None):
    """A box holding the glowing gas, its z along the flow from the ship's middle, its x along the ship's long axis
    as the air sees it. clear is given in the ship's frame and turned into the box's."""
    a = math.radians(aoa_deg)
    f = flow_dir(aoa_deg)
    ex = Vector((-math.cos(a), 0.0, math.sin(a)))
    rot = Matrix((ex, f.cross(ex), f)).transposed()
    centre = Vector((0.0, 0.0, H / 2))
    if clear is not None:
        clear = (tuple(rot.transposed() @ (Vector(clear[0]) - centre)), clear[1])
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    lo, hi = Vector((-50.0, -36.0, -26.0)), Vector((50.0, 36.0, 190.0))
    for v in bm.verts:
        v.co = Vector(((lo.x + hi.x) / 2 + v.co.x * (hi.x - lo.x), (lo.y + hi.y) / 2 + v.co.y * (hi.y - lo.y),
                       (lo.z + hi.z) / 2 + v.co.z * (hi.z - lo.z)))
    ob = ss.new_obj("PlasmaEnvelope", bm, _envelope_material(aoa_deg, clear), False)
    ob.parent = ship_root
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = Matrix.Translation(centre) @ rot.to_4x4()
    return ob


def build_plasma(ship_root, aoa_deg=ENTRY_AOA_DEG, seed=5, clear=None):
    """The sheath on the tiles, one glowing envelope that wraps the ship's edges and streams behind it, and the
    orange light it throws, parented to ship_root.
    clear: (point, radius) in the ship's frame that the glow keeps away from, e.g. an onboard camera."""
    sheath = ss.new_obj("PlasmaSheath", _sheath_mesh(), _sheath_material(), smooth=True)
    sheath.parent = ship_root
    env = _envelope(ship_root, aoa_deg, clear)
    lamp = bpy.data.objects.new("PlasmaLight", bpy.data.lights.new("PlasmaLight", "AREA"))
    lamp.data.shape, lamp.data.size, lamp.data.size_y = "RECTANGLE", 14.0, 46.0
    lamp.data.color = (1.0, 0.5, 0.32)
    bpy.context.collection.objects.link(lamp)
    lamp.parent = ship_root
    lamp.location = (R + 9.0, 0.0, 24.0)
    lamp.rotation_euler = Vector((-1.0, 0.0, 0.0)).to_track_quat("-Z", "Y").to_euler()
    ss.setp(lamp, "visible_camera", False)
    return {"sheath": sheath, "envelope": env, "light": lamp, "material": env.active_material.name}


def set_plasma(plasma, heat, t, sheath=22.0, glow=0.3, light=1.0e4):
    """heat 0..1 (flight16_film.plasma_heat). Scales every glow and hides the plasma when it is off."""
    off = heat <= 0.01
    plasma["envelope"].hide_render = off or glow <= 0
    plasma["light"].hide_render = off
    plasma["sheath"].hide_render = off or sheath <= 0      # onboard views sit inside the sheath: leave it out
    m = bpy.data.materials["PlasmaSheath"]
    m.node_tree.nodes[m["strength_node"]].inputs["Strength"].default_value = sheath * heat
    e = bpy.data.materials[plasma["material"]]
    e.node_tree.nodes[e["shape_node"]].inputs[1].default_value = glow * heat
    for mm, speed in ((m, 2.0), (e, 1.5)):
        mm.node_tree.nodes[mm["noise_node"]].inputs["W"].default_value = t * speed
    plasma["light"].data.energy = light * heat
