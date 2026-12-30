"""Close-up stills of the vehicles' grid fins and flaps.

blender -b --factory-startup -P tools/blender/vehicle_stills.py -- <out dir> [view,view]
(VEH_SAMPLES sets the samples; finish with finish_stills.py.)
"""
import sys, bpy, math, os
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import starship_scene as ss
out = sys.argv[sys.argv.index("--") + 1]
res = (1280, 720); samples = int(__import__("os").environ.get("VEH_SAMPLES", "48"))
views = {
  # name: (builder, cam pos, target, lens)
  "grid_fins": ("booster", (-16.0, -22.0, 70.0), (0.0, 0.0, 62.0), 40.0),
  "grid_fin_below": ("booster", (-9.0, -12.0, 52.0), (0.0, 0.0, 63.4), 22.0),
  "ship_flaps": ("ship", (60.0, -55.0, 28.0), (0.0, 0.0, 26.0), 30.0),
  "forward_flap": ("ship", (14.0, -26.0, 44.0), (0.0, -4.0, 40.0), 35.0),
  "aft_flap": ("ship", (16.0, -24.0, 9.0), (0.0, -6.0, 7.5), 30.0),
  "ship_leeward": ("ship", (-62.0, -80.0, 24.0), (0.0, 0.0, 25.0), 30.0),
  "booster_top": ("booster", (-22.0, -30.0, 78.0), (0.0, 0.0, 64.0), 30.0),
  "ship_engine_bay": ("ship", (3.0, -9.0, -11.0), (0.0, 0.0, 1.6), 38.0),
  "booster_aft": ("booster", (5.0, -10.0, -9.0), (0.0, 0.0, 2.0), 36.0),
  "hot_stage": ("booster", (-6.0, -22.0, 73.5), (0.0, 0.0, 68.0), 40.0),
  "booster_side": ("booster", (-60.0, -85.0, 30.0), (0.0, 0.0, 36.0), 34.0),
  "ship_front": ("ship", (110.0, -1.0, 22.0), (0.0, 0.0, 26.0), 62.0),
  "ship_side": ("ship", (-55.0, -95.0, 20.0), (0.0, 0.0, 26.0), 62.0),
  "hot_stage_level": ("booster", (6.0, -24.0, 67.5), (0.5, 0.0, 66.5), 42.0),
  "aft_flap_leeward": ("ship", (-16.0, -20.0, 4.0), (0.0, -5.0, 7.0), 26.0),
  "raptor3": ("ship", (0.4, -3.9, 0.9), (0.3, 0.0, 2.3), 20.0),
  "tiles_body": ("ship", (7.6, -2.2, 15.8), (4.5, 0.4, 15.0), 35.0),
  "tiles_seam": ("ship", (5.8, -8.8, 22.5), (1.0, -4.4, 21.6), 40.0),
  "nose_tip": ("ship", (6.6, -3.2, 50.6), (0.6, 0.0, 49.0), 45.0),
  "aft_flap_tiles": ("ship", (7.8, -6.0, 10.0), (0.2, -6.0, 9.2), 30.0),
  "fwd_flap_tiles": ("ship", (5.8, -7.4, 41.5), (-1.7, -4.7, 40.0), 40.0),
  "catch_fitting": ("ship", (3.6, -9.6, 42.6), (0.0, -4.6, 39.9), 38.0),
  "catch_fitting_below": ("ship", (-2.2, -7.4, 37.4), (0.0, -4.7, 39.9), 38.0),
  "catch_fitting_flapcam": ("ship", (0.5, -5.05, 42.9), (0.15, -4.95, 39.6), 34.0),   # as Ship 42 saw its own landing on the rails
  "catch_fitting_lee": ("ship", (-14.0, -10.0, 49.0), (-1.0, -3.6, 39.5), 48.0),
  "tiles_windward": ("ship", (30.0, -6.0, 14.0), (0.0, 0.0, 16.0), 32.0),
}
names = sys.argv[sys.argv.index("--") + 2].split(",") if len(sys.argv) > sys.argv.index("--") + 2 else list(views)
for n in names:
    kind, pos, tgt, lens = views[n]
    ss.clear()
    ss.build_world(28, 140, 1.0)
    if kind == "booster":
        ss.build_booster(base=(0, 0, 0), fin_angles_deg=ss.BOOSTER_FIN_ANGLES)
    else:
        ss.build_ship(base=(0, 0, 0))
    if n in ("ship_engine_bay", "booster_aft", "raptor3"):      # work lights under the vehicle, as on the stand
        for loc, size, watts in (((7.0, -7.0, -8.0), 3.0, 9000.0), ((-6.0, -3.0, -9.0), 2.0, 4000.0)):
            lamp = bpy.data.objects.new("Work", bpy.data.lights.new("Work", "AREA"))
            lamp.data.size, lamp.data.energy, lamp.location = size, watts, loc
            lamp.rotation_euler = (Vector((0.0, 0.0, 2.0)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
            bpy.context.collection.objects.link(lamp)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    bpy.context.collection.objects.link(cam)
    cam.location = pos
    cam.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    bpy.context.scene.camera = cam
    ss.setup_render(res, samples)
    bpy.context.scene.render.filepath = f"{out}/{n}.png"
    bpy.ops.render.render(write_still=True)
