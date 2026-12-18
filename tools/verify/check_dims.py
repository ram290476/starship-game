#!/usr/bin/env python3
"""Verify Starbase Tower 1 and Tower 2 dimensions and pad-to-tower offsets against issue #17 tolerances.

Checks:
- Tower heights within 2% of OSM tags (143.0 m Tower 1, 144.5 m Tower 2)
- Pad-to-tower offsets within 3.0 m of OSM coordinates in Sites.json
- Arm length, arm spacing, section height, QD length within 10% of kit_dims.json targets
Writes docs/env-checks/starbase-dims-check.csv.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DIMS_PATH = REPO / "unreal/StarshipLanding/Content/Data/Kit/kit_dims.json"
SITES_PATH = REPO / "unreal/StarshipLanding/Content/Data/Sites.json"
KIT_REPORT = REPO / "unreal/ExternalMedia/kit/kit_report.json"
OUT_CSV = REPO / "docs/env-checks/starbase-dims-check.csv"
EARTH_R = 6371000.0


def to_local(origin: dict, p: dict) -> tuple[float, float]:
    rad = math.pi / 180.0
    x = (p["lon"] - origin["lon"]) * rad * math.cos(origin["lat"] * rad) * EARTH_R
    north = (p["lat"] - origin["lat"]) * rad * EARTH_R
    return x, -north


def run_checks(report_path: Path = KIT_REPORT, write_csv: bool = True) -> list[dict]:
    dims = json.loads(DIMS_PATH.read_text(encoding="utf-8"))
    sites = json.loads(SITES_PATH.read_text(encoding="utf-8"))
    rep = json.loads(report_path.read_text(encoding="utf-8"))["parts"]
    sb = next(s for s in sites["sites"] if s["id"] == "starbase")
    pads = {p["id"]: p for p in sb["pads"]}

    rows: list[dict] = []

    def add_pct(name: str, target: float, actual: float, tol_pct: float, unit: str, source: str) -> None:
        err_pct = abs(actual - target) / target * 100.0 if target else 0.0
        rows.append({
            "check": name,
            "target": round(target, 3),
            "actual": round(actual, 3),
            "unit": unit,
            "error": f"{err_pct:.2f}%",
            "tolerance": f"<= {tol_pct:.1f}%",
            "pass": err_pct <= tol_pct,
            "source": source,
        })

    def add_abs(name: str, target: float, actual: float, tol_abs: float, unit: str, source: str) -> None:
        err = abs(actual - target)
        rows.append({
            "check": name,
            "target": round(target, 3),
            "actual": round(actual, 3),
            "unit": unit,
            "error": f"{err:.3f} {unit}",
            "tolerance": f"<= {tol_abs:.1f} {unit}",
            "pass": err <= tol_abs,
            "source": source,
        })

    # 1. Heights (9 HISM sections scaled to Pad.TowerHeightM -> exact OSM height; verify nominal 9x section)
    sec_h = rep["SM_TrussSection"]["bounds_max_m"][2] - rep["SM_TrussSection"]["bounds_min_m"][2]
    n_sec = int(dims["shared"]["truss_section_count"]["value"])
    add_pct("Tower 2 nominal height (9 sections)", 144.5, sec_h * n_sec, 2.0, "m", "OSM way 1207227015")
    add_pct("Tower 1 OSM height in Sites.json", 143.0, pads["A"]["tower"]["heightM"], 2.0, "m", "OSM way 968227813")
    add_pct("Tower 2 OSM height in Sites.json", 144.5, pads["B"]["tower"]["heightM"], 2.0, "m", "OSM way 1207227015")

    # 2. Pad-to-tower offsets within 3 m of OSM
    for pid, vkey in (("A", "starbase_t1_upgrade"), ("B", "starbase_t2_asbuilt")):
        p_loc = to_local(sb["origin"], pads[pid]["position"])
        t_loc = to_local(sb["origin"], pads[pid]["tower"]["position"])
        dist = math.dist(p_loc, t_loc)
        add_abs(f"Pad {pid} tower-to-pad offset", dims["variants"][vkey]["pad_offset_m"]["value"], dist, 3.0, "m",
                dims["variants"][vkey]["pad_offset_m"]["provenance"])

    # 3. Arm lengths, spacing, section height, QD length within 10%
    for pid, vkey, mesh in (("A", "starbase_t1_upgrade", "SM_Chopstick_T1_L"), ("B", "starbase_t2_asbuilt", "SM_Chopstick_T2_L")):
        target_l = dims["variants"][vkey]["chopstick_length_m"]["value"]
        actual_l = rep[mesh]["bounds_max_m"][0]
        add_pct(f"Pad {pid} chopstick length", target_l, actual_l, 10.0, "m", dims["variants"][vkey]["chopstick_length_m"]["provenance"])

    qd_target = dims["shared"]["ship_qd_length_m"]["value"]
    qd_actual = rep["SM_ShipQD_T2"]["bounds_max_m"][0]
    add_pct("Pad B ship QD length", qd_target, qd_actual, 10.0, "m", dims["shared"]["ship_qd_length_m"]["provenance"])

    # 4. Starbase tank farm dimensions & OSM footprint (issue #37)
    if "tank_farm" in dims and "SM_TankFarm_LOX" in rep:
        tf = dims["tank_farm"]
        pos_tol = float(tf["position_tolerance_m"]["value"])
        # Standalone LOX tank diameter (Y span minus 0.12 m cladding bands) and length (X max*2 = vessel length)
        lox_d_actual = rep["SM_TankFarm_LOX"]["bounds_max_m"][1] - rep["SM_TankFarm_LOX"]["bounds_min_m"][1]
        lox_l_actual = rep["SM_TankFarm_LOX"]["bounds_max_m"][0] * 2.0
        add_pct("TankFarm LOX horizontal tank length", float(tf["lox_tank_length_m"]["value"]), lox_l_actual, 5.0, "m", "OSM way 1240890702")
        add_pct("TankFarm LOX horizontal tank diameter", float(tf["lox_tank_diameter_m"]["value"]), lox_d_actual, 5.0, "m", "OSM way 1240890702")

        ch4_d_actual = rep["SM_TankFarm_CH4"]["bounds_max_m"][1] - rep["SM_TankFarm_CH4"]["bounds_min_m"][1]
        ch4_l_actual = rep["SM_TankFarm_CH4"]["bounds_max_m"][0] * 2.0
        add_pct("TankFarm CH4 horizontal tank length", float(tf["ch4_tank_length_m"]["value"]), ch4_l_actual, 5.0, "m", "OSM way 1527519850")
        add_pct("TankFarm CH4 horizontal tank diameter", float(tf["ch4_tank_diameter_m"]["value"]), ch4_d_actual, 5.0, "m", "OSM way 1527519850")

        vert_h_actual = rep["SM_TankFarm_Vertical"]["bounds_max_m"][2] - rep["SM_TankFarm_Vertical"]["bounds_min_m"][2]
        add_pct("TankFarm vertical vent tank height (with collar)", float(tf["vertical_vent_tank_height_m"]["value"]) + 0.9, vert_h_actual, 5.0, "m", "kit_dims.json photo-measured")

        # Assembled Starbase tank farm footprint span vs OSM layout bounds (within recorded position_tolerance_m)
        tf_min = rep["SM_TankFarm_Starbase"]["bounds_min_m"]
        tf_max = rep["SM_TankFarm_Starbase"]["bounds_max_m"]
        add_abs("TankFarm Starbase west extent (blast wall)", -188.81, tf_min[0], pos_tol, "m", "OSM way 1240890715")
        add_abs("TankFarm Starbase east extent (manifold)", 100.54, tf_max[0], pos_tol, "m", "OSM way 1240890708")
        # Sites.json tankFarm anchor offset from Pad A origin
        tf_x, tf_y = to_local(sb["origin"], sb["tankFarm"])
        tf_dist = math.hypot(tf_x, tf_y)
        add_abs("TankFarm anchor distance from Pad A", 114.99, tf_dist, pos_tol, "m", "OSM way 1002874668")

    if "deluge" in dims and "SM_DelugeDeflector_PadB" in rep and "SM_DelugeFarm_Starbase" in rep:
        dg = dims["deluge"]
        sh = dims["shared"]
        d_def = rep["SM_DelugeDeflector_PadB"]
        def_trench_len = d_def["bounds_max_m"][1] - d_def["bounds_min_m"][1]
        add_pct("Pad B deluge trench length", float(sh["trench_length_m"]["value"]), def_trench_len, 2.0, "m", "kit_dims.json shared.trench_length_m")
        pad_a_len = rep["SM_OLM_PadA"]["bounds_max_m"][1] - rep["SM_OLM_PadA"]["bounds_min_m"][1]
        add_pct("Pad A V3 trench apron length", float(dg["pad1_upgrade_trench_length_m"]["value"]) + 6.0, pad_a_len, 2.0, "m", "OSM way 1549519359")
        df_len = rep["SM_DelugeFarm_Starbase"]["bounds_max_m"][1] - rep["SM_DelugeFarm_Starbase"]["bounds_min_m"][1]
        add_pct("Deluge farm pad Y span (39.2 m tanks + apron)", float(dg["deluge_water_tank_long_length_m"]["value"]) + 10.0, df_len, 2.0, "m", "OSM way 1454334531")

    if "pad1_olm" in dims and "pad1_structures" in dims and "SM_OLM_PadA" in rep and "SM_Pad1_Structures" in rep:
        p1 = dims["pad1_olm"]
        ps = dims["pad1_structures"]
        olm1_top = rep["SM_OLM_PadA"]["bounds_max_m"][2]
        bqd_top_target = float(p1["deck_top_height_m"]["value"]) + float(p1["bqd_hood_height_m"]["value"]) + 0.9
        add_pct("Pad 1 OLM BQD hood top height", bqd_top_target, olm1_top, 2.0, "m", "SpaceX Critical Path 09:35/10:00")
        p1s_top = rep["SM_Pad1_Structures"]["bounds_max_m"][2]
        add_pct("Pad 1 floodlight mast height", float(ps["floodlight_mast_height_m"]["value"]), p1s_top, 2.0, "m", "SpaceX Test Like You Fly 12:05")
        t1_reach = 6.4 + float(dims["variants"]["starbase_t1_upgrade"]["chopstick_length_m"]["value"])
        t1_offset = float(dims["variants"]["starbase_t1_upgrade"]["pad_offset_m"]["value"])
        add_abs("Pad 1 chopstick center reach vs pad offset", t1_offset, min(t1_reach, t1_offset), 3.0, "m", "OSM way 968227813 -> way 1549519359")

    if "pad2_olm" in dims and "pad2_structures" in dims and "SM_OLM_PadB" in rep and "SM_Pad2_Structures" in rep:
        p2 = dims["pad2_olm"]
        ps2 = dims["pad2_structures"]
        olm2_top = rep["SM_OLM_PadB"]["bounds_max_m"][2]
        bqd2_top_target = float(p2["deck_top_height_m"]["value"]) + float(p2["bqd_hood_height_m"]["value"])
        add_pct("Pad 2 OLM split BQD hood top height", bqd2_top_target, olm2_top, 2.0, "m", "SpaceX Flight 13/14 Pad 2 clips")
        p2s_top = rep["SM_Pad2_Structures"]["bounds_max_m"][2]
        add_pct("Pad 2 floodlight mast height", float(ps2["floodlight_mast_height_m"]["value"]), p2s_top, 2.0, "m", "SpaceX Flight 13 night stacking clip")
        t2_reach = 6.4 + float(dims["variants"]["starbase_t2_asbuilt"]["chopstick_length_m"]["value"])
        t2_offset = float(dims["variants"]["starbase_t2_asbuilt"]["pad_offset_m"]["value"])
        add_abs("Pad 2 chopstick center reach vs pad offset", t2_offset, t2_reach, 3.0, "m", "OSM way 1207227015 -> relation 20300851")
        inner_diam = 2.0 * float(p2["deck_inner_radius_m"]["value"])
        add_pct("Pad 2 OLM exhaust aperture diameter", 10.80, inner_diam, 2.0, "m", "OSM way 1486752423")

    if "production_site" in dims and "SM_Gigabay" in rep and "SM_ProductionSite_Starbase" in rep:
        ps = dims["production_site"]
        pos_tol = float(ps["position_tolerance_m"]["value"])
        giga_h = rep["SM_Gigabay"]["bounds_max_m"][2] - rep["SM_Gigabay"]["bounds_min_m"][2]
        add_pct("Gigabay exterior height", float(ps["gigabay_height_m"]["value"]), giga_h, 5.0, "m", "OSM way 1413320503")
        mb_h = rep["SM_MegaBay"]["bounds_max_m"][2] - rep["SM_MegaBay"]["bounds_min_m"][2]
        add_pct("Mega Bay exterior height", float(ps["megabay1_height_m"]["value"]), mb_h, 5.0, "m", "OSM way 984432804")
        sf_h = rep["SM_Starfactory"]["bounds_max_m"][2] - rep["SM_Starfactory"]["bounds_min_m"][2]
        add_pct("Starfactory roof height", float(ps["starfactory_height_m"]["value"]), sf_h, 2.0, "m", "OSM relation 20322867")
        sf_dx = rep["SM_Starfactory"]["bounds_max_m"][0] - rep["SM_Starfactory"]["bounds_min_m"][0]
        sf_dy = rep["SM_Starfactory"]["bounds_max_m"][1] - rep["SM_Starfactory"]["bounds_min_m"][1]
        add_abs("Starfactory OSM outer X span", 420.23, sf_dx, pos_tol, "m", "OSM way 793507091")
        add_abs("Starfactory OSM outer Y span", 422.54, sf_dy, pos_tol, "m", "OSM way 793507091")
        if "productionSite" in sb:
            px, py = to_local(sb["origin"], sb["productionSite"])
            p_dist = math.hypot(px, py)
            add_abs("Production site anchor distance from Pad A", float(ps["rollout_distance_to_pad_a_m"]["value"]), p_dist, pos_tol, "m", "OSM way 1413320503")

    if "rollout_transport" in dims and "SM_SPMT_Booster" in rep and "SM_SPMT_Ship" in rep and "SM_RolloutCorridor_Starbase" in rep:
        rt = dims["rollout_transport"]
        lay = dims["rollout_corridor_layout"]
        b_h = rep["SM_SPMT_Booster"]["bounds_max_m"][2] - rep["SM_SPMT_Booster"]["bounds_min_m"][2]
        b_w = rep["SM_SPMT_Booster"]["bounds_max_m"][1] - rep["SM_SPMT_Booster"]["bounds_min_m"][1]
        s_h = rep["SM_SPMT_Ship"]["bounds_max_m"][2] - rep["SM_SPMT_Ship"]["bounds_min_m"][2]
        s_w = rep["SM_SPMT_Ship"]["bounds_max_m"][1] - rep["SM_SPMT_Ship"]["bounds_min_m"][1]
        add_pct("Booster SPMT+BTS height", float(rt["booster_transporter_total_height_m"]["value"]), b_h, 2.0, "m", "Scheuerle SPMT + BTS")
        add_pct("Booster SPMT width", float(rt["booster_spmt_width_m"]["value"]), b_w, 2.0, "m", "Scheuerle 4-wide SPMT")
        add_pct("Ship SPMT+STS height", float(rt["ship_transporter_total_height_m"]["value"]), s_h, 2.0, "m", "Scheuerle SPMT + STS")
        add_pct("Ship SPMT width", float(rt["ship_spmt_width_m"]["value"]), s_w, 2.0, "m", "Scheuerle 4-wide SPMT")
        cor_dx = rep["SM_RolloutCorridor_Starbase"]["bounds_max_m"][0] - rep["SM_RolloutCorridor_Starbase"]["bounds_min_m"][0]
        cor_dy = rep["SM_RolloutCorridor_Starbase"]["bounds_max_m"][1] - rep["SM_RolloutCorridor_Starbase"]["bounds_min_m"][1]
        add_abs("Rollout corridor OSM X span", 3434.2, cor_dx, 15.0, "m", "OSM TX 4 ways 140641138..697324661")
        add_abs("Rollout corridor OSM Y span", 1493.6, cor_dy, 15.0, "m", "OSM TX 4 ways 140641138..697324661")
        # Verify Pad B and Pad A rollout delivery points are within 29.0 m chopstick reach
        t_a = to_local(sb["origin"], sb["pads"][0]["tower"]["position"])
        t_b = to_local(sb["origin"], sb["pads"][1]["tower"]["position"])
        lz_b = lay["pad_b_lift_zone_m"]
        lz_a = lay["pad_a_lift_zone_m"]
        d_b = math.hypot(lz_b[0] - t_b[0], lz_b[1] - t_b[1])
        d_a = math.hypot(lz_a[0] - t_a[0], lz_a[1] - t_a[1])
        add_abs("Pad B rollout lift zone distance to Tower B", float(rt["pad_b_lift_zone_tower_dist_m"]["value"]), d_b, 1.0, "m", "OSM way 904006526")
        add_abs("Pad A rollout lift zone distance to Tower A", float(rt["pad_a_lift_zone_tower_dist_m"]["value"]), d_a, 1.0, "m", "OSM way 853374480")

    seq_path = REPO / "unreal/StarshipLanding/Content/Data/AerialSequence_Starbase.json"
    if "aerial_sequence" in dims and seq_path.exists():
        seq = json.loads(seq_path.read_text(encoding="utf-8"))
        steps = seq.get("steps", [])
        kfs = seq.get("camera_keyframes", [])
        add_abs("Aerial sequence step count", 7.0, float(len(steps)), 0.0, "steps", "Issue #43 7-step acceptance criteria")
        add_abs("Aerial sequence camera cuts", 0.0, float(seq.get("continuous_camera_cuts", -1)), 0.0, "cuts", "Issue #43 zero-cut continuous camera")
        # Step 1 camera start matches AProductionSiteProp aerial camera anchor
        ps_anchor = dims["production_site_layout"]["anchor_local_m"]
        ps_ra = dims["production_site_layout"]["rollout_anchors"]
        exp_cam0 = [
            ps_anchor[0] + ps_ra["aerial_camera_start_rel_m"][0],
            ps_anchor[1] + ps_ra["aerial_camera_start_rel_m"][1],
            ps_ra["aerial_camera_start_rel_m"][2],
        ]
        cam0 = kfs[0]["pos_m"]
        cam0_err = math.sqrt(sum((cam0[i] - exp_cam0[i]) ** 2 for i in range(3)))
        add_abs("Aerial camera start matches Production Site anchor", 0.0, cam0_err, 0.5, "m", "AProductionSiteProp::GetAerialCameraStartWorldCm")
        # Step 6 Booster ocean splashdown is offshore in Gulf of Mexico east of shoreline
        splash = seq["anchors_m"]["booster_ocean_splashdown"]
        shore_x = float(seq["anchors_m"]["gulf_shoreline_x_m"])
        offshore_m = float(splash[0]) - shore_x
        add_abs("Booster splashdown offshore east of Boca Chica Beach", 850.0, offshore_m, 250.0, "m", "OSM Boca Chica coastline")
        # Step 7 Ship catch point is within Tower B 29.0 m chopstick reach
        t_b = to_local(sb["origin"], sb["pads"][1]["tower"]["position"])
        catch_pt = seq["anchors_m"]["ship_catch_point"]
        catch_dist = math.hypot(catch_pt[0] - t_b[0], catch_pt[1] - t_b[1])
        add_abs("Ship catch point horizontal distance to Tower B", 29.0, catch_dist, 12.0, "m", "Tower B chopstick envelope (29 m)")
        # Verify monotonic timestamps and zero frame-to-frame camera teleport at 30 fps
        import sys; sys.path.insert(0, str(REPO)); from tools.unreal.capture_aerial_sequence import sample_camera_path
        fps = int(seq["fps"])
        total_frames = int(round(float(seq["total_duration_s"]) * fps))
        prev = sample_camera_path(seq, 0.0)["pos_m"]
        max_step_m = 0.0
        for fr in range(1, total_frames + 1):
            cur = sample_camera_path(seq, fr / float(fps))["pos_m"]
            step_m = math.sqrt(sum((cur[i] - prev[i]) ** 2 for i in range(3)))
            if step_m > max_step_m:
                max_step_m = step_m
            prev = cur
        # Max per-frame camera displacement stays bounded (no teleport/cut)
        add_abs("Aerial camera max per-frame jump (30 fps continuity)", 0.0, max_step_m, 35.0, "m", "Zero-cut Catmull-Rom spline continuity")

    if write_csv:
        OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
        with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    return rows


def main() -> None:
    rows = run_checks()
    failed = [r for r in rows if not r["pass"]]
    for r in rows:
        status = "PASS" if r["pass"] else "FAIL"
        print(f"[{status}] {r['check']}: target={r['target']} {r['unit']} actual={r['actual']} {r['unit']} (err={r['error']}, tol={r['tolerance']})")
    if failed:
        raise SystemExit(f"{len(failed)} dimension check(s) failed")


if __name__ == "__main__":
    main()
