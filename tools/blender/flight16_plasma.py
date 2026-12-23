"""Re-entry plasma for the Flight 16 film's ship: a glowing sheath hugging the tiled (windward) side, streamers off
the flap edges and a long trail behind the ship, all in the ship's own frame so the film can place the ship anyway.

What the flight cameras show on Starship re-entries (Flights 4 to 11 broadcasts): an orange-pink glow that wraps the
windward edges and the aft flaps, turning to magenta and violet as it streams away behind the ship, against a dark
sky. The shapes and colours here are drawn after those views; the brightness curve over time is a game assumption.

The ship's tiled side faces +X (starship_scene.build_ship). During hypersonic entry the ship flies belly first at a
high angle of attack (ENTRY_AOA_DEG, a game assumption near the published 60-70 degrees), so in the ship's frame the
air arrives from +X and a little from the nose (+Z) and leaves toward -X and the tail.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

import starship_scene as ss

ENTRY_AOA_DEG = 60.0                      # angle between the ship's long axis and its velocity (game assumption)
R = ss.VEHICLE["diameter"] / 2
H = ss.VEHICLE["ship_h"]
SHEATH_OFF = 1.3                          # how far the bright sheath stands off the tiles (stand-off of the shock)
SHEATH_COLOR = (1.0, 0.36, 0.14)          # orange-pink at the windward face
WAKE_COLOR = (0.90, 0.16, 0.55)           # magenta-violet downstream
EDGE_COLOR = (1.0, 0.40, 0.20)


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


def _wake_material(name, color, density):
    """A glowing gas: noise-shaped emission inside an ellipsoid, fading to nothing at its boundary."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, out = ss._nodes(m)
    N, Lk = nt.nodes.new, nt.links.new
    vol = N("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.02, 0.01, 0.02, 1)   # a glowing gas, it scatters almost no sunlight
    vol.inputs["Emission Color"].default_value = (*color, 1)
    vol.inputs["Emission Strength"].default_value = 0.0
    m["strength_node"] = vol.name
    tc = N("ShaderNodeTexCoord")
    noise = N("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    m["noise_node"] = noise.name
    noise.inputs["Scale"].default_value = 2.2
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.55
    Lk(tc.outputs["Object"], noise.inputs["Vector"])
    grad = N("ShaderNodeTexGradient")
    grad.gradient_type = "SPHERICAL"
    Lk(tc.outputs["Object"], grad.inputs["Vector"])
    rng = N("ShaderNodeMapRange")
    rng.inputs["From Min"].default_value, rng.inputs["From Max"].default_value = 0.35, 0.75
    Lk(noise.outputs["Fac"], rng.inputs["Value"])
    mul = N("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    Lk(rng.outputs["Result"], mul.inputs[0])
    Lk(grad.outputs["Fac"], mul.inputs[1])
    dens = N("ShaderNodeMath")
    dens.operation = "MULTIPLY"
    dens.inputs[1].default_value = density
    Lk(mul.outputs[0], dens.inputs[0])
    Lk(dens.outputs[0], vol.inputs["Density"])
    em_mul = N("ShaderNodeMath")                             # emission follows the same shape as the density
    em_mul.operation = "MULTIPLY"
    em_mul.inputs[1].default_value = 1.0
    m["shape_node"] = em_mul.name
    Lk(mul.outputs[0], em_mul.inputs[0])
    Lk(em_mul.outputs[0], vol.inputs["Emission Strength"])
    Lk(vol.outputs["Volume"], out.inputs["Volume"])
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


def _puff(name, mat, centre, axis, length, width, parent):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=8, radius=1.0)
    ob = ss.new_obj(name, bm, mat, False)
    ob.parent = parent
    ob.location = centre
    ob.rotation_euler = Vector(axis).to_track_quat("Z", "Y").to_euler()
    ob.scale = (width, width, length)
    ob["full"] = (width, length)
    return ob


def build_plasma(ship_root, aoa_deg=ENTRY_AOA_DEG, seed=5, clear=None):
    """Sheath, flap-edge streamers, a long trail and the orange light it throws, parented to ship_root.
    clear: (point, radius) in the ship's frame that no streamer may cover, e.g. an onboard camera."""
    rnd = random.Random(seed)
    flow = flow_dir(aoa_deg)
    sheath = ss.new_obj("PlasmaSheath", _sheath_mesh(), _sheath_material(), smooth=True)
    sheath.parent = ship_root
    edge_mat = _wake_material("PlasmaEdge", EDGE_COLOR, 0.004)
    wake_mat = _wake_material("PlasmaWake", WAKE_COLOR, 0.002)
    edges, trail = [], []
    # Streamers peel off the windward edges where the air turns the corner: both sides of the hull and the flap tips.
    for side in (-1, 1):
        for k in range(9):
            z = 1.5 + 44.0 * (k + rnd.random() * 0.8) / 9
            y = side * (R + (2.9 if z < 18.0 else 0.2 + 0.3 * rnd.random()))
            start = Vector((0.6 + 0.6 * rnd.random(), y, z))
            L = 8.0 + 8.0 * rnd.random()
            d = (flow + Vector((0.0, side * rnd.uniform(0.0, 0.10), rnd.uniform(-0.06, 0.06)))).normalized()
            if clear is not None:
                p, rad = Vector(clear[0]), clear[1]
                c = start + d * (L * 0.85)
                along = max(-L, min(L, (p - c).dot(d)))
                if (p - (c + d * along)).length < rad + 2.2:
                    continue
            edges.append(_puff("PlasmaEdge", edge_mat, start + d * (L * 0.85), d, L, 1.2 + 1.0 * rnd.random(),
                               ship_root))
    # The trail: the whole ship's wake, widening and fading far behind it.
    for i in range(10):
        d = 18.0 + i * 16.0
        z = 26.0 - 6.0 * i / 9
        L, w = 14.0 + 3.0 * i, 9.0 + 2.2 * i
        trail.append(_puff("PlasmaTrail", wake_mat, Vector((-R, 0.0, z)) + flow * d, flow, L, w, ship_root))
    lamp = bpy.data.objects.new("PlasmaLight", bpy.data.lights.new("PlasmaLight", "AREA"))
    lamp.data.shape, lamp.data.size, lamp.data.size_y = "RECTANGLE", 14.0, 46.0
    lamp.data.color = (1.0, 0.5, 0.32)
    bpy.context.collection.objects.link(lamp)
    lamp.parent = ship_root
    lamp.location = (R + 9.0, 0.0, 24.0)
    lamp.rotation_euler = Vector((-1.0, 0.0, 0.0)).to_track_quat("-Z", "Y").to_euler()
    return {"sheath": sheath, "edges": edges, "trail": trail, "light": lamp,
            "materials": ("PlasmaSheath", "PlasmaEdge", "PlasmaWake")}


def set_plasma(plasma, heat, t, sheath=22.0, edge=1.4, wake=0.3, light=1.0e4):
    """heat 0..1 (flight16_film.plasma_heat). Scales every glow and hides the plasma when it is off."""
    off = heat <= 0.01
    for ob in [plasma["sheath"], plasma["light"]] + plasma["edges"] + plasma["trail"]:
        ob.hide_render = off
    plasma["sheath"].hide_render = off or sheath <= 0      # onboard views sit inside the sheath: leave it out
    m = bpy.data.materials["PlasmaSheath"]
    m.node_tree.nodes[m["strength_node"]].inputs["Strength"].default_value = sheath * heat
    for name, s in (("PlasmaEdge", edge), ("PlasmaWake", wake)):
        mm = bpy.data.materials[name]
        mm.node_tree.nodes[mm["shape_node"]].inputs[1].default_value = s * heat
    for name, speed in (("PlasmaSheath", 2.0), ("PlasmaEdge", 3.0), ("PlasmaWake", 1.2)):
        mm = bpy.data.materials[name]
        mm.node_tree.nodes[mm["noise_node"]].inputs["W"].default_value = t * speed
    plasma["light"].data.energy = light * heat
    for i, ob in enumerate(plasma["edges"]):             # the streamers lengthen and shrink as the heating changes
        w, L = ob["full"]
        ob.scale = (w, w, L * (0.5 + 0.5 * heat) * (0.9 + 0.1 * math.sin(7.0 * t + i)))
