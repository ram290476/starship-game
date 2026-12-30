"""Blender (4.x) scene builder for photoreal Starship stills: Super Heavy with its 33 Raptors, Starship with
3 sea-level and 3 vacuum Raptors, the catch tower with chopsticks, the launch mount, the plume, launch steam and a
physical sky. Shots follow Ram's two reference videos (X posts by @farzyness and @Prograde_Space, Dec 20, 2026).

Run headless (Cycles, CPU is fine):
  blender -b -P tools/blender/starship_scene.py -- --shot all --out docs/render-previews/blender
  blender -b -P tools/blender/starship_scene.py -- --shot ignition --samples 256 --res 1920x1080
  blender -b -P tools/blender/starship_scene.py -- --export unreal/ExternalMedia/blender   # GLBs for Unreal

Every dimension is a published figure or a game assumption (see VEHICLE and the notes beside each value); the
engine counts and rings follow FlightCore's engine layout (3 + 10 + 20 on the booster, 3 SL + 3 RVac on the ship).
Exported GLBs: SM_SuperHeavy.glb and SM_Starship.glb, +Z up, base (nozzle exits) at Z = 0, centred, metres;
tools/unreal/import_vehicles.py imports them when the Sketchfab models are absent.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Quaternion, Matrix, Vector

# --- Dimensions (metres) ------------------------------------------------------------------------------------------
VEHICLE = {
    "diameter": 9.0,          # published Starship / Super Heavy diameter
    "booster_h": 72.0,        # FlightCore booster height (game assumption for V3)
    "ship_h": 52.0,           # FlightCore ship height
    "sl_exit_r": 0.65,        # Raptor sea-level nozzle exit ~1.3 m diameter (FlightCore plume note)
    "rvac_exit_r": 1.15,      # Raptor Vacuum nozzle exit ~2.3 m diameter
    "raptor_len": 3.1,        # Raptor 3 overall length ~3.1 m (published approx.)
    "rvac_len": 4.6,          # RVac overall length, game assumption
    "booster_drop": 1.3,      # how far the bells hang below the aft skirt, game assumption from photos
}
MOUNT_H = 20.0                # launch mount ring height (Pad B), game assumption
# V3 grid fins: three, their centres about 8.6 m below the booster's top and standing about 4.5 m out from the hull.
# Width, cells, the solid rim and the scalloped underside are measured on photos of Boosters 23 and 24 (2026) against
# the 9 m hull.
BOOSTER_FIN_ANGLES = (0.0, 90.0, 180.0)   # two fins opposite each other on the catch arms, one between
GRID_FIN = {"span": 4.5, "gap": 0.5, "w": 4.5, "depth": 0.72, "down": 8.6, "cell": 1.0, "rim": 0.40}
BOOSTER_CHINES = ((31.0, 23.4), (149.0, 23.4), (237.0, 30.0), (303.0, 30.0))   # (degrees from +X, top above the base)
BOOSTER_QD_DEG, BOOSTER_QD_Z = (-34.0, 27.0), 2.0      # quick disconnect plates: degrees from the middle fin, height
SHIP_QD_Z = 3.2                           # the ship's plate, in the middle of its bare side
BOOSTER_NAME = "B23"                      # Flight 16 flew Booster 23 and Ship 43
TRUSS_H = 3.4                             # the hot-stage truss, from the hull's edge to the booster's top
TOWER = {"h": 145.0, "w": 12.0, "pos": (0.0, 35.0), "arm_len": 29.0}   # kit_dims: 12 m wide, ~143-145 m tall


# --- Materials -------------------------------------------------------------------------------------------------------
def _nodes(mat):
    setp(mat, "use_nodes", True)
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return nt, out


def mat_metal(name, color, rough=0.3, metallic=1.0, rough_var=0.12, streak=False, specular=0.5):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, out = _nodes(m)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Specular IOR Level"].default_value = specular       # low for black parts, or the sun turns them grey
    # Roughness varies across the surface (stains, streaks), so nothing reads as one flat value.
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 0.08) if streak else (1.0, 1.0, 1.0)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.6
    noise.inputs["Detail"].default_value = 8.0
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["To Min"].default_value = rough - rough_var
    ramp.inputs["To Max"].default_value = rough + rough_var
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Value"])
    nt.links.new(ramp.outputs["Result"], bsdf.inputs["Roughness"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_tile_array(name="HeatshieldTile"):
    """Individual black ceramic tiles; each tile's 'tile_shade' (0..1) varies its tone and sheen a little."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, out = _nodes(m)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "tile_shade"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.012, 0.012, 0.014, 1)
    ramp.color_ramp.elements[1].position = 0.92
    ramp.color_ramp.elements[1].color = (0.05, 0.048, 0.047, 1)
    e = ramp.color_ramp.elements.new(1.0)
    e.color = (0.075, 0.072, 0.07, 1)                     # the odd slightly paler replacement tile
    nt.links.new(attr.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    rough = nt.nodes.new("ShaderNodeMapRange")
    rough.inputs["To Min"].default_value = 0.55
    rough.inputs["To Max"].default_value = 0.8
    nt.links.new(attr.outputs["Fac"], rough.inputs["Value"])
    nt.links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 60.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_tiles(name="Heatshield"):
    """The backing under the tiles: dark, so the thin gaps between tiles read as shadow lines."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, out = _nodes(m)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.03, 0.03, 0.032, 1)
    bsdf.inputs["Roughness"].default_value = 0.9
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 3.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.4
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_bell(name="RaptorBell"):
    """Raptor 3 nozzle: a satin coat, nearly black with a touch of navy (SpaceX's photo of a Raptor 3)."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, out = _nodes(m)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.25
    bsdf.inputs["Roughness"].default_value = 0.40
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.020, 0.022, 0.030, 1)   # exit
    ramp.color_ramp.elements[1].color = (0.012, 0.013, 0.018, 1)   # throat
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_emit(name, color, strength, soft=0.0):
    """Emission; soft > 0 fades the edges (facing) so a mesh shell reads like a glowing gas."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, out = _nodes(m)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1)
    em.inputs["Strength"].default_value = strength
    if soft <= 0:
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        return m
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = soft
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 2.0
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(lw.outputs["Facing"], inv.inputs[1])
    nt.links.new(inv.outputs["Value"], pw.inputs[0])
    # Fade along the plume's length too (Generated Z: 0 at the nozzle end, 1 at the far end).
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    along = nt.nodes.new("ShaderNodeMath")
    along.operation = "POWER"
    along.inputs[1].default_value = 1.6
    nt.links.new(sep.outputs["Z"], along.inputs[0])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(pw.outputs["Value"], mul.inputs[0])
    nt.links.new(along.outputs["Value"], mul.inputs[1])
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mul.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(tr.outputs["BSDF"], mix.inputs[1])
    nt.links.new(em.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    setp(m, "blend_method", "BLEND")
    return m


def mat_volume(name, density, color=(0.95, 0.95, 0.97), scale=0.06, anisotropy=0.35, emission=None):
    """Billowing steam or cloud: noise-shaped density inside the mesh."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, out = _nodes(m)
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (*color, 1)
    vol.inputs["Anisotropy"].default_value = anisotropy
    if emission:
        vol.inputs["Emission Color"].default_value = (*emission[0], 1)
        vol.inputs["Emission Strength"].default_value = emission[1]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"                       # W is animated in the film so the steam billows
    m["noise_node"] = noise.name
    noise.inputs["Scale"].default_value = scale * 100.0
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.6
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    # Fade to nothing toward the mesh boundary so the volume has no hard edge.
    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "SPHERICAL"
    nt.links.new(tc.outputs["Object"], grad.inputs["Vector"])
    rng = nt.nodes.new("ShaderNodeMapRange")
    rng.inputs["From Min"].default_value = 0.45
    rng.inputs["From Max"].default_value = 0.75
    rng.inputs["To Min"].default_value = 0.0
    rng.inputs["To Max"].default_value = density
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(noise.outputs["Fac"], rng.inputs["Value"])
    nt.links.new(rng.outputs["Result"], mul.inputs[0])
    nt.links.new(grad.outputs["Fac"], mul.inputs[1])
    nt.links.new(mul.outputs["Value"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    return m


def mat_plume_volume(name="PlumeVolume", strength=6.0, smoke=0.015):
    """Raptor exhaust as glowing gas: white-hot at the nozzles, yellow then orange down the column, fading to a thin
    smoke at the far end; turbulent noise breaks up the glow. Generated Z is 1 at the nozzles and 0 at the far end."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, out = _nodes(m)
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.55, 0.52, 0.5, 1)
    vol.inputs["Anisotropy"].default_value = 0.2
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    col = nt.nodes.new("ShaderNodeValToRGB")          # colour along the column
    els = col.color_ramp.elements
    els[0].position, els[0].color = 0.0, (0.55, 0.12, 0.02, 1)
    els[1].position, els[1].color = 1.0, (1.0, 0.97, 0.9, 1)
    for pos, c in ((0.4, (1.0, 0.3, 0.04, 1)), (0.75, (1.0, 0.6, 0.2, 1))):
        e = els.new(pos)
        e.color = c
    nt.links.new(sep.outputs["Z"], col.inputs["Fac"])
    nt.links.new(col.outputs["Color"], vol.inputs["Emission Color"])
    # Strength: high at the nozzles, falling off along the column, broken up by noise.
    fall = nt.nodes.new("ShaderNodeMath")
    fall.operation = "POWER"
    fall.inputs[1].default_value = 2.2
    nt.links.new(sep.outputs["Z"], fall.inputs[0])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.55
    nt.links.new(tc.outputs["Generated"], noise.inputs["Vector"])
    nmap = nt.nodes.new("ShaderNodeMapRange")
    nmap.inputs["From Min"].default_value = 0.3
    nmap.inputs["From Max"].default_value = 0.7
    nmap.inputs["To Min"].default_value = 0.35
    nmap.inputs["To Max"].default_value = 1.0
    nt.links.new(noise.outputs["Fac"], nmap.inputs["Value"])
    # Radial falloff: brightest on the axis, soft at the edge (Generated X/Y centred on 0.5).
    rad = nt.nodes.new("ShaderNodeVectorMath")
    rad.operation = "DISTANCE"
    rad.inputs[1].default_value = (0.5, 0.5, 0.0)
    flat = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sep.outputs["X"], flat.inputs["X"])
    nt.links.new(sep.outputs["Y"], flat.inputs["Y"])
    nt.links.new(flat.outputs["Vector"], rad.inputs[0])
    edge = nt.nodes.new("ShaderNodeMapRange")
    edge.inputs["From Min"].default_value = 0.5
    edge.inputs["From Max"].default_value = 0.05
    nt.links.new(rad.outputs["Value"], edge.inputs["Value"])
    m1 = nt.nodes.new("ShaderNodeMath")
    m1.operation = "MULTIPLY"
    nt.links.new(fall.outputs["Value"], m1.inputs[0])
    nt.links.new(nmap.outputs["Result"], m1.inputs[1])
    m2 = nt.nodes.new("ShaderNodeMath")
    m2.operation = "MULTIPLY"
    nt.links.new(m1.outputs["Value"], m2.inputs[0])
    nt.links.new(edge.outputs["Result"], m2.inputs[1])
    m3 = nt.nodes.new("ShaderNodeMath")
    m3.operation = "MULTIPLY"
    m3.inputs[1].default_value = strength
    nt.links.new(m2.outputs["Value"], m3.inputs[0])
    nt.links.new(m3.outputs["Value"], vol.inputs["Emission Strength"])
    # Thin smoke so the column has body where the glow fades.
    dens = nt.nodes.new("ShaderNodeMath")
    dens.operation = "MULTIPLY"
    dens.inputs[1].default_value = smoke
    nt.links.new(edge.outputs["Result"], dens.inputs[0])
    nt.links.new(dens.outputs["Value"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    m["noise_node"] = noise.name                        # the film animates its W to make the flame churn
    return m


def mat_ground(name, color, rough, wet=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, out = _nodes(m)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.08
    noise.inputs["Detail"].default_value = 10.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    col = nt.nodes.new("ShaderNodeValToRGB")
    col.color_ramp.elements[0].color = (*(c * 0.75 for c in color), 1)
    col.color_ramp.elements[1].color = (*(min(1.0, c * 1.2) for c in color), 1)
    nt.links.new(noise.outputs["Fac"], col.inputs["Fac"])
    nt.links.new(col.outputs["Color"], bsdf.inputs["Base Color"])
    # Puddles: where the noise is high the surface turns to a mirror.
    pud = nt.nodes.new("ShaderNodeMapRange")
    pud.inputs["From Min"].default_value = 0.55 - 0.15 * wet
    pud.inputs["From Max"].default_value = 0.6 - 0.15 * wet
    pud.inputs["To Min"].default_value = rough
    pud.inputs["To Max"].default_value = 0.03 if wet > 0 else rough
    nt.links.new(noise.outputs["Fac"], pud.inputs["Value"])
    nt.links.new(pud.outputs["Result"], bsdf.inputs["Roughness"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


# --- Geometry helpers ------------------------------------------------------------------------------------------------
def new_obj(name, bm, mat=None, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
        me.set_sharp_from_angle(angle=math.radians(50.0))       # round parts smooth, corners crisp
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    if mat:
        ob.data.materials.append(mat)
    return ob


def lathe(bm, profile, center=(0, 0, 0), segs=48, cap_bottom=False, cap_top=False):
    """Revolve [(radius, z), ...] around Z at center. Returns the rings of verts."""
    cx, cy, cz = center
    rings = []
    for r, z in profile:
        ring = []
        for i in range(segs):
            a = 2 * math.pi * i / segs
            ring.append(bm.verts.new((cx + r * math.cos(a), cy + r * math.sin(a), cz + z)))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new((a[i], a[j], b[j], b[i]))
    if cap_bottom:
        bm.faces.new(list(reversed(rings[0])))
    if cap_top:
        bm.faces.new(rings[-1])
    return rings


def box(bm, center, size, rot: Matrix | None = None):
    m = Matrix.Translation(Vector(center))
    if rot is not None:
        m = m @ rot.to_4x4()
    m = m @ Matrix.Diagonal((*size, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)


def beam(bm, a, b, w):
    """A square steel member of width w from point a to point b."""
    a, b = Vector(a), Vector(b)
    d = b - a
    length = d.length
    if length < 1e-6:
        return
    rot = d.normalized().to_track_quat("Z", "Y").to_matrix()
    box(bm, (a + b) / 2, (w, w, length), rot)


def rod(bm, a, b, r0, r1=None, segs=12):
    """A round bar from a to b, radius r0 at a and r1 at b."""
    a, b = Vector(a), Vector(b)
    d = b - a
    if d.length < 1e-6:
        return
    m = Matrix.Translation((a + b) / 2) @ d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r0, radius2=r0 if r1 is None else r1,
                          depth=d.length, matrix=m)


def pipe(bm, pts, r, segs=8, steps=6):
    """A bent pipe through the points, its corners rounded into curves."""
    pts = [Vector(p) for p in pts]
    path = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b = pts[i].lerp(pts[i - 1], 0.45), pts[i].lerp(pts[i + 1], 0.45)
        for k in range(steps + 1):
            f = k / steps
            path.append((1 - f) ** 2 * a + 2 * f * (1 - f) * pts[i] + f * f * b)
    path.append(pts[-1])
    rings, side = [], None
    for i, p in enumerate(path):
        d = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        if side is None:
            side = d.orthogonal().normalized()
        side = (side - d * side.dot(d)).normalized()
        up = d.cross(side)
        rings.append([bm.verts.new(p + (side * math.cos(2 * math.pi * k / segs) + up * math.sin(2 * math.pi * k / segs)) * r)
                      for k in range(segs)])
    for a, b in zip(rings, rings[1:]):
        for k in range(segs):
            j = (k + 1) % segs
            bm.faces.new((a[k], a[j], b[j], b[k]))


def torus(bm, center, rad, tube_r, segs=32):
    lathe(bm, [(rad + tube_r * math.cos(2 * math.pi * k / 8), tube_r * math.sin(2 * math.pi * k / 8)) for k in range(9)],
          center, segs)


def prism(bm, sections):
    """Loft closed outlines (each a list of points, all the same count) into a solid, capped at both ends."""
    loops = [[bm.verts.new(p) for p in sec] for sec in sections]
    n = len(loops[0])
    for a, b in zip(loops, loops[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bm.faces.new(list(reversed(loops[0])))
    bm.faces.new(loops[-1])


def corrugated(bm, r, z0, z1, n=132, depth=0.075):
    """The engine bay's inside wall: upright corrugations all the way round, facing the axis."""
    radii = (r, r, r - depth, r - depth)
    lo, hi = ([bm.verts.new((radii[i % 4] * math.cos(2 * math.pi * i / (4 * n)), radii[i % 4] * math.sin(2 * math.pi * i / (4 * n)), z))
               for i in range(4 * n)] for z in (z0, z1))
    for i in range(4 * n):
        j = (i + 1) % (4 * n)
        bm.faces.new((lo[j], lo[i], hi[i], hi[j]))


def thrust_section(wall, dome, r, z0, z_wall, prof, puck_r, ribs, frames):
    """The end of a vehicle seen from below: corrugated skirt wall with ring frames, and above the engines the thrust
    dome's panels with radial ribs running out from the thrust puck."""
    corrugated(wall, r - 0.05, z0 + 0.14, z_wall)
    lathe(wall, [(r, z0), (r - 0.16, z0), (r - 0.16, z0 + 0.14), (r - 0.04, z0 + 0.14)], (0, 0, 0), 128)   # the end flange
    for i in range(72):                                                                       # its bolted tabs
        a = 2 * math.pi * i / 72
        box(wall, ((r - 0.19) * math.cos(a), (r - 0.19) * math.sin(a), z0 + 0.07), (0.08, 0.2, 0.1), Matrix.Rotation(a, 3, "Z"))
    for z in frames:
        lathe(wall, [(r - 0.1, z - 0.07), (r - 0.27, z - 0.07), (r - 0.27, z + 0.07), (r - 0.1, z + 0.07)], (0, 0, 0), 96)
    lathe(dome, list(prof), (0, 0, 0), 96)
    out = [p for p in prof if p[0] >= puck_r - 1e-6]
    for i in range(ribs):
        a = 2 * math.pi * (i + 0.5) / ribs
        for (ra, za), (rb, zb) in zip(out, out[1:]):
            beam(dome, (ra * math.cos(a), ra * math.sin(a), za), (rb * math.cos(a), rb * math.sin(a), zb), 0.07)
    for (ra, za), (rb, zb) in zip(out, out[1:]):                                              # hoop seams between them
        for f in (0.33, 0.66):
            torus(dome, (0, 0, za + (zb - za) * f), ra + (rb - ra) * f, 0.025, 96)
    torus(dome, (0, 0, out[0][1]), puck_r, 0.11, 96)
    lathe(dome, [(puck_r * 0.55, prof[0][1]), (puck_r * 0.55, prof[0][1] - 0.12), (puck_r * 0.45, prof[0][1] - 0.12),
                 (puck_r * 0.45, prof[0][1])], (0, 0, 0), 64)


# --- Raptor engines -----------------------------------------------------------------------------------------------------
# Outside of a Raptor nozzle, throat (0) to exit (1): (share of the length, share of the exit radius). Measured on SpaceX's
# engine bay view of the ship in flight ("Critical Path", 1862 s): it swells fast just below the throat, then curves over
# until its wall runs almost straight down at the exit. The kink at 0.2 on the sea-level bell is the end of its jacket.
BELL_SL = ((0.0, 0.29), (0.06, 0.36), (0.12, 0.46), (0.18, 0.55), (0.227, 0.58), (0.33, 0.65), (0.453, 0.73), (0.58, 0.81),
           (0.70, 0.88), (0.83, 0.94), (0.92, 0.975), (1.0, 1.0))
BELL_VAC = ((0.0, 0.20), (0.05, 0.27), (0.10, 0.36), (0.20, 0.51), (0.30, 0.63), (0.40, 0.715), (0.50, 0.79), (0.65, 0.885),
            (0.80, 0.95), (0.90, 0.98), (1.0, 1.0))
OUTER_EXIT_R = 0.598                        # the booster's outer 20 bells, drawn so they just touch
BELL_SHARE = {False: 0.55, True: 0.70}      # the bell's share of the engine's whole length
VAC_SKIRT = 0.30                            # the vacuum bell is ribbed metal from here down, smooth and dark above


def bell_radius_at(s, vac=False):
    """Radius of the bell as a share of its exit radius, s from the throat (0) to the exit (1)."""
    keys = BELL_VAC if vac else BELL_SL
    s = min(1.0, max(0.0, s))
    for (s0, r0), (s1, r1) in zip(keys, keys[1:]):
        if s <= s1:
            return r0 + (r1 - r0) * (s - s0) / (s1 - s0)
    return keys[-1][1]


def ribbed_skirt(bm, prof, center, ribs=72, depth=0.018):
    """Revolve a profile with fine ribs running down it, like the vacuum Raptor's skirt."""
    n = ribs * 4
    rings = []
    for r, z in prof:
        rings.append([bm.verts.new((center[0] + (r + (depth if i % 4 < 2 else 0.0)) * math.cos(2 * math.pi * i / n),
                                    center[1] + (r + (depth if i % 4 < 2 else 0.0)) * math.sin(2 * math.pi * i / n),
                                    center[2] + z)) for i in range(n)])
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            k = (i + 1) % n
            bm.faces.new((a[i], a[k], b[k], b[i]))


def raptor(bm_bell, bm_hw, x, y, z0, exit_r, length, vac=False, segs=48, bm_skirt=None,
           bm_lining=None):
    """One Raptor at (x, y): bell exit at z0, throat, chamber, then the powerhead with two turbopumps and
    manifolds, as on Raptor 3 (no heat-shield shroud). Bells into bm_bell, hardware into bm_hw, and the ribbed skirt of a
    vacuum bell into bm_skirt. A vacuum bell's pale inside goes into bm_lining. Raptor 3's own look: smooth round
    bodies, ring manifolds round the throat, and two flared feed pipes standing in a V on top."""
    bell_len = length * BELL_SHARE[vac]
    throat_r = exit_r * bell_radius_at(0.0, vac)
    wall = 0.018
    steps = [k / 32 for k in range(33)]                                   # exit (0) up to the throat (1)
    outer = [(exit_r * bell_radius_at(1 - u, vac), u * bell_len) for u in steps]
    inner = [(r - wall, z) for r, z in outer]
    if vac and bm_lining is not None:
        lathe(bm_lining, list(reversed(inner)), (x, y, z0), segs)
        lathe(bm_bell, [inner[0]] + outer, (x, y, z0), segs)
    else:
        lathe(bm_bell, list(reversed(inner)) + outer, (x, y, z0), segs)   # the inside, the lip and the outside
    if vac and bm_skirt is not None:
        low = [(r + 0.012, z) for r, z in outer if z <= bell_len * (1 - VAC_SKIRT)]
        ribbed_skirt(bm_skirt, low, (x, y, z0))
        for s, w in ((VAC_SKIRT, 0.035), (0.62, 0.012), (0.90, 0.045)):   # stiffening rings round the skirt
            r, z = exit_r * bell_radius_at(s, True), bell_len * (1 - s)
            lathe(bm_skirt, [(r, z - 0.04), (r + 0.02 + w, z - 0.02), (r + 0.02 + w, z + 0.02), (r, z + 0.04)], (x, y, z0), segs)
    else:                                                                 # the lip where the jacket ends
        r, z = exit_r * bell_radius_at(0.2), bell_len * 0.8
        lathe(bm_bell, [(r, z - 0.035), (r + 0.028, z - 0.015), (r + 0.028, z + 0.02), (r - 0.02, z + 0.05)], (x, y, z0), segs)
    top = z0 + bell_len
    ch_r = throat_r * 1.55
    lathe(bm_hw, [(throat_r, 0.0), (ch_r, 0.18), (ch_r, 0.55), (ch_r * 1.25, 0.62)], (x, y, top), segs // 2,
          cap_top=True)
    ph = top + 0.62
    hw = length - bell_len - 0.62
    ang = math.atan2(y, x)

    def at(out, side, z):
        """A point beside the engine: `out` away from the vehicle's axis, `side` across, z above the powerhead's foot."""
        return Vector((x + out * math.cos(ang) - side * math.sin(ang), y + out * math.sin(ang) + side * math.cos(ang), ph + z))

    # Powerhead: the injector dome, the two turbopumps beside it, the ring manifolds and the pipes between them.
    lathe(bm_hw, [(ch_r * 1.25, 0.0), (ch_r * 1.25, hw * 0.22), (ch_r * 1.05, hw * 0.42), (ch_r * 0.6, hw * 0.55), (0.02, hw * 0.6)],
          (x, y, ph), segs // 2)
    torus(bm_hw, (x, y, top + 0.02), throat_r + 0.055, 0.06)
    torus(bm_hw, (x, y, top + 0.40), ch_r + 0.03, 0.045)
    torus(bm_hw, (x, y, ph + hw * 0.12), ch_r * 1.3, 0.05)
    for s in (-1, 1):
        big = 1.0 if s < 0 else 0.82                                      # the fuel pump is the slimmer, longer one
        c = ch_r * 1.75
        rod(bm_hw, at(0, s * c, -0.45), at(0, s * c, -0.30), ch_r * 0.34 * big, ch_r * 0.62 * big, 16)
        rod(bm_hw, at(0, s * c, -0.30), at(0, s * c, hw * 0.30), ch_r * 0.62 * big, None, 16)
        rod(bm_hw, at(0, s * c, hw * 0.30), at(0, s * c, hw * 0.42), ch_r * 0.62 * big, ch_r * 0.40 * big, 16)
        rod(bm_hw, at(0, s * c, 0.02), at(0, s * c, 0.09), ch_r * 0.72 * big, None, 16)
        rod(bm_hw, at(0, s * c, hw * 0.36), at(0, s * ch_r * 0.5, hw * 0.36), ch_r * 0.34 * big, None, 12)
        # Feed pipe: up from the pump and outward, flaring to its flange under the thrust structure.
        rod(bm_hw, at(0, s * c * 0.95, hw * 0.40), at(0, s * c * 1.30, hw * 0.92), ch_r * 0.36, ch_r * 0.62, 16)
        rod(bm_hw, at(0, s * c * 1.30, hw * 0.92), at(0, s * c * 1.36, hw), ch_r * 0.74, None, 16)
        pipe(bm_hw, [at(0, s * c, -0.42), at(0.05, s * c * 1.02, -0.95), at(0.02, s * (throat_r + 0.08), -1.0)], 0.05)
        pipe(bm_hw, [at(s * ch_r * 1.2, 0, 0.1), at(s * ch_r * 1.75, s * 0.1, -0.05), at(s * ch_r * 1.6, s * 0.12, -0.5),
                     at(s * (throat_r + 0.03), 0.05, -0.6)], 0.035)
        # Gimbal actuators, down from the thrust structure to the powerhead.
        rod(bm_hw, at(s * 0.55, 0.3, hw + 0.1), at(s * 0.36, 0.2, hw * 0.45), 0.065)
        rod(bm_hw, at(s * 0.36, 0.2, hw * 0.45), at(s * ch_r * 1.15, 0.1, hw * 0.10), 0.035)
    rod(bm_hw, (x, y, ph + hw * 0.55), (x, y, ph + hw + 0.05), ch_r * 0.42, ch_r * 0.6, 16)     # the gimbal block


def booster_layout():
    """33 Raptors: 3 centre (gimballed), 10 middle (gimballed), 20 outer (fixed), as FlightCore's layout."""
    out = []
    for count, rad, phase in ((3, 0.95, 0.0), (10, 2.35, 0.15), (20, 3.85, 0.0)):
        for i in range(count):
            a = phase + 2 * math.pi * i / count
            out.append((rad * math.cos(a), rad * math.sin(a), count))
    return out


def ship_layout():
    sl = [(1.0 * math.cos(2 * math.pi * i / 3), 1.0 * math.sin(2 * math.pi * i / 3), False) for i in range(3)]
    vac = [(3.1 * math.cos(2 * math.pi * i / 3 + math.pi / 3), 3.1 * math.sin(2 * math.pi * i / 3 + math.pi / 3), True)
           for i in range(3)]
    return sl + vac


# --- Vehicles --------------------------------------------------------------------------------------------------------
def hull_rings(bm, r, z0, z1, ring_every=1.8, segs=96):
    lathe(bm, [(r, z0), (r, z1)], (0, 0, 0), segs)
    z = z0 + ring_every
    while z < z1 - 0.2:  # weld seams between the 1.8 m steel rings
        lathe(bm, [(r + 0.012, z - 0.025), (r + 0.012, z + 0.025)], (0, 0, 0), segs)
        z += ring_every


def _clip_line(p, d, poly):
    """Segment of the line p + s*d that lies inside the convex polygon poly (counter-clockwise), or None."""
    lo, hi = -1e9, 1e9
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        nx, ny = -(by - ay), bx - ax                     # inward normal of a counter-clockwise edge
        num = nx * (p[0] - ax) + ny * (p[1] - ay)
        den = nx * d[0] + ny * d[1]
        if abs(den) < 1e-9:
            if num < 0:
                return None
            continue
        t = -num / den
        if den > 0:
            lo = max(lo, t)
        else:
            hi = min(hi, t)
    return (lo, hi) if hi > lo else None


def grid_fin(frame, lattice, a, r, zc, g=None, flange=None):
    """One V3 grid fin standing out from the hull at angle a (radians) with its centre at height zc, as on Boosters 23
    and 24 (2026 photos): a stretched octagon of fine diamond cells, flat on top, inside a solid rim whose lower edge
    is cut into scallops, narrowing at the root to an A-shaped bracket with the catch point. A round flange with a
    toothed ring sits on the hull behind it (into `flange`, which stays put when the fin turns); the shaft and actuator
    are inside the tank, as SpaceX says."""
    flange = flange or frame
    g = g or GRID_FIN
    span, gap, wid, dep, cell, rim = (g[k] for k in ("span", "gap", "w", "depth", "cell", "rim"))
    d, t = Vector((math.cos(a), math.sin(a), 0.0)), Vector((-math.sin(a), math.cos(a), 0.0))
    rz = Matrix.Rotation(a, 3, "Z")
    u0 = 0.30                                  # the bracket reaches from the hull to here

    def world(u, v, w=0.0):
        return d * (r + gap + u) + t * v + Vector((0, 0, zc + w))

    half = [(u0, 0.20), (u0 + 1.0, 0.5), (span - 1.0, 0.5), (span, 0.27)]
    outline = [(u, -f * wid) for u, f in half] + [(u, f * wid) for u, f in reversed(half)]      # counter-clockwise
    pitch = cell / math.sqrt(2.0)              # between crossings, across the panel
    mid = (u0 + span) / 2
    top = dep / 2

    def tooth(f):
        """How deep a web or the rim reaches below the flat top, f from one crossing (0) to the next (1)."""
        q = 2.0 * min(1.0, max(0.0, f)) - 1.0          # round arches between sharp points (SpaceX's Booster 19 photos)
        return rim + (dep - rim) * (1.0 - math.cos(math.pi * q / 2))

    def strip(bm, pts, depths):
        vs = [(bm.verts.new(world(u, v, top - q)), bm.verts.new(world(u, v, top))) for (u, v), q in zip(pts, depths)]
        for (a0, b0), (a1, b1) in zip(vs, vs[1:]):
            bm.faces.new((a0, a1, b1, b0))

    for sgn in (1, -1):
        dirv = (1 / math.sqrt(2), sgn / math.sqrt(2))
        for k in range(-30, 31):
            p = (mid + k * pitch, 0.0)
            seg = _clip_line(p, dirv, outline)
            if not seg:
                continue
            s0, s1 = seg
            # Crossings with the other family sit every `cell` / 1 along the line; s = 0 is on the centreline, a crossing.
            grid = [cell * j / 2 for j in range(-40, 41)]
            cuts = sorted([s0, s1] + [x for x in grid if s0 < x < s1])
            for x0, x1 in zip(cuts, cuts[1:]):
                if x1 - x0 < 1e-6:
                    continue
                j0 = math.floor((x0 + x1) / cell) * cell / 2
                pts, deps = [], []
                for i in range(13):
                    sx = x0 + (x1 - x0) * (1 - math.cos(math.pi * i / 12)) / 2      # closer steps by the points
                    pts.append((p[0] + dirv[0] * sx, p[1] + dirv[1] * sx))
                    deps.append(tooth((sx - j0) / (cell / 2)) * 0.94)
                strip(lattice, pts, deps)
    for i in range(len(outline)):                                   # the rim: two walls and the flat edge between them
        (ua, va), (ub, vb) = outline[i], outline[(i + 1) % len(outline)]
        length = math.hypot(ub - ua, vb - va)
        teeth = max(1, round(length / (cell / 2)))
        nx, ny = -(vb - va) / length * 0.05, (ub - ua) / length * 0.05                         # inward
        n = teeth * 10
        fs = [(k // 10 + (1 - math.cos(math.pi * (k % 10) / 10)) / 2) / teeth for k in range(n + 1)]
        deps = [tooth((f * teeth) % 1.0 if k < n else 1.0) for k, f in enumerate(fs)]
        outer = [(ua + (ub - ua) * f, va + (vb - va) * f) for f in fs]
        inner = [(u + nx, v + ny) for u, v in outer]
        strip(frame, outer, deps)
        strip(frame, inner, deps)
        frame.faces.new([frame.verts.new(world(*q, top)) for q in (outer[0], outer[-1], inner[-1], inner[0])])
        lo = [(frame.verts.new(world(*o, top - q)), frame.verts.new(world(*n_, top - q))) for o, n_, q in zip(outer, inner, deps)]
        for (a0, b0), (a1, b1) in zip(lo, lo[1:]):
            frame.faces.new((a0, b0, b1, a1))
    # The A-shaped bracket: two legs from the shaft to the panel's root corners, a cross-piece, and the catch point.
    for s in (-1, 1):
        beam(frame, world(-gap, s * 0.12), world(u0 + 0.1, s * wid * 0.19), 0.30)
    box(frame, world(u0 + 0.04, 0.0, 0.0), (0.16, wid * 0.40, dep * 0.9), rz)
    box(frame, world(0.10, 0.0, 0.0), (0.4, 0.75, 0.55), rz)
    box(frame, world(0.28, 0.0, top + 0.03), (0.5, 0.8, 0.3), rz)
    hub = Vector((0, 0, zc))
    rod(flange, hub + d * (r - 0.05), hub + d * (r + 0.05), 0.82, None, 48)
    rod(flange, hub + d * (r + 0.05), hub + d * (r + 0.13), 0.62, None, 40)
    rod(frame, hub + d * (r + 0.1), world(0.1, 0.0), 0.34, None, 24)
    for k in range(40):
        q = 2 * math.pi * k / 40
        box(flange, hub + d * (r + 0.03) + (t * math.cos(q) + Vector((0, 0, 1)) * math.sin(q)) * 0.84, (0.08, 0.06, 0.06), rz)


def chine(bm, deg, z0, z1, r, out=1.2, hw_in=0.95, hw_out=0.6):
    """One of the booster's long wedge-shaped chines, its top slanting back to the hull, with panel seams and fine ribs."""
    a = math.radians(deg)
    d, t = Vector((math.cos(a), math.sin(a), 0.0)), Vector((-math.sin(a), math.cos(a), 0.0))
    foot = math.sqrt(r * r - hw_in * hw_in) - 0.04

    def sec(z, f, grow=0.0):
        o = r + (out - 0.04) * f + 0.04 + grow
        return [d * foot + t * -(hw_in + grow) + Vector((0, 0, z)), d * o + t * -(hw_out + grow) + Vector((0, 0, z)),
                d * o + t * (hw_out + grow) + Vector((0, 0, z)), d * foot + t * (hw_in + grow) + Vector((0, 0, z))]

    za, zb = z0 + 1.3, z1 - 2.7
    prism(bm, [sec(z0, 0.05), sec(za, 1.0), sec(zb, 1.0), sec(z1, 0.0)])
    z, k = za + 0.1, 0
    while z < zb - 0.1:
        h_, g_ = (0.09, 0.035) if k % 6 == 0 else (0.035, 0.012)
        lo, hi = ([bm.verts.new(p) for p in sec(q, 1.0, g_)] for q in (z, z + h_))
        for i in range(3):
            bm.faces.new((lo[i], lo[i + 1], hi[i + 1], hi[i]))
        bm.faces.new(list(reversed(lo)))
        bm.faces.new(hi)
        z, k = z + 0.3, k + 1


def hull_text(bm, text, r, ang, z, height):
    """Painted lettering wrapped round the hull, centred at angle ang with its foot at z."""
    cu = bpy.data.curves.new("Lettering", "FONT")
    cu.body, cu.size, cu.align_x = text, height * 1.4, "CENTER"
    ob = bpy.data.objects.new("Lettering", cu)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(ob)
    vs = [bm.verts.new((r * math.cos(ang + v.co.x / r), r * math.sin(ang + v.co.x / r), z + v.co.y)) for v in me.vertices]
    for p in me.polygons:
        bm.faces.new([vs[i] for i in p.vertices])
    bpy.data.meshes.remove(me)


def stringer_band(bm, r, z, height, count, arc=(0.0, 360.0)):
    """A band of short upright stringers welded round the hull over a dome's edge."""
    for i in range(count):
        a = math.radians(arc[0] + (arc[1] - arc[0]) * (i + 0.5) / count)
        box(bm, ((r + 0.035) * math.cos(a), (r + 0.035) * math.sin(a), z), (0.07, 0.09, height), Matrix.Rotation(a, 3, "Z"))


def weld_marks(bm, r, edge, z0):
    """The spot welds that show on the booster's skin (SpaceX's Booster 19 photos): columns of short dashes on the top
    barrel, where the stringers inside are welded on, rosettes round the vents, and ladder-like seams down the hull."""
    def dash(a, z, w, h_, turn=0.0):
        c = Vector((math.cos(a), math.sin(a), 0.0)) * (r + 0.006) + Vector((0, 0, z))
        t = Vector((-math.sin(a), math.cos(a), 0.0))
        x = (t * math.cos(turn) + Vector((0, 0, math.sin(turn)))) * w / 2
        y = (Vector((0, 0, math.cos(turn))) - t * math.sin(turn)) * h_ / 2
        bm.faces.new([bm.verts.new(p) for p in (c - x - y, c + x - y, c + x + y, c - x + y)])

    vents = [2 * math.pi * i / 10 for i in range(10)]                    # as build_booster puts them
    zv = edge - 1.75
    for k in range(96):
        a = 2 * math.pi * (k + 0.5) / 96
        near = min(abs((a - v + math.pi) % (2 * math.pi) - math.pi) for v in vents) * r
        for j in range(52):
            z = edge - 0.75 - 0.19 * j
            if near > 0.75 or abs(z - zv) > 0.75:
                dash(a, z, 0.085, 0.032)
    for q in (0.12, 0.30, 0.55):                                         # rows round the edge of the dome
        for k in range(150):
            dash(2 * math.pi * k / 150, edge - q, 0.11, 0.035)
    for v in vents:
        for rad, n in ((0.50, 16), (0.62, 20)):
            for k in range(n):
                q = 2 * math.pi * k / n
                dash(v + rad * math.cos(q) / r, zv + rad * math.sin(q), 0.10, 0.032, q + math.pi / 2)
        for row in range(2):
            for k in range(4):
                dash(v + (k - 1.5) * 0.17 / r, zv - 1.05 - 0.1 * row, 0.13, 0.04)
    ring, z = 0, z0
    while z + 1.8 < edge:                                                # one ladder seam in every ring, staggered
        for base in (0.6, 0.6 + math.pi):
            for k in range(20):
                dash(base + (0.55 if ring % 2 else 0.0), z + 0.10 + 0.085 * k, 0.24, 0.035)
        z, ring = z + 1.8, ring + 1


def hot_stage_truss(steel, dark, dome, r, h):
    """V3's hot-stage: 20 pairs of round struts from clevis feet in the hull's top edge to one ring, and the forward
    dome standing bare inside it, so the ship's engines can fire through (photos of Boosters 23 and 24, 2026)."""
    edge = h - TRUSS_H
    lathe(steel, [(r, h - 0.45), (r, h), (r - 0.32, h), (r - 0.32, h - 0.45), (r, h - 0.45)], (0, 0, 0), 128)
    for q in (0.12, 0.33):
        torus(steel, (0, 0, h - q), r + 0.005, 0.018, 128)
    lathe(steel, [(r, edge), (r - 0.10, edge), (r - 0.10, edge - 0.5)], (0, 0, 0), 128)
    top_r, foot_r = r - 0.16, r - 0.08
    n = 20
    for i in range(n):
        am = 2 * math.pi * i / n                                     # the foot, and half a bay either side the ring
        foot = Vector((foot_r * math.cos(am), foot_r * math.sin(am), edge + 0.02))
        side = Vector((-math.sin(am), math.cos(am), 0.0))
        for s in (-1, 1):
            at_ = am + s * (math.pi / n - 0.028)
            a = foot + side * (s * 0.075)
            b = Vector((top_r * math.cos(at_), top_r * math.sin(at_), h - 0.43))
            p, q = a.lerp(b, 0.16), a.lerp(b, 0.90)
            rod(steel, a, p, 0.055, 0.125, 14)
            rod(steel, p, q, 0.125, None, 14)
            rod(steel, q, b, 0.125, 0.06, 14)
        rz = Matrix.Rotation(am, 3, "Z")
        for s in (-1, 1):                                            # the clevis: two cheeks and the block between
            c = foot + side * (s * 0.125)
            box(dark, (c.x, c.y, edge - 0.38), (0.24, 0.05, 1.0), rz)
        box(dark, (foot.x, foot.y, edge - 0.45), (0.16, 0.22, 0.75), rz)
    ch = 2.15                                                        # the dome's rise above the edge
    rd = r - 0.10
    dome_r = lambda f: rd * math.cos(f * math.pi / 2)  # noqa: E731
    prof = [(max(0.02, dome_r(k / 24)), edge + ch * math.sin(k / 24 * math.pi / 2)) for k in range(25)]
    lathe(dome, prof, (0, 0, 0), 96)
    for i in range(16):                                              # gore seams, then the crown's ring
        a = 2 * math.pi * i / 16
        c, s_ = math.cos(a), math.sin(a)
        path = [((rr + 0.004) * c, (rr + 0.004) * s_, z + 0.004) for rr, z in prof[:18]]
        for u, v in zip(path, path[1:]):
            beam(dome, u, v, 0.035)
    torus(dome, (0, 0, prof[17][1]), prof[17][0], 0.03, 64)


def build_booster(name="SuperHeavy", base=(0, 0, 0), firing=False, fin_angles_deg=None):
    """fin_angles_deg: where the grid fins stand around the hull, degrees from +X, the middle one second. A V3 booster has three: two
    opposite each other, which land on the catch arms, and one halfway between, leaving one side open (the default,
    as in SpaceX's Booster 23 photos and the X Pulse Booster 23 teardown)."""
    r = VEHICLE["diameter"] / 2
    h = VEHICLE["booster_h"]
    drop = VEHICLE["booster_drop"]
    steel, dark, bells, hw, bay, dome, cream, welds = (bmesh.new() for _ in range(8))
    hull_rings(steel, r, drop, h - TRUSS_H)
    # Seen from below: the corrugated skirt, the puck the 13 inner engines hang from and the ring the outer 20 hang from.
    thrust_section(bay, dome, r, drop, 3.45, [(0.0, 3.12), (2.95, 3.12), (3.1, 3.4), (r - 0.05, 3.45)], 2.95, 20, (2.2, 3.1))
    hot_stage_truss(steel, dark, cream, r, h)
    weld_marks(welds, r, h - TRUSS_H, drop)
    # Grid fins, catch pins, chines.
    angles = [math.radians(d) for d in (fin_angles_deg or BOOSTER_FIN_ANGLES)]
    fins = []                                  # each fin is its own object, so set_fins can turn it on its shaft
    for a in angles:
        fin = bmesh.new()
        grid_fin(fin, fin, a, r, h - GRID_FIN["down"], None, dark)
        place = Matrix.Translation((0, 0, h - GRID_FIN["down"])) @ Matrix.Rotation(a, 4, "Z")
        bmesh.ops.transform(fin, matrix=place.inverted(), verts=fin.verts[:])
        fins.append(fin)
    turn = math.degrees(angles[1]) - 90.0      # everything else round the hull goes by the middle fin
    for deg, top in BOOSTER_CHINES:
        chine(steel, deg + turn, drop + 0.5, top, r)
    # The cable tray up the side away from the middle fin, in clamped lengths.
    a_rw = math.radians(270.0 + turn)
    rot = Matrix.Rotation(a_rw, 3, "Z")
    d_rw = Vector((math.cos(a_rw), math.sin(a_rw), 0.0))
    z_top = h - TRUSS_H - 9.4
    t_rw = Vector((-d_rw.y, d_rw.x, 0.0))
    ax, p_r = d_rw * (r + 0.20), 0.36                             # the long pod with pointed ends above the tray
    zs = (z_top - 0.4, z_top + 1.6, h - TRUSS_H - 3.0, h - TRUSS_H - 1.2)
    for za_, zb_, ra_, rb_ in ((zs[0], zs[1], 0.03, p_r), (zs[1], zs[2], p_r, p_r), (zs[2], zs[3], p_r, 0.03)):
        rod(steel, ax + Vector((0, 0, za_)), ax + Vector((0, 0, zb_)), ra_, rb_, 28)
    for q in range(6):
        torus(steel, tuple(ax + Vector((0, 0, zs[1] + (zs[2] - zs[1]) * q / 5))), p_r + 0.004, 0.014, 28)
    ax = d_rw * (r + 0.17) + t_rw * 0.72                              # and the pipe beside it, bent into the hull at the top
    pipe(steel, [ax + Vector((0, 0, z_top - 2.0)), ax + Vector((0, 0, h - TRUSS_H - 2.2)), ax + Vector((0, 0, h - TRUSS_H - 1.8)),
                 d_rw * (r - 0.1) + t_rw * 0.72 + Vector((0, 0, h - TRUSS_H - 1.6))], 0.11, 14)
    for q in range(4):
        rod(steel, ax + Vector((0, 0, z_top + 0.6 + 1.9 * q)), ax + Vector((0, 0, z_top + 0.75 + 1.9 * q)), 0.15, None, 16)
    box(steel, d_rw * (r + 0.13) + Vector((0, 0, (3.0 + z_top) / 2)), (0.30, 0.62, z_top - 3.0), rot)
    z = 3.4
    while z < z_top:
        box(steel, d_rw * (r + 0.15) + Vector((0, 0, z)), (0.40, 0.80, 0.10), rot)
        z += 1.8
    stringer_band(steel, r, 42.0, 1.2, 90)                       # over the common dome
    for i in range(24):                                          # small vents below the band, and the header vents on top
        a = math.radians(7.5 + 15.0 * i)
        d_ = Vector((math.cos(a), math.sin(a), 0.0))
        if i % 3:
            rod(dark, d_ * (r - 0.05) + Vector((0, 0, 40.6)), d_ * (r + 0.06) + Vector((0, 0, 40.6)), 0.12)
        if i < 10:                                               # under every other clevis of the truss
            a = math.radians(36.0 * i)
            d_ = Vector((math.cos(a), math.sin(a), 0.0))
            c = d_ * r + Vector((0, 0, h - TRUSS_H - 1.75))
            rod(steel, c - d_ * 0.05, c + d_ * 0.03, 0.42, None, 6)
            rod(dark, c, c + d_ * 0.045, 0.21, None, 20)
            rod(steel, c, c + d_ * 0.07, 0.13, None, 16)
    for dq in BOOSTER_QD_DEG:                                    # the two plates the pad's quick disconnects mate with
        a = math.radians(90.0 + dq + turn)
        d_, t_ = Vector((math.cos(a), math.sin(a), 0.0)), Vector((-math.sin(a), math.cos(a), 0.0))
        c = d_ * r + Vector((0, 0, BOOSTER_QD_Z))
        prism(steel, [[c + d_ * o + t_ * y + Vector((0, 0, z)) for y, z in
                       ((-0.62, -0.68), (0.62, -0.68), (0.95, -0.4), (0.95, 0.5), (0.62, 0.85), (-0.62, 0.85), (-0.95, 0.5), (-0.95, -0.4))]
                      for o in (-0.15, 0.05)])
        for y, z, p_r in ((-0.42, 0.42, 0.27), (0.45, 0.45, 0.18), (0.05, 0.55, 0.09), (-0.35, -0.3, 0.1), (0.0, -0.25, 0.1),
                          (0.35, -0.2, 0.1), (0.6, -0.15, 0.1)):
            p = c + t_ * y + Vector((0, 0, z))
            rod(dark, p, p + d_ * 0.09, p_r, None, 20)
    for c_deg, half in ((90.0, 40.0), (-13.0, 27.0), (193.0, 27.0), (270.0, 14.0)):    # black panels between the chines
        c_deg, rows = c_deg + turn, []
        for z, f in ((drop + 0.12, 1.0), (drop + 1.2, 0.84), (drop + 2.1, 0.68)):
            rows.append([dark.verts.new(((r + 0.02) * math.cos(math.radians(c_deg + half * f * (k / 10 - 1))),
                                         (r + 0.02) * math.sin(math.radians(c_deg + half * f * (k / 10 - 1))), z)) for k in range(21)])
        for lo, hi in zip(rows, rows[1:]):
            for k in range(20):
                dark.faces.new((lo[k], lo[k + 1], hi[k + 1], hi[k]))
    for c_deg in (-13.0, 193.0):
        hull_text(dark, BOOSTER_NAME, r + 0.014, math.radians(c_deg + turn), 4.45, 0.85)
    for (x, y, ring) in booster_layout():
        raptor(bells, hw, x, y, 0.0, OUTER_EXIT_R if ring == 20 else VEHICLE["sl_exit_r"], VEHICLE["raptor_len"])   # 20 just touch
    obs = [new_obj(name + "_Steel", steel, mat_metal("Stainless", (0.78, 0.78, 0.80), 0.22, streak=True)),
           new_obj(name + "_Dark", dark, mat_metal("DarkSteel", (0.08, 0.08, 0.09), 0.5, 0.6)),
           new_obj(name + "_Bells", bells, mat_bell()),
           new_obj(name + "_Engines", hw, mat_metal("EngineHardware", (0.36, 0.35, 0.33), 0.35, 0.9)),
           new_obj(name + "_Bay", bay, mat_metal("BayWall", (0.34, 0.29, 0.24), 0.42, 0.85)),
           new_obj(name + "_ThrustDome", dome, mat_metal("ThrustDome", (0.62, 0.61, 0.58), 0.34, 0.9)),
           new_obj(name + "_Welds", welds, mat_metal("WeldMark", (0.33, 0.32, 0.30), 0.55, 0.8), False),
           new_obj(name + "_ForwardDome", cream, mat_metal("DomeCream", (0.70, 0.68, 0.60), 0.55, 0.15))]
    for i, (a, fin) in enumerate(zip(angles, fins)):
        o = new_obj(f"{name}_GridFin{i}", fin, bpy.data.materials["DarkSteel"])
        o.location, o.rotation_euler, o["grid_fin"] = (0, 0, h - GRID_FIN["down"]), (0, 0, a), i
        obs.append(o)
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    for o in obs:
        o.parent = root
    root.location = base
    return root


NOSE_BLUNT = 1.3                          # m the rounded tip stands below the nose curve's own point (catch views)
PIN_OUT, PIN_H, PIN_W = 0.40, 0.42, 1.43  # how far each catch fitting reaches past the full-width hull below it, its pin's height, its width
PIN_L = 1.40                            # length of the tiled housing that ramps out over each catch fitting (Ship 39 flap camera)
SHIP_PIN_Z = 39.6                       # underside of the ship's catch pins above its base
FWD_FLAP_Z = (42.5, 48.6)               # the forward flaps' root, bottom and top: above the catch pins (Ship 39 front view)
BLACK_STRIP = (88.0, 106.0, 6.6, 47.0)  # smooth black skin between the tiles and the bare steel: degrees round, bottom, top


def ogive_r(z, r, h, z_start):
    if z <= z_start:
        return r
    # A tangent ogive whose point would lie NOSE_BLUNT above the real tip, closed by the sphere that touches it
    # smoothly and tops out at h: the flight photos show a rounded nose, not a needle.
    top = h - z_start
    length = top + NOSE_BLUNT
    rho = (r * r + length * length) / (2 * r)              # the ogive's arc, centred rho - r beyond the axis
    cap = (top * top + (rho - r) ** 2 - rho * rho) / (2 * (top - rho))
    x = min(z - z_start, top)
    if x > (top - cap) * rho / (rho - cap):                # above where the arc and the sphere touch
        return max(0.06, math.sqrt(max(0.0, cap * cap - (x - (top - cap)) ** 2)))
    return max(0.06, math.sqrt(max(0.0, rho * rho - x * x)) + r - rho)

# --- Heat-shield tiles -------------------------------------------------------------------------------------------
# Each tile is its own small slab with a gap round it, so the paler felt shows between them as on the real ship.
# Sizes are estimates: about 18,000 tiles over the windward half puts a body tile near 0.3 m across its flats.
# The tiles sit almost edge to edge, so only thin dark lines show between them; the flaps carry the same hexagons
# as the body, with smaller tiles along the jagged edge where the tiles meet the bare steel and round each flap.
TILE = {"a": 0.175, "gap": 0.0045, "thick": 0.05, "seam_band": 0.55, "seam_a": 0.085,
        "flap_a": 0.175, "flap_stretch": 1.0, "flap_band": 0.2, "flap_gap": 0.0045, "tip_r": 1.35, "tip_row": 0.3}


def _hex_lattice(u0, u1, v0, v1, a, stretch=1.0):
    """Pointy-topped hexagons of circumradius a (stretched along v), as (centre, corners) in (u, v)."""
    dx, dy = math.sqrt(3.0) * a, 1.5 * a * stretch
    for row in range(int(math.floor(v0 / dy)) - 1, int(math.ceil(v1 / dy)) + 2):
        off = dx / 2 if row % 2 else 0.0
        for col in range(int(math.floor(u0 / dx)) - 1, int(math.ceil(u1 / dx)) + 2):
            cu, cv = col * dx + off, row * dy
            yield (cu, cv), [(cu + a * math.cos(math.radians(30 + 60 * k)),
                              cv + a * stretch * math.sin(math.radians(30 + 60 * k))) for k in range(6)]


def _tile(bm, shade_layer, rnd, centre, corners, mapf, gap, thick):
    """One tile: the outline pulled in by the gap, mapped onto the surface, raised by thick with a chamfered top."""
    cu, cv = centre
    size = max(math.hypot(x - cu, y - cv) for x, y in corners)
    k0 = max(0.5, 1.0 - gap / size)
    k1 = max(0.4, k0 - 0.08 * thick / size)
    base, top = [], []
    for x, y in corners:
        p0, n0 = mapf(cu + (x - cu) * k0, cv + (y - cv) * k0)
        p1, n1 = mapf(cu + (x - cu) * k1, cv + (y - cv) * k1)
        base.append(bm.verts.new(p0))
        top.append(bm.verts.new(p1 + n1 * thick))
    shade = rnd.random() ** 1.6 * 0.9
    if rnd.random() < 0.002:
        shade = 1.0                                      # a few paler replacement tiles
    faces = [bm.faces.new(top)]
    for i in range(len(top)):
        j = (i + 1) % len(top)
        faces.append(bm.faces.new((base[i], base[j], top[j], top[i])))
    for f in faces:
        f[shade_layer] = shade


def _in_poly(pt, poly):
    x, y = pt
    inside = False
    for i in range(len(poly)):
        (x0, y0), (x1, y1) = poly[i - 1], poly[i]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


def _edge_dist(pt, poly):
    best = 1e9
    for i in range(len(poly)):
        (x0, y0), (x1, y1) = poly[i - 1], poly[i]
        dx, dy = x1 - x0, y1 - y0
        t = max(0.0, min(1.0, ((pt[0] - x0) * dx + (pt[1] - y0) * dy) / max(1e-9, dx * dx + dy * dy)))
        best = min(best, math.hypot(pt[0] - x0 - t * dx, pt[1] - y0 - t * dy))
    return best


class _Taken:
    """Where the larger tiles already sit, so the small ones only fill what is left."""

    def __init__(self, cell):
        self.cell, self.grid = cell, {}

    def add(self, c, rad):
        k = (int(math.floor(c[0] / self.cell)), int(math.floor(c[1] / self.cell)))
        self.grid.setdefault(k, []).append((c, rad))

    def hits(self, pts):
        for p in pts:
            kx, ky = int(math.floor(p[0] / self.cell)), int(math.floor(p[1] / self.cell))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for c, rad in self.grid.get((kx + dx, ky + dy), ()):
                        if math.hypot(p[0] - c[0], p[1] - c[1]) < rad:
                            return True
        return False


def _fill_small(bm, layer, rnd, taken, u0, u1, v0, v1, ok, mapf):
    """Small hexagons wherever ok() allows and no larger tile covers their centre. They sit a little lower, so where
    one runs under a larger tile's edge it tucks beneath it and no gap is left where the tile shapes change."""
    t = TILE
    for c, cs in _hex_lattice(u0, u1, v0, v1, t["seam_a"]):
        if not ok(cs) or taken.hits([c]):
            continue
        _tile(bm, layer, rnd, c, cs, mapf, t["gap"], t["thick"] * 0.8)


def tile_flap(bm, layer, rnd, outline, mapf):
    """A flap's tiles: the body's hexagons edge to edge, and small ones filling the band round its edges."""
    t = TILE
    us, vs = [p[0] for p in outline], [p[1] for p in outline]
    taken = _Taken(t["flap_a"] * 2)
    for c, cs in _hex_lattice(min(us), max(us), min(vs), max(vs), t["flap_a"], t["flap_stretch"]):
        if all(_in_poly(q, outline) for q in cs) and min(_edge_dist(q, outline) for q in cs) >= t["flap_band"] * 0.5:
            _tile(bm, layer, rnd, c, cs, mapf, t["flap_gap"], t["thick"])
            taken.add(c, t["flap_a"] * 0.8)
    _fill_small(bm, layer, rnd, taken, min(us), max(us), min(vs), max(vs),
                lambda cs: all(_in_poly(q, outline) for q in cs), mapf)


def tile_ship_body(bm, layer, rnd, r, h, z_og, z0):
    """The windward half's tiles: body hexagons, small hexagons along the edge with the bare steel and in bands
    across the ring seams (as on Ship 43 rolling to the pad, Dec 19, 2026), and rings of fitted tiles round the nose
    tip where the hexagons would get too narrow."""
    t = TILE

    def radius(z):
        return ogive_r(z, r, h, z_og)

    def mapf(u, v):
        rr = radius(v)
        ang = u / rr
        slope = (radius(v + 0.05) - radius(v - 0.05)) / 0.1
        n = Vector((math.cos(ang), math.sin(ang), -slope)).normalized()
        return Vector((rr * math.cos(ang), rr * math.sin(ang), v)), n

    lo, hi = z0, z_og
    while radius(hi) > t["tip_r"]:
        hi += 0.05
    z_tip = hi                                            # where the fitted nose-tip rings take over
    bands = [z for z in (z0 + 9.0, z0 + 18.0, z0 + 27.0, z_og) if z < z_tip - 1.0]
    umax = r * math.pi / 2
    taken = _Taken(t["a"] * 2)

    def inside(cs, margin):
        return all(lo <= v <= z_tip and abs(u) <= radius(v) * math.pi / 2 - margin for u, v in cs)

    for c, cs in _hex_lattice(-umax, umax, lo, z_tip, t["a"]):
        if not inside(cs, t["seam_band"]) or max(v for _, v in cs) > z_tip - 0.05:
            continue
        if any(abs(v - zb) < t["seam_band"] * 0.45 for _, v in cs for zb in bands):
            continue
        _tile(bm, layer, rnd, c, cs, mapf, t["gap"], t["thick"])
        taken.add(c, t["a"] * 0.8)
    _fill_small(bm, layer, rnd, taken, -umax, umax, lo, z_tip, lambda cs: inside(cs, 0.02), mapf)

    # Nose tip: rings of fitted four-sided tiles, fewer to a ring as the nose narrows.
    def mapa(ang, v):
        rr = radius(v)
        slope = (radius(v + 0.05) - radius(v - 0.05)) / 0.1
        n = Vector((math.cos(ang), math.sin(ang), -slope)).normalized()
        return Vector((rr * math.cos(ang), rr * math.sin(ang), v)), n

    v = z_tip
    ring = 0
    while radius(v) > 0.25:
        slope = (radius(v) - radius(v + 0.02)) / 0.02
        v1 = min(h - 0.004, v + t["tip_row"] / math.sqrt(1.0 + slope * slope))   # rows of even width over the round tip
        n = max(3, int(round(math.pi * radius(v) / 0.3)))
        stagger = 0.5 if ring % 2 else 0.0
        for i in range(n):
            a0 = -math.pi / 2 + math.pi * (i + stagger * (i > 0)) / n
            a1 = -math.pi / 2 + math.pi * min(n, i + 1 + stagger * (i + 1 < n)) / n
            c = ((a0 + a1) / 2, (v + v1) / 2)
            scale = radius(c[1])
            cs_m = [(x * scale, y) for x, y in [(a0, v), (a1, v), (a1, v1), (a0, v1)]]
            _tile(bm, layer, rnd, (c[0] * scale, c[1]), cs_m,
                  lambda uu, vv, s_=scale: mapa(uu / s_, vv), t["gap"], t["thick"])
        v, ring = v1, ring + 1


def _curved_tile(bm, layer, rnd, centre, corners, mapf, gap, thick, rings=4, per_side=5):
    """A tile that follows a curved surface: the same outline as _tile's, its face divided so that it bends."""
    cu, cv = centre
    k0 = 1.0 - gap / max(math.hypot(x - cu, y - cv) for x, y in corners)
    edge = [(a[0] + (b[0] - a[0]) * i / per_side, a[1] + (b[1] - a[1]) * i / per_side)
            for a, b in zip(corners, corners[1:] + corners[:1]) for i in range(per_side)]

    def put(k, lift):
        out = []
        for x, y in edge:
            p, n = mapf(cu + (x - cu) * k0 * k, cv + (y - cv) * k0 * k)
            out.append(bm.verts.new(p + n * lift))
        return out
    loops = [put(1.0, 0.0), put(1.0, thick * 0.8), put(0.97, thick)] + [put(1 - (j + 1) / rings, thick) for j in range(rings - 1)]
    p, n = mapf(cu, cv)
    mid = bm.verts.new(p + n * thick)
    m = len(edge)
    faces = [bm.faces.new((a[i], a[(i + 1) % m], b[(i + 1) % m], b[i])) for a, b in zip(loops, loops[1:]) for i in range(m)]
    faces += [bm.faces.new((loops[-1][i], loops[-1][(i + 1) % m], mid)) for i in range(m)]
    shade = rnd.random() ** 1.6 * 0.9
    for f in faces:
        f[layer] = shade
        f.smooth = True


def catch_fitting(heat, layer, rnd, black, hw, side, radius):
    """One of the two points the ship hangs from, just under the forward flaps: a tiled housing that ramps smoothly out of
    the hull toward the tail and ends in a hood, open underneath. Seen from above, the hood is a lopsided wedge with a
    blunt tip: its leeward flank is short and steep, its windward flank long and shallow. The rail bears on the hood's rim,
    and in the groove behind it sits the steel pin. The ramp is read off SpaceX's photo from Ship 39's flap camera, the wedge
    off Ship 42's flap camera as it settled on the rails; one tile is about 0.3 m across, which gives the size."""
    z0 = SHIP_PIN_Z
    # Across the fitting, u from the leeward edge to the windward one: how far out, as a share of its full height. The nose
    # already tapers here, so the hood stands that much more off the hull to reach PIN_OUT past the full width below it.
    flank = ((-0.55, 0.0), (-0.46, 0.12), (-0.38, 0.34), (-0.29, 0.68), (-0.20, 0.94), (-0.11, 1.0), (-0.02, 0.97),
             (0.10, 0.87), (0.45, 0.47), (0.72, 0.15), (0.88, 0.0))
    u0, u1 = flank[0][0], flank[-1][0]
    stand = PIN_OUT + VEHICLE["diameter"] / 2 - radius(z0)

    def rim(u):                                             # the hood's lower edge, its corners rounded up
        k = min(1.0, abs(2 * u - u0 - u1) / (u1 - u0))
        return 0.10 * max(0.0, (k - 0.55) / 0.45) ** 2

    def wedge(u):
        if not flank[0][0] < u < flank[-1][0]:
            return 0.0
        i = next(i for i, (x, _) in enumerate(flank) if u <= x)
        pts = [flank[max(0, min(len(flank) - 1, i + d))] for d in (-2, -1, 0, 1)]
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = pts
        h_ = x2 - x1
        m1, m2 = (y2 - y0) / (x2 - x0) * h_, (y3 - y1) / (x3 - x1) * h_
        q = (u - x1) / h_
        return max(0.0, y1 * (2 * q ** 3 - 3 * q * q + 1) + m1 * (q ** 3 - 2 * q * q + q) + y2 * (3 * q * q - 2 * q ** 3) + m2 * (q ** 3 - q * q))

    def rise(u, v):
        """Height off the hull at u across, v up from the pin's underside."""
        k = min(1.0, max(0.0, 1.0 - v / PIN_L))
        along = min(1.0, k * k * (3 - 2 * k) * 1.12)
        return stand * along * wedge(u)

    def at(u, v, lift=0.0):
        rr = radius(z0 + v)
        a = u / rr
        q = rr + 0.03 + rise(u, v) + lift
        return Vector((q * math.sin(a), side * q * math.cos(a), z0 + v))

    def mapf(u, v):
        d = 0.02
        n = (at(u + d, v) - at(u - d, v)).cross(at(u, v + d) - at(u, v - d)).normalized()
        out = Vector((0.0, side, 0.0))
        return at(u, v), n if n.dot(out) > 0 else -n
    nu, nv = 40, 24
    us = [u0 + (u1 - u0) * i / nu for i in range(nu + 1)]
    grid = [[black.verts.new(at(u, rim(u) + (PIN_L - rim(u)) * j / nv)) for u in us] for j in range(nv + 1)]
    for a, b in zip(grid, grid[1:]):
        for i in range(nu):
            f = (a[i], a[i + 1], b[i + 1], b[i])
            black.faces.new(f if side < 0 else tuple(reversed(f)))
    # The underside: a rim 7 cm thick, then the groove running up inside.

    def ring(shrink, up):
        out = []
        for u in us:
            v = rim(u)
            p, base = at(u * shrink, v), radius(z0 + v) + 0.02
            q = Vector((p.x, side * (base + max(0.0, abs(p.y) - base - (1 - shrink) * 0.40)), z0 + v + up))
            out.append(black.verts.new(q))
        return out
    r0, r1, r2 = ring(1.0, 0.0), ring(0.80, 0.0), ring(0.80, 0.34)
    for a, b in ((r0, r1), (r1, r2)):
        for i in range(nu):
            black.faces.new((a[i], a[i + 1], b[i + 1], b[i]))
    rr = radius(z0 + 0.2)
    rod(hw, (-0.30, side * (rr + 0.08), z0 + 0.13), (0.16, side * (rr + 0.08), z0 + 0.13), 0.075, None, 20)
    for u in (-0.28, -0.07, 0.14):
        box(hw, (u, side * (rr + 0.07), z0 + 0.24), (0.05, 0.16, 0.30))
    # The hexagons carry on over it, as over the rest of the heat shield.
    for c, cs in _hex_lattice(u0 - 0.25, u1 + 0.25, -0.1, PIN_L + 0.25, TILE["a"] * 0.92):
        if all(u0 - 0.2 <= u <= u1 + 0.2 and rim(u) + 0.01 <= v for u, v in cs):
            _curved_tile(heat, layer, rnd, c, cs, mapf, TILE["gap"], 0.030)


def build_ship(name="Starship", base=(0, 0, 0), yaw=0.0, fwd_fold_deg=0.0):
    """The ship. fwd_fold_deg folds the forward flaps back toward the leeward side about their hinges (0 = spread),
    as they are stowed for the tower catch."""
    r = VEHICLE["diameter"] / 2
    h = VEHICLE["ship_h"]
    z_skirt = 0.02                        # the skirt ends level with the bells (SpaceX's view up into the engine bay)
    z_og = h * 0.68
    steel, tiles, bells, hw, bay, dome, black, lining = (bmesh.new() for _ in range(8))
    heat = bmesh.new()                    # the individual heat-shield tiles
    shade = heat.faces.layers.float.new("tile_shade")
    import random as _random
    rnd = _random.Random(42)
    zs = [z_skirt] + [z_og + (h - z_og) * k / 24 for k in range(23)]
    zs += [h - (h - zs[-1]) * (1 - k / 12) ** 2 for k in range(1, 13)]      # closer rings round the blunt tip
    prof = [(ogive_r(z, r, h, z_og), z) for z in zs]
    # Leeward half stainless, windward half tiled: build both halves as half-lathes.
    for half, bm in ((0, steel), (1, tiles)):
        segs = 48
        rings = []
        for rr, z in prof:
            ring = []
            for i in range(segs + 1):
                a = math.pi * (half + i / segs) + math.pi / 2
                ring.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), z)))
            rings.append(ring)
        for a_, b_ in zip(rings, rings[1:]):
            for i in range(segs):
                if a_[i].co != a_[i + 1].co or b_[i].co != b_[i + 1].co:
                    bm.faces.new((a_[i], a_[i + 1], b_[i + 1], b_[i]))
    z = z_skirt + 1.8
    while z < z_og:                       # weld lines, on the bare steel half only (the tiles cover the other)
        ring = [(math.cos(math.pi / 2 + math.pi * i / 48), math.sin(math.pi / 2 + math.pi * i / 48))
                for i in range(49)]
        lo_ = [steel.verts.new(((r + 0.012) * c, (r + 0.012) * s_, z - 0.025)) for c, s_ in ring]
        hi_ = [steel.verts.new(((r + 0.012) * c, (r + 0.012) * s_, z + 0.025)) for c, s_ in ring]
        for i in range(48):
            steel.faces.new((lo_[i], lo_[i + 1], hi_[i + 1], hi_[i]))
        z += 1.8
    thrust_section(bay, dome, r, z_skirt, 5.6, [(0.0, 3.15), (1.75, 3.15), (1.95, 3.5), (3.1, 4.62), (r - 0.05, 5.6)], 1.75, 24,
                   (1.3, 2.9, 4.4))
    stringer_band(steel, r, 4.8, 0.9, 40, (98.0, 262.0))
    tile_ship_body(heat, shade, rnd, r, h, z_og, z_skirt + 0.04)
    # Smooth black skin: a strip up each side between the tiles and the bare steel, and the whole nose above it.
    b0, b1, bz0, bz1 = BLACK_STRIP

    def skin(deg0, deg1, rows, cols):
        """rows: (z, how far across from deg0 the strip reaches there, 0..1)."""
        grid = [[black.verts.new(((ogive_r(z, r, h, z_og) + 0.026) * math.cos(math.radians(deg0 + (deg1 - deg0) * f * k / cols)),
                                  (ogive_r(z, r, h, z_og) + 0.026) * math.sin(math.radians(deg0 + (deg1 - deg0) * f * k / cols)), z))
                 for k in range(cols + 1)] for z, f in rows]
        for lo, hi in zip(grid, grid[1:]):
            for k in range(cols):
                black.faces.new((lo[k], lo[k + 1], hi[k + 1], hi[k]))

    # Its edge steps out round the catch fitting to about 130 degrees, then runs back in to the forward flap's root
    # (Flight 15 ship catch seen from the tower's top, and Ship 39's flap camera).
    shoulder = [(SHIP_PIN_Z - 2.15, b1), (SHIP_PIN_Z - 1.75, 130.0), (SHIP_PIN_Z + 1.0, 130.0), (SHIP_PIN_Z + 1.9, 124.0),
                (FWD_FLAP_Z[0] + 0.4, 114.0), (bz1, 114.0)]

    def edge(z):
        for (z0_, a0_), (z1_, a1_) in zip(shoulder, shoulder[1:]):
            if z <= z1_:
                return a0_ + (a1_ - a0_) * max(0.0, z - z0_) / (z1_ - z0_)
        return shoulder[-1][1]
    zs_ = sorted({z_og + (bz1 - z_og) * k / 60 for k in range(1, 61)} | {z for z, _ in shoulder})
    body = [(bz0, 0.15 * (b1 - b0)), (bz0 + 2.4, b1 - b0), (z_og, b1 - b0)] + [(z, edge(z) - b0) for z in zs_ if z > z_og]
    body = [(z, w / (130.0 - b0)) for z, w in body]
    skin(b0, 130.0, body, 20)
    skin(-b0, -130.0, body, 20)
    tip = [bz1 + (h - 0.03 - bz1) * (1 - (1 - k / 40) ** 2) for k in range(41)]
    skin(b0, 360.0 - b0, [(z, 1.0) for z in tip], 72)
    # Flaps, each a thick plate: tiled on its windward face, black skin on its leeward face (Flight 15 photos). Shapes measured on
    # SpaceX's photos of Ships 39 and 43 (2026) against the 9 m hull. Each aft flap turns on the edge of a fixed tiled
    # fairing standing a metre off the hull; the smaller forward pair sit high on the nose and further round toward
    # the leeward side, 140 degrees apart.
    flaps = []

    def flap(kind, side, phi, outline, thick, hinge):
        """hinge: (radius, z) of the hinge line's two ends."""
        dvec = Vector((math.cos(phi), math.sin(phi), 0.0))
        tvec = Vector((-math.sin(phi), math.cos(phi), 0.0))
        wind = tvec if tvec.x > 0 else -tvec
        (ra, za), (rb, zb) = hinge
        h0, h1 = dvec * ra + Vector((0, 0, za)), dvec * rb + Vector((0, 0, zb))
        axis = (h1 - h0).normalized()
        if (Matrix.Rotation(0.5, 3, axis) @ dvec).x > dvec.x:                   # turning toward leeward, -X, is positive
            axis = -axis
        put = lambda p: p - h0  # noqa: E731
        f_heat, f_tiles, f_black = (bmesh.new() for _ in range(3))
        tile_flap(f_heat, f_heat.faces.layers.float.new("tile_shade"), rnd, outline,
                  lambda u, z: (put(dvec * u + Vector((0, 0, z)) + wind * (thick / 2)), wind))
        flaps.append((f"{kind} {side}", h0, axis, f_heat, f_tiles, f_black))
        for bm_, o0, o1 in ((f_tiles, 0.0, thick / 2), (f_black, -thick / 2, 0.0)):
            top = [bm_.verts.new(put(dvec * u + Vector((0, 0, z)) + wind * o1)) for (u, z) in outline]
            bot = [bm_.verts.new(put(dvec * u + Vector((0, 0, z)) + wind * o0)) for (u, z) in outline]
            bm_.faces.new(top)
            bm_.faces.new(list(reversed(bot)))
            for i in range(len(outline)):
                j = (i + 1) % len(outline)
                bm_.faces.new((bot[i], bot[j], top[j], top[i]))

    hinge_r = r + 1.0
    aft = [(hinge_r + 0.06, 0.35), (hinge_r + 1.2, 0.55), (hinge_r + 2.6, 0.95), (hinge_r + 2.9, 1.3), (hinge_r + 2.9, 8.6),
           (hinge_r + 0.45, 12.1), (hinge_r + 0.06, 12.4)]
    fz0, fz1 = FWD_FLAP_Z
    root = [(ogive_r(fz1 - (fz1 - fz0) * k / 8, r, h, z_og) + 0.08, fz1 - (fz1 - fz0) * k / 8) for k in range(9)]
    # The bottom edge falls a little outward to an upright outer edge; from its top one straight swept leading edge.
    fwd = [root[-1], (7.45, 42.0), (7.7, 42.25), (7.7, 44.2)] + root[:-1]
    for s in (-1, 1):
        flap("aft", (s + 1) // 2, s * math.pi / 2, aft, 0.4, ((hinge_r + 0.03, 0.3), (hinge_r + 0.03, 12.5)))
        flap("fwd", (s + 1) // 2, s * math.radians(110.0), list(reversed(fwd)) if s < 0 else fwd, 0.35, (root[-1], root[0]))
        h_aft = Vector((0.0, s * (hinge_r + 0.03), 0.3))
        # The aft flap's fixed fairing: hull, windward hinge edge, leeward hinge edge, hull; its top slants to the hull.
        a_w, a_l = math.radians(76.0), math.radians(99.0)
        sec = [(r * math.cos(a_w), r * math.sin(a_w), 14.3), (0.24, hinge_r, 12.7), (-0.24, hinge_r, 12.7),
               (r * math.cos(a_l), r * math.sin(a_l), 14.3)]
        prism(black, [[Vector((x, s * y, 0.3)) for x, y, _ in sec], [Vector((x, s * y, zt)) for x, y, zt in sec]])
        cap = [black.verts.new((x, s * y, zt + 0.012)) for x, y, zt in sec]
        black.faces.new(cap)
        p1, p2 = Vector((sec[0][0], s * sec[0][1], 0.0)), Vector((sec[1][0], s * sec[1][1], 0.0))
        run = (p2 - p1).normalized()
        nrm = Vector((-run.y, run.x, 0.0))
        nrm = nrm if nrm.x > 0 else -nrm
        wide = (p2 - p1).length
        back = [tiles.verts.new(p1 + run * u + nrm * 0.006 + Vector((0, 0, z))) for u, z in
                ((0.0, 0.3), (wide, 0.3), (wide, 12.7), (0.0, 14.3))]
        tiles.faces.new(back)
        tile_flap(heat, shade, rnd, [(0.0, 0.3), (wide - 0.03, 0.3), (wide - 0.03, 12.7), (0.0, 14.3)],
                  lambda u, z: (p1 + run * u + nrm * 0.008 + Vector((0, 0, z)), nrm))
        rod(hw, (0.0, s * (hinge_r + 0.03), 0.3), (0.0, s * (hinge_r + 0.03), 12.5), 0.17, None, 16)          # hinge line
        for z in (0.75, 6.2, 11.4):                                       # hinge brackets on the leeward side
            box(black, (-0.30, s * (hinge_r - 0.25), z), (0.30, 0.9, 0.7))
            rod(steel, (-0.36, s * (hinge_r + 0.03), z - 0.4), (-0.36, s * (hinge_r + 0.03), z + 0.4), 0.16, None, 16)
            prism(flaps[-2][5], [[Vector((-0.44 if q else -0.2, s * y, z + dz)) - h_aft for y, dz in
                           ((hinge_r + 0.05, -0.25), (hinge_r + 1.1, -0.1), (hinge_r + 1.1, 0.1), (hinge_r + 0.05, 0.25))]
                          for q in (0, 1)])
        catch_fitting(heat, shade, rnd, black, hw, s, lambda z: ogive_r(z, r, h, z_og))
    # Raceway: the conduit running up the leeward side, and the payload door, as in the teardown.
    a_rw = math.radians(-145.0)
    box(steel, (math.cos(a_rw) * (r + 0.18), math.sin(a_rw) * (r + 0.18), (3.0 + z_og) / 2),
        (0.36, 0.55, z_og - 3.0), Matrix.Rotation(a_rw, 3, "Z"))
    z = 3.6
    while z < z_og:                                                        # the raceway's clamps
        box(steel, (math.cos(a_rw) * (r + 0.17), math.sin(a_rw) * (r + 0.17), z), (0.42, 0.72, 0.10), Matrix.Rotation(a_rw, 3, "Z"))
        z += 1.8
    c = Vector((-r, 0.0, SHIP_QD_Z))                                       # the plate the pad's ship arm mates with
    prism(hw, [[c + Vector((-o, y, z)) for y, z in ((-0.9, -0.85), (0.9, -0.85), (1.25, -0.5), (1.25, 0.6), (0.9, 0.95),
                                                    (-0.9, 0.95), (-1.25, 0.6), (-1.25, -0.5))] for o in (-0.25, 0.05)])
    for y, z, p_r in ((-0.72, -0.3, 0.30), (0.72, -0.3, 0.30), (-0.3, 0.4, 0.17), (0.2, 0.45, 0.17), (0.7, 0.45, 0.14), (0.0, -0.45, 0.14)):
        rod(steel, c + Vector((0.0, y, z)), c + Vector((-0.10, y, z)), p_r, None, 20)
    half = math.degrees(2.1 / r)                                           # the shut payload door: only its seam shows
    for deg0, deg1, za, zb in ((-half, half, -0.62, -0.57), (-half, half, 0.57, 0.62), (-half, -half + 0.7, -0.6, 0.6),
                               (half - 0.7, half, -0.6, 0.6)):
        pts = [math.radians(180.0 + deg0 + (deg1 - deg0) * k / 16) for k in range(17)]
        lo, hi = ([hw.verts.new(((r + 0.013) * math.cos(q), (r + 0.013) * math.sin(q), z_og - 4.5 + dz)) for q in pts] for dz in (za, zb))
        for k in range(16):
            hw.faces.new((lo[k], lo[k + 1], hi[k + 1], hi[k]))
    skirts = bmesh.new()
    for (x, y, vac) in ship_layout():
        raptor(bells, hw, x, y, 0.0, VEHICLE["rvac_exit_r"] if vac else VEHICLE["sl_exit_r"],
               VEHICLE["rvac_len"] if vac else VEHICLE["raptor_len"], vac=vac, bm_skirt=skirts, bm_lining=lining)
    obs = [new_obj(name + "_Steel", steel, mat_metal("Stainless", (0.78, 0.78, 0.80), 0.22, streak=True)),
           new_obj(name + "_Tiles", tiles, mat_tiles()),
           new_obj(name + "_HeatTiles", heat, mat_tile_array(), smooth=False),
           new_obj(name + "_Bells", bells, mat_bell()),
           new_obj(name + "_Skirts", skirts, mat_metal("NozzleSkirt", (0.46, 0.45, 0.42), 0.36, 0.95), False),
           new_obj(name + "_Engines", hw, mat_metal("EngineHardware", (0.36, 0.35, 0.33), 0.35, 0.9)),
           new_obj(name + "_Bay", bay, mat_metal("BayWall", (0.34, 0.29, 0.24), 0.42, 0.85)),
           new_obj(name + "_ThrustDome", dome, mat_metal("ThrustDome", (0.62, 0.61, 0.58), 0.34, 0.9)),
           new_obj(name + "_Black", black, mat_metal("BlackSkin", (0.012, 0.012, 0.013), 0.80, 0.0, 0.05, specular=0.15)),
           new_obj(name + "_Lining", lining, mat_metal("NozzleLining", (0.60, 0.64, 0.58), 0.6, 0.1))]
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    for o in obs:
        o.parent = root
    for key, h0, axis, f_heat, f_tiles, f_black in flaps:                  # each flap on its own hinge, for set_flaps
        hinge = bpy.data.objects.new(f"{name}_FlapHinge", None)
        bpy.context.collection.objects.link(hinge)
        hinge.parent, hinge.location = root, h0
        hinge["flap"], hinge["hinge"] = key, tuple(axis)
        for o in (new_obj(name + "_FlapHeatTiles", f_heat, mat_tile_array(), smooth=False),
                  new_obj(name + "_FlapTiles", f_tiles, mat_tiles()),
                  new_obj(name + "_FlapBlack", f_black, bpy.data.materials["BlackSkin"])):
            o.parent = hinge
    set_flaps(root, (fwd_fold_deg, fwd_fold_deg))
    root.location = base
    root.rotation_euler = (0, 0, yaw)
    return root


def set_fins(root, degs):
    """Turn the booster's grid fins on their shafts, one angle in degrees for each fin in the order they were built."""
    for o in root.children_recursive:
        if "grid_fin" in o:
            o.rotation_euler.x = math.radians(degs[o["grid_fin"]])


def set_flaps(root, fwd=(0.0, 0.0), aft=(0.0, 0.0)):
    """Fold the ship's flaps back toward the leeward side about their hinges, in degrees from spread flat: each pair is
    (the one on -Y, the one on +Y) in the ship's own frame."""
    for o in root.children_recursive:
        if "flap" in o:
            kind, side = o["flap"].split()
            deg = (fwd if kind == "fwd" else aft)[int(side)]
            o.rotation_mode = "QUATERNION"
            o.rotation_quaternion = Quaternion(Vector(o["hinge"]), math.radians(deg))


# --- Tower, mount, ground ------------------------------------------------------------------------------------------
def build_tower(arm_z=100.0, closure=0.0, lights_day=True):
    tx, ty = TOWER["pos"]
    w, h = TOWER["w"], TOWER["h"]
    st = bmesh.new()
    hw = w / 2
    corners = [(tx - hw, ty - hw), (tx + hw, ty - hw), (tx + hw, ty + hw), (tx - hw, ty + hw)]
    for (x, y) in corners:
        beam(st, (x, y, 0), (x, y, h), 1.1)
    level = 4.5                                             # one bay; the real tower's modules have bracing at this pitch
    z = 0.0
    bay = 0
    while z < h - 0.1:
        z1 = min(h, z + level)
        for i in range(4):
            (x0, y0), (x1, y1) = corners[i], corners[(i + 1) % 4]
            beam(st, (x0, y0, z1), (x1, y1, z1), 0.55 if bay % 2 else 0.75)
            for k in range(3):                              # three panels per face, each X-braced
                fa, fb = k / 3, (k + 1) / 3
                pa = (x0 + (x1 - x0) * fa, y0 + (y1 - y0) * fa)
                pb = (x0 + (x1 - x0) * fb, y0 + (y1 - y0) * fb)
                beam(st, (*pa, z), (*pb, z1), 0.18)
                beam(st, (*pb, z), (*pa, z1), 0.18)
                if k:
                    beam(st, (*pa, z), (*pa, z1), 0.28)     # secondary verticals
        if bay % 4 == 3:
            box(st, (tx, ty, z1), (w - 1.0, w - 1.0, 0.2))  # deck every 18 m
        z = z1
        bay += 1
    # Crown and lightning mast, elevator and stair tower on the back face.
    box(st, (tx, ty, h + 3.0), (w + 1.0, w + 1.0, 6.0))
    beam(st, (tx, ty, h + 6), (tx, ty, h + 22), 0.6)
    beam(st, (tx, ty + hw + 2.0, 0), (tx, ty + hw + 2.0, h), 3.0)
    # Carriage and chopsticks reaching toward the pad (south, -Y).
    arms = bmesh.new()
    box(arms, (tx, ty - hw - 1.2, arm_z + 2.0), (w + 3.0, 2.4, 8.0))
    spread = math.radians(16.0 + (3.5 - 16.0) * closure)
    for s in (-1, 1):
        root = Vector((tx + s * 3.5, ty - hw - 2.0, arm_z))
        d = Vector((s * math.sin(spread), -math.cos(spread), 0.0))
        tip = root + d * TOWER["arm_len"]
        for dz in (0.0, 3.2):
            beam(arms, root + Vector((0, 0, dz)), tip + Vector((0, 0, dz)), 0.9)
        n = 9
        for k in range(n):
            a = root + d * (TOWER["arm_len"] * k / n)
            b = root + d * (TOWER["arm_len"] * (k + 1) / n)
            beam(arms, a, b + Vector((0, 0, 3.2)), 0.25)
            beam(arms, b, b + Vector((0, 0, 3.2)), 0.25)
        box(arms, tip + Vector((0, 0, 1.6)) - d * 6.0 - Vector((s * 0.9, 0, 0)), (0.6, 8.0, 2.0),
            Matrix.Rotation(-s * spread, 3, "Z"))            # catch rail
    steel = mat_metal("TowerSteel", (0.11, 0.115, 0.12), 0.45, 0.7)
    obs = [new_obj("Tower", st, steel, smooth=False), new_obj("Chopsticks", arms, steel, smooth=False)]
    # Corner lights every 30 m and red beacons every 40 m (Ram's catch reference).
    lb, rb = bmesh.new(), bmesh.new()
    zl = 20.0
    while zl < h - 5:
        for (x, y) in corners:
            box(lb, (x, y - 0.6, zl), (0.5, 0.3, 0.3))
        zl += 30.0
    zb = 40.0
    while zb < h:
        for (x, y) in corners:
            box(rb, (x + 0.6, y, zb), (0.4, 0.4, 0.4))
        zb += 40.0
    box(rb, (tx, ty, h + 22.5), (0.6, 0.6, 0.6))
    obs.append(new_obj("TowerLights", lb, mat_emit("WorkLight", (1.0, 0.95, 0.85), 8 if lights_day else 40), False))
    obs.append(new_obj("Beacons", rb, mat_emit("Beacon", (1.0, 0.05, 0.02), 20 if lights_day else 60), False))
    return obs


def build_mount():
    bm = bmesh.new()
    lathe(bm, [(5.2, MOUNT_H - 3.0), (9.5, MOUNT_H - 3.0), (9.5, MOUNT_H), (5.2, MOUNT_H)], (0, 0, 0), 64,
          cap_bottom=False)
    lathe(bm, [(5.2, MOUNT_H), (5.2, MOUNT_H - 3.0)], (0, 0, 0), 64)
    for i in range(6):
        a = 2 * math.pi * i / 6 + math.pi / 6
        x, y = 8.0 * math.cos(a), 8.0 * math.sin(a)
        box(bm, (x, y, (MOUNT_H - 3.0) / 2), (3.0, 3.0, MOUNT_H - 3.0), Matrix.Rotation(a, 3, "Z"))
    for i in range(20):  # hold-down clamps around the ring
        a = 2 * math.pi * i / 20
        box(bm, (5.6 * math.cos(a), 5.6 * math.sin(a), MOUNT_H + 0.5), (0.5, 0.5, 1.0), Matrix.Rotation(a, 3, "Z"))
    lathe(bm, [(0.0, 1.0), (10.0, 0.4), (12.0, 0.0)], (0, 0, 0), 64)    # flame deflector
    m = new_obj("Mount", bm, mat_metal("MountSteel", (0.17, 0.17, 0.18), 0.5, 0.6), smooth=False)
    # Base ramp and concrete apron.
    return [m]


def build_ground(wet=0.6):
    objs = []
    for name, size, z, mat in (("Pad", 260.0, 0.0, mat_ground("WetConcrete", (0.32, 0.32, 0.31), 0.35, wet)),
                               ("Land", 6000.0, -0.05, mat_ground("Flats", (0.20, 0.19, 0.13), 0.85)),):
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=size / 2)
        ob = new_obj(name, bm, mat, smooth=False)
        ob.location.z = z
        objs.append(ob)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=6000)
    sea = new_obj("Sea", bm, mat_metal("Water", (0.02, 0.05, 0.07), 0.05, 0.0, 0.03), smooth=False)
    sea.location = (8000.0, 0.0, -0.3)      # the Gulf to the east of Starbase
    objs.append(sea)
    # Tank farm and a few low buildings so the ground reads at scale.
    bm = bmesh.new()
    for i in range(8):
        lathe(bm, [(2.5, 0), (2.5, 22), (2.2, 23)], (-120 + 7 * i, 170, 0), 24, cap_top=True)
    for (x, y, sx, sy, sz) in ((180, 140, 40, 30, 18), (220, 60, 25, 60, 12), (-200, 120, 60, 25, 40)):
        box(bm, (x, y, sz / 2), (sx, sy, sz))
    objs.append(new_obj("Site", bm, mat_metal("SiteSteel", (0.38, 0.38, 0.37), 0.75, 0.1), smooth=False))
    return objs


def build_world(sun_el, sun_az, strength=1.0, clouds=True):
    strength *= 0.35                          # Nishita radiance is physical; this keeps AgX exposure near 0
    w = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    setp(w, "use_nodes", True)
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    sky = nt.nodes.new("ShaderNodeTexSky")
    set_sky_type(sky)
    sky.sun_elevation = math.radians(sun_el)
    sky.sun_rotation = math.radians(sun_az)
    setp(sky, "air_density", 1.0)
    setp(sky, ("dust_density", "aerosol_density"), 0.7)
    setp(sky, "sun_size", math.radians(0.8))
    setp(sky, "sun_disc", False)            # the sun lamp below lights the scene; a disc in the sky would double it
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    # Sun lamp matching the sky's sun.
    sun = bpy.data.objects.get("Sun")
    if not sun:
        sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
        bpy.context.collection.objects.link(sun)
    sun.data.angle = math.radians(0.6)
    sun.data.energy = 3.0 * max(0.25, math.sin(math.radians(max(sun_el, 1.0))) * 3)
    sun.data.color = (1.0, 0.78 + 0.2 * min(1, sun_el / 30), 0.6 + 0.35 * min(1, sun_el / 30))
    sun.rotation_euler = (math.radians(90 - sun_el), 0, math.radians(sun_az + 90))
    if clouds:
        # Two banks of cumulus: noise-shaped volumes high up, lit by the sun.
        for i, (x, y, z, sx, sy, sz) in enumerate(((1500, 2600, 1600, 2600, 900, 350),
                                                  (-2200, 3200, 2000, 2200, 800, 400),
                                                  (600, -2800, 1800, 2400, 800, 300))):
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=1.0)
            ob = new_obj(f"Cloud{i}", bm, mat_volume("Cloud", 0.004, (1, 1, 1), scale=0.0015, anisotropy=0.6), False)
            ob.location = (x, y, z)
            ob.scale = (sx, sy, sz)
    return sun


# --- Plume and steam ----------------------------------------------------------------------------------------------------
def build_plume(vehicle_base, engines, length, throttle=1.0, sea_level=True):
    """Per-engine white-hot cores with Mach diamonds, inside an orange cluster envelope that fades with length."""
    bx, by, bz = vehicle_base
    core_bm, diamond_bm, env_bm = bmesh.new(), bmesh.new(), bmesh.new()
    for (x, y, *_ ) in engines:
        lathe(core_bm, [(0.55, 0.0), (0.45, -2.0), (0.32, -5.0), (0.05, -8.5)], (bx + x, by + y, bz), 16)
        if sea_level:
            for k in range(4):
                c = (bx + x, by + y, bz - 1.4 - k * 1.7)
                bmesh.ops.create_uvsphere(diamond_bm, u_segments=12, v_segments=6, radius=0.3,
                                          matrix=Matrix.Translation(c) @ Matrix.Diagonal((1.0, 1.0, 1.6, 1.0)))
    cluster_r = max(math.hypot(e[0], e[1]) for e in engines) + 0.7
    # The column of glowing gas the 33 jets merge into: widens with length (under-expanded at sea level).
    lathe(env_bm, [(cluster_r * 0.98, -0.2), (cluster_r * 1.3, -length * 0.12), (cluster_r * 1.9, -length * 0.45),
                   (cluster_r * 2.8, -length * 0.8), (cluster_r * 3.1, -length)], (bx, by, bz), 40,
          cap_bottom=True, cap_top=True)
    bmesh.ops.recalc_face_normals(env_bm, faces=env_bm.faces[:])
    objs = [new_obj("PlumeCores", core_bm, mat_emit("PlumeCore", (1.0, 0.88, 0.70), 45 * throttle, soft=0.35)),
            new_obj("PlumeEnvelope", env_bm, mat_plume_volume("PlumeVolume", 0.38 * throttle, smoke=0.005), False)]
    if sea_level:
        objs.append(new_obj("MachDiamonds", diamond_bm, mat_emit("Diamond", (1.0, 0.85, 0.6), 160 * throttle)))
    # The plume lights everything around it.
    lamp = bpy.data.objects.new("PlumeLight", bpy.data.lights.new("PlumeLight", "POINT"))
    lamp.data.energy = 4.0e6 * throttle
    lamp.data.color = (1.0, 0.6, 0.3)
    lamp.data.shadow_soft_size = cluster_r
    lamp.location = (bx, by, bz - 6.0)
    bpy.context.collection.objects.link(lamp)
    objs.append(lamp)
    return objs


def ship_plume_metrics(engines, length, sea_level=False):
    """Radii and lengths of the ship's per-engine jets. Used by the film and by the plume tests.

    The booster's 33 jets share one envelope that starts near the 9 m hull and widens to about
    28 m at the far end. The ship's six Raptors stay separate, shorter, and inside the 9 m hull:
    vacuum bells bloom only a little, and each jet keeps its own length so the gaps stay dark.
    """
    jets = []
    for e in engines:
        vac = bool(e[2]) if len(e) > 2 else False
        if sea_level:
            r0, r1, jet_len = (0.95, 1.12, min(length, 16.0)) if vac else (0.52, 1.25, min(length * 0.85, 34.0))
        elif vac:
            r0, r1, jet_len = 0.92, 1.12, min(length, 22.0)
        else:
            r0, r1, jet_len = 0.46, 0.58, min(length * 0.72, 15.0)
        jets.append({"x": e[0], "y": e[1], "vac": vac, "r0": r0, "r1": r1, "length": jet_len})
    cluster_r = 0.0
    for j in jets:
        cluster_r = max(cluster_r, math.hypot(j["x"], j["y"]) + j["r1"])
    return {"jets": jets, "cluster_r": cluster_r, "cluster_d": 2.0 * cluster_r}


def build_ship_plume(vehicle_base, engines, length, throttle=1.0, sea_level=False):
    """Six (or fewer) distinct Raptor jets for Starship. Not the booster's merged 33-engine column.

    Each lit engine gets its own core and its own envelope object, so the volume shader's axis
    stays on that jet. A shared envelope made the six jets read as one white column. The ship
    volume is thinner and dimmer than the booster's PlumeVolume.
    """
    bx, by, bz = vehicle_base
    spec = ship_plume_metrics(engines, length, sea_level)
    core_bm, diamond_bm = bmesh.new(), bmesh.new()
    # In the air a Raptor leaves a long violet-pink flame, about as long as the ship is tall in the catch footage; its
    # own material keeps it brighter against the blue sky than the near-invisible jets in vacuum.
    env_mat = (mat_plume_volume("ShipPlumeVolumeAir", 3.4 * throttle, smoke=0.004) if sea_level
               else mat_plume_volume("ShipPlumeVolume", 0.48 * throttle, smoke=0.007))
    objs = []
    for i, j in enumerate(spec["jets"]):
        x, y, r0, r1, jet_len = j["x"], j["y"], j["r0"], j["r1"], j["length"]
        # Cores stay short, like the booster bells; the envelope carries the longer fading jet.
        core_len = 7.0 if sea_level else (8.5 if j["vac"] else 7.0)
        lathe(core_bm, [(r0 * 0.62, 0.0), (r0 * 0.46, -core_len * 0.28), (r0 * 0.24, -core_len * 0.62),
                        (0.03, -core_len)], (bx + x, by + y, bz), 16)
        env_bm = bmesh.new()
        # Open tube, no end caps: caps bloom into disks that fill the gaps between engines.
        lathe(env_bm, [(r0 * 0.92, -0.08), (r0 * 1.02, -jet_len * 0.18), (r1 * 0.78, -jet_len * 0.55),
                       (r1 * 0.42, -jet_len)], (bx + x, by + y, bz), 18, cap_bottom=False, cap_top=False)
        bmesh.ops.recalc_face_normals(env_bm, faces=env_bm.faces[:])
        objs.append(new_obj(f"ShipPlumeJet{i}", env_bm, env_mat, False))
        if sea_level:
            for k in range(3):
                c = (bx + x, by + y, bz - 1.1 - k * 1.5)
                bmesh.ops.create_uvsphere(diamond_bm, u_segments=10, v_segments=6, radius=0.16,
                                          matrix=Matrix.Translation(c) @ Matrix.Diagonal((1.0, 1.0, 1.5, 1.0)))
    n = max(1, len(spec["jets"]))
    objs.insert(0, new_obj("ShipPlumeCores", core_bm, mat_emit("ShipPlumeCore", (1.0, 0.90, 0.74), 18 * throttle, soft=0.45)))
    if sea_level:
        objs.append(new_obj("ShipMachDiamonds", diamond_bm, mat_emit("Diamond", (1.0, 0.85, 0.6), 90 * throttle)))
    lamp = bpy.data.objects.new("ShipPlumeLight", bpy.data.lights.new("ShipPlumeLight", "POINT"))
    lamp.data.energy = 4.2e5 * throttle * (n / 6.0)
    lamp.data.color = (1.0, 0.62, 0.38)
    lamp.data.shadow_soft_size = spec["cluster_r"]
    lamp.location = (bx, by, bz - 3.0)
    bpy.context.collection.objects.link(lamp)
    objs.append(lamp)
    return objs


def build_steam(center, puffs, seed=3, density=0.35, lit_from_below=0.0):
    """Billowing steam from the deluge: noise-shaped volume ellipsoids around the mount."""
    import random
    rnd = random.Random(seed)
    cx, cy, cz = center
    objs = []
    mat = mat_volume("Steam", density, (0.97, 0.97, 0.98), scale=0.05, anisotropy=0.3,
                     emission=((1.0, 0.55, 0.25), 0.02 * lit_from_below) if lit_from_below else None)
    for i in range(puffs):
        a = rnd.uniform(0, 2 * math.pi)
        d = rnd.uniform(15, 70)
        rr = rnd.uniform(18, 38)
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=1.0)
        ob = new_obj(f"Steam{i}", bm, mat, False)
        ob.location = (cx + d * math.cos(a), cy + d * math.sin(a), cz + rr * 0.45)
        ob.scale = (rr * 1.3, rr * 1.3, rr * 0.8)
        objs.append(ob)
    return objs


# --- Camera and render ---------------------------------------------------------------------------------------------------
def camera(pos, target, lens, fstop=0.0, focus=None):
    cam = bpy.data.objects.get("Camera")
    if not cam:
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        bpy.context.collection.objects.link(cam)
    cam.location = pos
    d = Vector(target) - Vector(pos)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.sensor_width = 24.89          # Super 35 cropped to 16:9, as AStarshipCinematicCamera
    cam.data.clip_end = 20000
    if fstop > 0:
        cam.data.dof.use_dof = True
        cam.data.dof.aperture_fstop = fstop
        cam.data.dof.focus_distance = focus or d.length
    bpy.context.scene.camera = cam
    return cam


def setup_render(res=(1280, 720), samples=128):
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.samples = samples
    s.cycles.use_denoising = False         # denoised afterwards (tools/blender/finish_stills.py) where the build lacks OIDN
    s.cycles.use_adaptive_sampling = True
    s.cycles.max_bounces = 6
    s.cycles.volume_bounces = 1
    s.cycles.transparent_max_bounces = 16
    setp(s.cycles, "volume_step_rate", 4.0)
    s.cycles.sample_clamp_indirect = 8.0
    s.render.resolution_x, s.render.resolution_y = res
    s.render.film_transparent = False
    s.view_settings.view_transform = "AgX"
    s.view_settings.exposure = -0.4
    s.view_settings.look = "AgX - Punchy" if "AgX - Punchy" in [i.identifier for i in s.view_settings.bl_rna.properties["look"].enum_items] else "None"
    s.render.image_settings.file_format = "PNG"


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def setp(obj, names, value):
    """Set the first of `names` that this Blender has on obj (names renamed or removed between Blender 4 and 5).
    Returns the name set, or None when none exists."""
    for n in (names if isinstance(names, (tuple, list)) else (names,)):
        if hasattr(obj, n):
            try:
                setattr(obj, n, value)
                return n
            except (TypeError, AttributeError):
                continue
    return None


def set_sky_type(sky):
    """Blender 4's Nishita sky is called Single Scattering from Blender 5."""
    kinds = [i.identifier for i in sky.bl_rna.properties["sky_type"].enum_items]
    for k in ("NISHITA", "SINGLE_SCATTERING", "MULTIPLE_SCATTERING"):
        if k in kinds:
            sky.sky_type = k
            return k
    return sky.sky_type


# --- Shots ----------------------------------------------------------------------------------------------------------------
def shot_engines():
    """Looking up into the 33 cold Raptors from inside the launch mount (reference: opening close-ups)."""
    build_world(10, 140, 0.8, clouds=False)
    build_mount()
    build_booster(base=(0, 0, MOUNT_H + 0.6))
    build_ground()
    for (x, y, e) in ((6, 4, 2.5e5), (-6, -3, 2e5), (0, -7, 1.5e5)):   # work lights under the mount
        L = bpy.data.objects.new("Work", bpy.data.lights.new("Work", "POINT"))
        L.data.energy = e
        L.data.color = (0.75, 0.85, 1.0)
        L.location = (x, y, MOUNT_H - 6)
        bpy.context.collection.objects.link(L)
    for (x, y, _) in booster_layout():                             # start-up glow inside every bell
        L = bpy.data.objects.new("Ignite", bpy.data.lights.new("Ignite", "POINT"))
        L.data.energy = 150.0
        L.data.color = (1.0, 0.55, 0.25)
        L.data.shadow_soft_size = 0.25
        L.location = (x, y, MOUNT_H + 0.6 + 1.6)
        bpy.context.collection.objects.link(L)
    camera((2.0, -2.8, MOUNT_H - 4.5), (0.0, 0.6, MOUNT_H + 2.0), 18, 4.0)


def shot_ship_engines():
    """Starship's aft end: 3 sea-level Raptors in the middle, 3 vacuum Raptors around them."""
    build_world(14, 200, 1.0, clouds=True)
    build_ground()
    build_ship(base=(0, 0, 14.0))
    bm = bmesh.new()
    for k in range(6):                       # open stand: six legs to a ring under the skirt, Raptors in plain view
        a = k * math.pi / 3 + math.pi / 6
        beam(bm, (6.5 * math.cos(a), 6.5 * math.sin(a), 0), (4.6 * math.cos(a), 4.6 * math.sin(a), 14.0), 0.5)
    lathe(bm, [(4.95, 13.6), (4.95, 14.0), (4.5, 14.0), (4.5, 13.6)], (0, 0, 0), 64, cap_bottom=False)
    new_obj("Stand", bm, mat_metal("MountSteel", (0.17, 0.17, 0.18), 0.5, 0.6), smooth=False)
    camera((-11.0, -13.0, 6.0), (0.0, 0.0, 13.5), 28, 5.6)


def shot_booster_aft():
    """Super Heavy on its transport stand: the 33 Raptors hanging below the aft skirt, seen from beside it."""
    build_world(14, 200, 1.0, clouds=True)
    build_ground()
    build_booster(base=(0, 0, 14.0))
    bm = bmesh.new()
    for k in range(6):
        a = k * math.pi / 3 + math.pi / 6
        beam(bm, (6.8 * math.cos(a), 6.8 * math.sin(a), 0), (4.7 * math.cos(a), 4.7 * math.sin(a), 15.3), 0.5)
    lathe(bm, [(4.95, 15.0), (4.95, 15.4), (4.5, 15.4), (4.5, 15.0)], (0, 0, 0), 64)
    new_obj("Stand", bm, mat_metal("MountSteel", (0.17, 0.17, 0.18), 0.5, 0.6), smooth=False)
    camera((-12.0, -14.0, 9.0), (0.0, 0.0, 15.5), 24, 5.6)


def shot_ignition():
    """Low across the wet pad as the engines light, steam rolling out (reference: water cannons, low sun)."""
    build_world(10, 40, 1.0)
    build_ground(wet=1.0)
    build_tower(arm_z=MOUNT_H + 80)
    build_mount()
    base = (0, 0, MOUNT_H + 0.6)
    build_booster(base=base)
    build_ship(base=(0, 0, base[2] + VEHICLE["booster_h"]))
    build_plume(base, booster_layout(), 22.0, 0.8)
    build_steam((0, 0, 0), 14, density=0.4, lit_from_below=1.5)
    camera((-110, -125, 1.6), (0, 0, 55), 35)


def shot_rise():
    """Beside the booster as it clears the mount, plume blazing into the steam."""
    build_world(7, 40, 1.0)
    build_ground(wet=1.0)
    build_tower(arm_z=MOUNT_H + 80)
    build_mount()
    base = (0, 0, MOUNT_H + 34)
    build_booster(base=base)
    build_ship(base=(0, 0, base[2] + VEHICLE["booster_h"]))
    build_plume(base, booster_layout(), 60.0, 1.0)
    build_steam((0, 0, 0), 18, seed=5, density=0.5, lit_from_below=1.2)
    camera((-150, -125, 14.0), (0, 0, base[2] + 18), 35)


def shot_clear_tower():
    """Low three-quarter view as the stack clears the tower against a blue sky (the launch reference's thumbnail)."""
    build_world(14, 40, 1.0)
    build_ground(wet=1.0)
    build_tower(arm_z=MOUNT_H + 80)
    build_mount()
    base = (0, 0, 150.0)
    build_booster(base=base)
    build_ship(base=(0, 0, base[2] + VEHICLE["booster_h"]))
    build_plume(base, booster_layout(), 120.0, 1.0)
    build_steam((0, 0, 0), 20, seed=9, density=0.45, lit_from_below=0.4)
    camera((-170, -150, 3.0), (0, 10, 150), 35)


def shot_booster_catch():
    """Booster held in the chopsticks, seen from beside the tower near the top (the catch reference)."""
    build_world(28, 210, 1.0)
    build_ground(wet=0.3)
    arm_z = 100.0
    build_tower(arm_z=arm_z, closure=1.0)
    build_mount()
    base = (0, 0, arm_z - VEHICLE["booster_h"] + 4.0)
    build_booster(base=base)
    camera((-105, -55, 118), (0, 4, 74), 24)


def shot_ship_catch():
    """Looking down from above the tower at the ship coming in between the arms (the catch reference)."""
    build_world(35, 120, 1.0)
    build_ground(wet=0.3)
    arm_z = 100.0
    build_tower(arm_z=arm_z, closure=0.3)
    build_mount()
    base = (0, 0, arm_z - 4.0 + 18.0)
    build_ship(base=base, yaw=math.pi / 2)
    build_ship_plume(base, [e for e in ship_layout() if not e[2]], 10.0, 0.6, sea_level=True)
    camera((-20, 40, 250), (0, 0, base[2] + 20), 28)


SHOTS = {"engines": shot_engines, "booster_aft": shot_booster_aft, "ship_engines": shot_ship_engines, "ignition": shot_ignition, "rise": shot_rise,
         "clear_tower": shot_clear_tower, "booster_catch": shot_booster_catch, "ship_catch": shot_ship_catch}


# --- Liftoff film -------------------------------------------------------------------------------------------------------
LIFTOFF_S = 2.0          # engines light at t = 0, the stack leaves the mount at 2 s (game assumption from flights)
LIFTOFF_ACCEL = 4.5      # m/s^2 net upward early in the climb: clears the 145 m tower about 8 s after liftoff

FILM_SHOTS = [
    # name, start s, end s, camera position, look-at (None: follow the stack), lens mm
    ("ignition", 0.0, 3.5, (-110, -125, 1.6), (0, 0, 40), 35),
    ("rise", 2.5, 6.5, (-150, -125, 14.0), None, 28),
    ("clear_tower", 6.0, 11.0, (-170, -150, 3.0), None, 22),
]


def liftoff_height(t: float) -> float:
    """Height of the stack's base above its rest on the mount at time t (s after ignition)."""
    return 0.0 if t <= LIFTOFF_S else 0.5 * LIFTOFF_ACCEL * (t - LIFTOFF_S) ** 2


def build_liftoff_set():
    """The liftoff scene with the stack (booster, ship, plume) under one empty that the film moves."""
    build_world(10, 40, 1.0)
    build_ground(wet=1.0)
    build_tower(arm_z=MOUNT_H + 80)
    build_mount()
    rest = (0, 0, MOUNT_H + 0.6)
    stack = bpy.data.objects.new("Stack", None)
    bpy.context.collection.objects.link(stack)
    stack.location = rest
    booster = build_booster(base=(0, 0, 0))
    ship = build_ship(base=(0, 0, VEHICLE["booster_h"]))
    plume_root = bpy.data.objects.new("Plume", None)
    bpy.context.collection.objects.link(plume_root)
    for o in build_plume((0, 0, 0), booster_layout(), 60.0, 1.0):
        o.parent = plume_root
    for o in (booster, ship, plume_root):
        o.parent = stack
    steam = build_steam((0, 0, 0), 18, seed=5, density=0.42, lit_from_below=1.2)
    for o in steam:
        o["full_scale"] = tuple(o.scale)
        o["full_loc"] = tuple(o.location)
    aim = bpy.data.objects.new("Aim", None)
    bpy.context.collection.objects.link(aim)
    return stack, plume_root, steam, aim, rest


def pose_liftoff(t, stack, plume_root, steam, aim, rest):
    h = liftoff_height(t)
    stack.location = (rest[0], rest[1], rest[2] + h)
    # Engines start over about 1.5 s, then the plume reaches down to the ground and beyond as the stack climbs.
    grow = min(1.0, max(0.05, t / 1.5))
    plume_root.scale = (1.0, 1.0, grow * max(1.0, (h + 40.0) / 60.0))
    for i, o in enumerate(steam):
        k = min(1.0, max(0.15, (t - 0.3 - 0.08 * i) / 3.5))       # the deluge steam rolls out from the mount
        fs, fl = o["full_scale"], o["full_loc"]
        o.scale = tuple(v * k for v in fs)
        o.location = (fl[0] * (0.5 + 0.5 * k), fl[1] * (0.5 + 0.5 * k), fl[2] * k + 0.5 * t)
    for mat_name, speed in (("Steam", 0.15), ("PlumeVolume", 1.5)):
        m = bpy.data.materials.get(mat_name)
        if m and "noise_node" in m:
            m.node_tree.nodes[m["noise_node"]].inputs["W"].default_value = t * speed
    aim.location = (0.0, 0.0, rest[2] + h + 25.0)


def render_film(out_dir: Path, res, samples, fps, shots=None):
    """Frames for each film shot into out_dir/<shot>/0001.png ... (encode with ffmpeg)."""
    clear()
    stack, plume_root, steam, aim, rest = build_liftoff_set()
    setup_render(res, samples)
    sc = bpy.context.scene.cycles
    setp(sc, "volume_step_rate", 12.0)  # coarser volume steps: about 3x faster on the steam, soft enough for motion
    sc.volume_max_steps = 256
    for name, t0, t1, pos, look, lens in FILM_SHOTS:
        if shots and name not in shots:
            continue
        d = out_dir / name
        d.mkdir(parents=True, exist_ok=True)
        n = int(round((t1 - t0) * fps))
        for f in range(n):
            t = t0 + f / fps
            pose_liftoff(t, stack, plume_root, steam, aim, rest)
            camera(pos, look if look else tuple(aim.location), lens)
            path = d / f"{f + 1:04d}.png"
            if path.exists():
                continue                                  # resume an interrupted render
            bpy.context.scene.render.filepath = str(path.resolve())
            bpy.ops.render.render(write_still=True)
            print(f"= {path}", flush=True)


def export_vehicles(out_dir: Path):
    """GLBs for Unreal: +Z up, base at Z=0, metres (tools/unreal/import_vehicles.py)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, build in (("SM_SuperHeavy", lambda: build_booster("SuperHeavy")), ("SM_Starship", lambda: build_ship("Starship"))):
        clear()
        build()
        bpy.ops.export_scene.gltf(filepath=str(out_dir / f"{name}.glb"), export_format="GLB", export_yup=True)
        print(f"= {out_dir / (name + '.glb')}")


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--shot", default="all")
    ap.add_argument("--out", type=Path, default=Path("docs/render-previews/blender"))
    ap.add_argument("--samples", type=int, default=128)
    ap.add_argument("--res", default="1280x720")
    ap.add_argument("--export", type=Path, default=None)
    ap.add_argument("--film", type=Path, default=None, help="render the liftoff film's frames into this folder")
    ap.add_argument("--fps", type=int, default=24)
    a = ap.parse_args(argv)
    res = tuple(int(v) for v in a.res.split("x"))
    if a.film:
        render_film(a.film, res, a.samples, a.fps, None if a.shot == "all" else a.shot.split(","))
        return
    if a.export:
        export_vehicles(a.export)
        return
    a.out.mkdir(parents=True, exist_ok=True)
    for name in (SHOTS if a.shot == "all" else a.shot.split(",")):
        clear()
        SHOTS[name]()
        setup_render(res, a.samples)
        bpy.context.scene.render.filepath = str((a.out / f"{name}.png").resolve())
        bpy.ops.render.render(write_still=True)
        print(f"= {a.out / (name + '.png')}", flush=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
