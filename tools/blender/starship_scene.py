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
from mathutils import Matrix, Vector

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
# V3 grid fins: three, their centres about 8.6 m below the booster's top and standing about 4.5 m out from the hull
# (SpaceX's Booster 23 photos, Dec 2026); their shape after SpaceX's photos of the first V3 fin (Aug 13, 2025).
# Width, depth and cell size are estimates.
BOOSTER_FIN_ANGLES = (0.0, 90.0, 180.0)   # two fins opposite each other on the catch arms, one between
GRID_FIN = {"span": 4.5, "gap": 0.5, "w_root": 5.6, "depth": 0.7, "down": 8.6, "cell": 0.85, "web": 0.03}
TOWER = {"h": 145.0, "w": 12.0, "pos": (0.0, 35.0), "arm_len": 29.0}   # kit_dims: 12 m wide, ~143-145 m tall


# --- Materials -------------------------------------------------------------------------------------------------------
def _nodes(mat):
    setp(mat, "use_nodes", True)
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return nt, out


def mat_metal(name, color, rough=0.3, metallic=1.0, rough_var=0.12, streak=False):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, out = _nodes(m)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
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
    """Raptor nozzle: matt dark steel, a little warmer and lighter toward the exit (SpaceX's engine bay view)."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, out = _nodes(m)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.8
    bsdf.inputs["Roughness"].default_value = 0.42
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.30, 0.27, 0.25, 1)   # exit
    ramp.color_ramp.elements[1].color = (0.15, 0.145, 0.145, 1)   # throat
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


# --- Raptor engines -----------------------------------------------------------------------------------------------------
# Outside of a Raptor nozzle, throat (0) to exit (1): (share of the length, share of the exit radius). Measured on SpaceX's
# engine bay view of the ship in flight ("Critical Path", 1862 s): it swells fast just below the throat, then curves over
# until its wall runs almost straight down at the exit. The kink at 0.2 on the sea-level bell is the end of its jacket.
BELL_SL = ((0.0, 0.29), (0.06, 0.36), (0.12, 0.46), (0.18, 0.55), (0.227, 0.58), (0.33, 0.65), (0.453, 0.73), (0.58, 0.81),
           (0.70, 0.88), (0.83, 0.94), (0.92, 0.975), (1.0, 1.0))
BELL_VAC = ((0.0, 0.20), (0.05, 0.27), (0.10, 0.36), (0.20, 0.51), (0.30, 0.63), (0.40, 0.715), (0.50, 0.79), (0.65, 0.885),
            (0.80, 0.95), (0.90, 0.98), (1.0, 1.0))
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


def raptor(bm_bell, bm_hw, x, y, z0, exit_r, length, vac=False, segs=48, bm_skirt=None):
    """One Raptor at (x, y): bell exit at z0, throat, chamber, then the powerhead with two turbopumps and
    manifolds, as on Raptor 3 (no heat-shield shroud). Bells into bm_bell, hardware into bm_hw, and the ribbed skirt of a
    vacuum bell into bm_skirt."""
    bell_len = length * BELL_SHARE[vac]
    throat_r = exit_r * bell_radius_at(0.0, vac)
    wall = 0.018
    steps = [k / 32 for k in range(33)]                                   # exit (0) up to the throat (1)
    outer = [(exit_r * bell_radius_at(1 - u, vac), u * bell_len) for u in steps]
    inner = [(r - wall, z) for r, z in outer]
    lathe(bm_bell, list(reversed(inner)) + outer, (x, y, z0), segs)       # the inside, the lip and the outside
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
    # Powerhead: main injector dome, two turbopumps beside it, hot-gas manifolds.
    lathe(bm_hw, [(ch_r * 1.25, 0.0), (ch_r * 1.2, hw * 0.45), (ch_r * 0.7, hw * 0.75), (0.05, hw)],
          (x, y, ph), segs // 2)
    for s in (-1, 1):
        px, py = x + s * ch_r * 1.35, y + s * ch_r * 0.4
        lathe(bm_hw, [(ch_r * 0.55, 0.0), (ch_r * 0.6, hw * 0.6), (ch_r * 0.35, hw * 0.85)], (px, py, ph - 0.2),
              12, cap_top=True)
        beam(bm_hw, (px, py, ph + hw * 0.3), (x, y, ph + hw * 0.2), ch_r * 0.35)          # manifold to injector
        beam(bm_hw, (px, py, ph - 0.15), (x + s * 0.1, y, top + 0.2), ch_r * 0.22)          # feed line
    # Gimbal actuators: two struts from the thrust structure to the powerhead.
    for s in (-1, 1):
        beam(bm_hw, (x + s * 0.5, y - 0.4, ph + hw + 0.4), (x + s * 0.15, y, ph + hw * 0.4), 0.07)


def booster_layout():
    """33 Raptors: 3 centre (gimballed), 10 middle (gimballed), 20 outer (fixed), as FlightCore's layout."""
    out = []
    for count, rad, phase in ((3, 0.95, 0.0), (10, 2.35, 0.15), (20, 3.85, 0.0)):
        for i in range(count):
            a = phase + 2 * math.pi * i / count
            out.append((rad * math.cos(a), rad * math.sin(a), count))
    return out


def ship_layout():
    sl = [(1.15 * math.cos(2 * math.pi * i / 3), 1.15 * math.sin(2 * math.pi * i / 3), False) for i in range(3)]
    vac = [(2.75 * math.cos(2 * math.pi * i / 3 + math.pi / 3), 2.75 * math.sin(2 * math.pi * i / 3 + math.pi / 3), True)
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


def grid_fin(frame, lattice, a, r, zc, g=None):
    """One V3 grid fin standing out from the hull at angle a (radians) with its centre at height zc, after SpaceX's
    photos of the first V3 fin (Aug 13, 2025): no outer frame, just a lattice of large diamond cells whose thin
    webs have scalloped edges, deepest where they cross, so the outline is the cut cells' wavy edge. Seen face on
    it is a rounded six-sided panel, narrower at the root and the tip than across its middle, as in the X Pulse
    Booster 23 teardown (Dec 22, 2026). At the root, a solid mounting plate with the new catch point on top, and a
    short stalk to the hull; the shaft and actuator are inside the tank, as SpaceX says."""
    g = g or GRID_FIN
    span, gap, wr, dep, cell, web = (g[k] for k in ("span", "gap", "w_root", "depth", "cell", "web"))
    d, t = Vector((math.cos(a), math.sin(a), 0.0)), Vector((-math.sin(a), math.cos(a), 0.0))
    rz = Matrix.Rotation(a, 3, "Z")
    plate = 0.22

    def world(u, v, w=0.0):
        return d * (r + gap + u) + t * v + Vector((0, 0, zc + w))

    # Outline, counter-clockwise in (u, v): a six-sided panel, widest across its middle, with rounded corners.
    hexa = [(plate, -wr * 0.30), (plate + (span - plate) * 0.42, -wr / 2), (span, -wr * 0.27),
            (span, wr * 0.27), (plate + (span - plate) * 0.42, wr / 2), (plate, wr * 0.30)]
    outline = []
    for i, cur in enumerate(hexa):
        prv, nxt = hexa[i - 1], hexa[(i + 1) % len(hexa)]
        for k in range(4):                     # a short arc through each corner, cut at 18% of each side
            f = k / 3
            a0 = (cur[0] + (prv[0] - cur[0]) * 0.18, cur[1] + (prv[1] - cur[1]) * 0.18)
            a1 = (cur[0] + (nxt[0] - cur[0]) * 0.18, cur[1] + (nxt[1] - cur[1]) * 0.18)
            outline.append(((1 - f) ** 2 * a0[0] + 2 * f * (1 - f) * cur[0] + f * f * a1[0],
                            (1 - f) ** 2 * a0[1] + 2 * f * (1 - f) * cur[1] + f * f * a1[1]))

    step = cell * math.sqrt(2.0)
    fams = []
    for sgn in (1, -1):
        dirv = (1 / math.sqrt(2), sgn / math.sqrt(2))
        fams.append((sgn, dirv))

    def crossings(p, dirv, sgn):
        """Params along the line where the other family's lines cross it."""
        out = []
        osgn = -sgn
        # other family: lines through (span/2 + j*step/2, 0) with direction (1, osgn)/sqrt2,
        # i.e. u - osgn*v = span/2 + j*step/2 (scaled); solve for s
        for j in range(-30, 31):
            cst = span / 2 + j * step / 2
            den = dirv[0] - osgn * dirv[1]
            if abs(den) < 1e-9:
                continue
            out.append((cst - (p[0] - osgn * p[1])) / den)
        return out

    for sgn, dirv in fams:
        for k in range(-30, 31):
            p = (span / 2 + k * step / 2, 0.0)
            seg = _clip_line(p, dirv, outline)
            if not seg:
                continue
            s0, s1 = seg
            cuts = sorted([s0, s1] + [x for x in crossings(p, dirv, sgn) if s0 < x < s1])
            full = step / 2 * math.sqrt(2.0) / 2 * 2      # spacing of crossings along a line
            for x0, x1 in zip(cuts, cuts[1:]):
                m = 6
                rows = []
                for i in range(m + 1):
                    sx = x0 + (x1 - x0) * i / m
                    # depth dips mid-way between crossings: the webs' scalloped edges
                    ph = (sx - x0) / max(1e-6, full)
                    if x0 == s0 and x1 != s1:
                        ph = 1.0 - (x1 - sx) / max(1e-6, full)
                    dd = dep * (1.0 - 0.38 * math.sin(math.pi * min(1.0, max(0.0, ph))))
                    uu, vv = p[0] + dirv[0] * sx, p[1] + dirv[1] * sx
                    rows.append((world(uu, vv, -dd / 2), world(uu, vv, dd / 2)))
                vs = [(lattice.verts.new(lo), lattice.verts.new(hi)) for lo, hi in rows]
                for (a0, b0), (a1, b1) in zip(vs, vs[1:]):
                    lattice.faces.new((a0, a1, b1, b0))
    # Root plate with the catch point on top, and the shaft collar to the hull.
    box(frame, world(plate / 2, 0.0), (plate, wr * 0.62, dep * 1.15), rz)
    box(frame, world(plate / 2, 0.0, dep * 0.58 + 0.25), (0.6, 1.2, 0.5), rz)          # catch point
    lathe_c = d * (r + gap / 2 + 0.05) + Vector((0, 0, zc))
    box(frame, lathe_c, (gap + 0.1, 0.9, 0.9), rz)                                      # short stalk
    box(frame, d * (r + 0.06) + Vector((0, 0, zc)), (0.12, 1.6, 1.6), rz)                  # its flange on the hull


def build_booster(name="SuperHeavy", base=(0, 0, 0), firing=False, fin_angles_deg=None):
    """fin_angles_deg: where the grid fins stand around the hull, degrees from +X. A V3 booster has three: two
    opposite each other, which land on the catch arms, and one halfway between, leaving one side open (the default,
    as in SpaceX's Booster 23 photos and the X Pulse Booster 23 teardown)."""
    r = VEHICLE["diameter"] / 2
    h = VEHICLE["booster_h"]
    drop = VEHICLE["booster_drop"]
    steel, dark, bells, hw = (bmesh.new() for _ in range(4))
    hull_rings(steel, r, drop, h - 3.0)
    # Aft skirt edge and thrust puck: the plate the engines hang from, seen from below.
    lathe(dark, [(r, drop), (r - 0.25, drop + 0.05), (r - 0.25, drop + 0.4)], (0, 0, 0), 96)
    lathe(dark, [(r - 0.25, 2.9), (0.0, 2.9)], (0, 0, 0), 64)
    # Hot-staging ring: an open V-truss between two rings, with the top dome showing through, as in the
    # X Pulse Booster 23 teardown, so the ship's engines can fire through it at staging.
    lathe(steel, [(r, h - 3.0), (r, h - 2.65), (r - 0.35, h - 2.65), (r - 0.35, h - 3.0)], (0, 0, 0), 96)
    lathe(steel, [(r, h - 0.35), (r, h), (r - 0.35, h), (r - 0.35, h - 0.35)], (0, 0, 0), 96)
    lathe(steel, [(r - 0.3, h - 3.0)] + [((r - 0.3) * math.cos(k * math.pi / 16), h - 3.0 +
          1.9 * math.sin(k * math.pi / 16)) for k in range(1, 9)], (0, 0, 0), 64)   # top dome
    nv = 20
    for i in range(nv):
        a0, a1 = 2 * math.pi * i / nv, 2 * math.pi * (i + 0.5) / nv
        a2 = 2 * math.pi * (i + 1) / nv
        lo0 = Vector(((r - 0.18) * math.cos(a0), (r - 0.18) * math.sin(a0), h - 2.65))
        hi = Vector(((r - 0.18) * math.cos(a1), (r - 0.18) * math.sin(a1), h - 0.35))
        lo1 = Vector(((r - 0.18) * math.cos(a2), (r - 0.18) * math.sin(a2), h - 2.65))
        beam(steel, lo0, hi, 0.26)
        beam(steel, hi, lo1, 0.26)
    # Grid fins, catch pins, chines.
    angles = [math.radians(d) for d in (fin_angles_deg or BOOSTER_FIN_ANGLES)]
    for a in angles:
        grid_fin(dark, dark, a, r, h - GRID_FIN["down"])
    for s in (-1, 1):
        box(steel, (s * (r + 0.25), 0, h * 0.3), (0.5, 1.1, h * 0.5))
    for (x, y, ring) in booster_layout():
        raptor(bells, hw, x, y, 0.0, VEHICLE["sl_exit_r"], VEHICLE["raptor_len"])
    obs = [new_obj(name + "_Steel", steel, mat_metal("Stainless", (0.78, 0.78, 0.80), 0.22, streak=True)),
           new_obj(name + "_Dark", dark, mat_metal("DarkSteel", (0.08, 0.08, 0.09), 0.5, 0.6)),
           new_obj(name + "_Bells", bells, mat_bell()),
           new_obj(name + "_Engines", hw, mat_metal("EngineHardware", (0.36, 0.35, 0.33), 0.35, 0.9))]
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    for o in obs:
        o.parent = root
    root.location = base
    return root


NOSE_BLUNT = 1.3                          # m the rounded tip stands below the nose curve's own point (catch views)
PIN_OUT, PIN_H, PIN_W = 0.28, 0.42, 0.5  # how far each catch pin stands off the hull, its height and width
SHIP_PIN_Z = 39.6                       # underside of the ship's catch pins above its base
FWD_FLAP_Z = (41.2, 49.6)               # the forward flaps' root, bottom and top: just above the catch pins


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


def build_ship(name="Starship", base=(0, 0, 0), yaw=0.0, fwd_fold_deg=0.0):
    """The ship. fwd_fold_deg folds the forward flaps back toward the leeward side about their hinges (0 = spread),
    as they are stowed for the tower catch."""
    r = VEHICLE["diameter"] / 2
    h = VEHICLE["ship_h"]
    z_skirt = 0.9                         # sea-level bells hang ~0.9 m below the aft skirt
    z_og = h * 0.68
    steel, tiles, bells, hw = (bmesh.new() for _ in range(4))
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
    lathe(tiles, [(r - 0.2, 2.6), (0.0, 2.6)], (0, 0, 0), 64)   # aft dome / engine bay floor
    tile_ship_body(heat, shade, rnd, r, h, z_og, z_skirt + 0.5)
    # Flaps, each a thick plate standing out from the hull: tiled on its windward face, bare steel on its leeward
    # face. The aft pair sit on the line between the tiled and bare halves; the smaller forward pair sit high on the
    # nose and further round toward the leeward side, 140 degrees apart. Shapes after the X Pulse ship teardown
    # (Dec 23, 2026): the aft flaps are long, thin plates about 17 m long down the lower body, and the forward
    # flaps slim and swept back along the nose.
    def flap(phi, outline, thick, fold=None):
        dvec = Vector((math.cos(phi), math.sin(phi), 0.0))
        tvec = Vector((-math.sin(phi), math.cos(phi), 0.0))
        wind = tvec if tvec.x > 0 else -tvec
        put, wind_f = (lambda p: p), wind
        if fold:                                  # ((radius, z) of the hinge's two ends, degrees toward leeward)
            (ra, za), (rb, zb), deg = fold
            h0, h1 = dvec * ra + Vector((0, 0, za)), dvec * rb + Vector((0, 0, zb))
            axis = (h1 - h0).normalized()
            rot = Matrix.Rotation(math.radians(deg), 3, axis)
            if (rot @ dvec).x > dvec.x:           # leeward is -X
                rot = Matrix.Rotation(-math.radians(deg), 3, axis)
            put, wind_f = (lambda p: h0 + rot @ (p - h0)), rot @ wind
        tile_flap(heat, shade, rnd, outline,
                  lambda u, z: (put(dvec * u + Vector((0, 0, z)) + wind * (thick / 2)), wind_f))
        for bm_, o0, o1 in ((tiles, 0.0, thick / 2), (steel, -thick / 2, 0.0)):
            top = [bm_.verts.new(put(dvec * u + Vector((0, 0, z)) + wind * o1)) for (u, z) in outline]
            bot = [bm_.verts.new(put(dvec * u + Vector((0, 0, z)) + wind * o0)) for (u, z) in outline]
            bm_.faces.new(top)
            bm_.faces.new(list(reversed(bot)))
            for i in range(len(outline)):
                j = (i + 1) % len(outline)
                bm_.faces.new((bot[i], bot[j], top[j], top[i]))

    aft = [(r + 0.1, 1.0), (r + 2.3, 1.05), (r + 2.8, 1.5), (r + 2.8, 11.5), (r + 2.4, 13.8), (r + 1.2, 16.4),
           (r + 0.1, 18.1)]
    fz0, fz1 = FWD_FLAP_Z
    root = [(ogive_r(fz1 - (fz1 - fz0) * k / 8, r, h, z_og) + 0.08, fz1 - (fz1 - fz0) * k / 8) for k in range(9)]
    r0 = root[-1][0]
    # A tall trapezoid: square lower edge, upright outer edge, long swept leading edge up the nose (Flight 15 and 16
    # catch close-ups).
    fwd = [root[-1], (r0 + 2.2, fz0 + 0.05), (r0 + 2.55, fz0 + 0.5), (r0 + 2.35, fz0 + 2.9),
           (r0 + 0.2, fz0 + 6.9)] + root[:-1]
    fold = (root[-1], root[0], fwd_fold_deg) if fwd_fold_deg else None
    for s in (-1, 1):
        flap(s * math.pi / 2, aft, 0.4)
        flap(s * math.radians(110.0), list(reversed(fwd)) if s < 0 else fwd, 0.35, fold)
        a_cov = s * math.radians(98.0)                                    # aft flap hinge fairing, leeward
        box(steel, (math.cos(a_cov) * (r + 0.25), math.sin(a_cov) * (r + 0.25), 9.5), (0.5, 1.1, 17.0),
            Matrix.Rotation(a_cov, 3, "Z"))
        box(steel, (math.cos(a_cov) * (r + 0.35), math.sin(a_cov) * (r + 0.35), 19.0), (0.7, 2.0, 2.6),
            Matrix.Rotation(a_cov, 3, "Z"))                               # aft flap actuator housing
        # Catch pins: small nubs just under the forward flaps, standing about a quarter of a metre off the hull
        # (measured against the 9 m hull in SpaceX's close-ups). The ship hangs from their undersides.
        rp = ogive_r(SHIP_PIN_Z + PIN_H / 2, r, h, z_og)
        box(hw, (0.0, s * (rp + PIN_OUT / 2 - 0.1), SHIP_PIN_Z + PIN_H / 2), (PIN_W, PIN_OUT + 0.2, PIN_H))
    # Raceway: the conduit running up the leeward side, and the payload door, as in the teardown.
    a_rw = math.radians(-145.0)
    box(steel, (math.cos(a_rw) * (r + 0.18), math.sin(a_rw) * (r + 0.18), (3.0 + z_og) / 2),
        (0.36, 0.55, z_og - 3.0), Matrix.Rotation(a_rw, 3, "Z"))
    a_pz = math.radians(180.0)
    box(hw, (math.cos(a_pz) * (r + 0.03), math.sin(a_pz) * (r + 0.03), z_og - 4.5), (0.1, 4.2, 1.2),
        Matrix.Rotation(a_pz, 3, "Z"))
    skirts = bmesh.new()
    for (x, y, vac) in ship_layout():
        raptor(bells, hw, x, y, 0.0, VEHICLE["rvac_exit_r"] if vac else VEHICLE["sl_exit_r"],
               VEHICLE["rvac_len"] if vac else VEHICLE["raptor_len"], vac=vac, bm_skirt=skirts)
    obs = [new_obj(name + "_Steel", steel, mat_metal("Stainless", (0.78, 0.78, 0.80), 0.22, streak=True)),
           new_obj(name + "_Tiles", tiles, mat_tiles()),
           new_obj(name + "_HeatTiles", heat, mat_tile_array(), smooth=False),
           new_obj(name + "_Bells", bells, mat_bell()),
           new_obj(name + "_Skirts", skirts, mat_metal("NozzleSkirt", (0.46, 0.45, 0.42), 0.36, 0.95), False),
           new_obj(name + "_Engines", hw, mat_metal("EngineHardware", (0.36, 0.35, 0.33), 0.35, 0.9))]
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    for o in obs:
        o.parent = root
    root.location = base
    root.rotation_euler = (0, 0, yaw)
    return root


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
