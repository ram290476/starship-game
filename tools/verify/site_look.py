#!/usr/bin/env python3
"""Layout of the 'spaceport_dusk' site look (Content/Data/SiteLook.json), in Python.

This mirrors ASpaceportLookActor::BuildLayout (C++) so previz and tests can see exactly what the game places:
a full stack beside every pad, tower work lights and a red beacon, a wide avenue along the row of pads with blue
edge lights and a dashed centre line, service vehicles at each pad, and a transporter path along the avenue.

Coordinates are Unreal metres from the site origin, as in Sites.json after loading: x east, y south (z up).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LOOK_JSON = REPO / "unreal/StarshipLanding/Content/Data/SiteLook.json"
SITES_JSON = REPO / "unreal/StarshipLanding/Content/Data/Sites.json"
EARTH_R = 6371000.0


LOOK_ALIASES = {"dusk": "spaceport_dusk", "golden": "launch_golden"}  # ?Look= short names, as AStarshipGameMode


def load_look(name: str | None = None) -> dict:
    data = json.loads(LOOK_JSON.read_text(encoding="utf-8"))
    name = LOOK_ALIASES.get(name, name) if name else None
    return data["looks"][name or data["default"]]


def load_sites() -> dict:
    return json.loads(SITES_JSON.read_text(encoding="utf-8"))


def _local(origin: dict | None, p: dict | None) -> tuple[float, float] | None:
    """Same rule as FSiteDatabase: {lat, lon} relative to the site origin, or schematic {x, z} metres (z south)."""
    if not p:
        return None
    if "lat" in p and origin and "lat" in origin:
        rad = math.pi / 180
        east = (p["lon"] - origin["lon"]) * rad * math.cos(origin["lat"] * rad) * EARTH_R
        north = (p["lat"] - origin["lat"]) * rad * EARTH_R
        return (east, -north)
    if "x" in p:
        return (float(p["x"]), float(p["z"]))
    return None


@dataclass
class Pad:
    id: str
    pos: tuple[float, float]
    tower: tuple[float, float] | None
    tower_h: float


@dataclass
class Layout:
    site_id: str
    pads: list[Pad]
    axis: tuple[float, float]          # unit vector along the row of pads
    normal: tuple[float, float]        # unit vector from the pads toward the avenue
    avenue_a: tuple[float, float]      # avenue centre line, start and end
    avenue_b: tuple[float, float]
    avenue_width: float
    stacks: list[tuple[str, tuple[float, float]]] = field(default_factory=list)  # (pad id, position)
    work_lights: list[tuple[float, float, float]] = field(default_factory=list)  # x, y, height
    beacons: list[tuple[float, float, float]] = field(default_factory=list)
    edge_lights: list[tuple[float, float]] = field(default_factory=list)
    centre_dashes: list[tuple[tuple[float, float], tuple[float, float]]] = field(default_factory=list)
    vehicles: list[tuple[float, float]] = field(default_factory=list)


def site_pads(site: dict) -> list[Pad]:
    origin = site.get("origin")
    out = []
    for p in site["pads"]:
        pos = _local(origin, p.get("position")) or (0.0, 0.0)
        tower = p.get("tower")
        tpos = _local(origin, tower.get("position")) if tower else None
        out.append(Pad(p["id"], pos, tpos, float(tower.get("heightM", 145.0)) if tower else 0.0))
    return out


def row_axis(points: list[tuple[float, float]]) -> tuple[float, float]:
    """Principal direction of the pads (east for a single pad): angle = atan2(2 cxy, cxx - cyy) / 2."""
    if len(points) < 2:
        return (1.0, 0.0)
    mx = sum(p[0] for p in points) / len(points)
    my = sum(p[1] for p in points) / len(points)
    cxx = sum((p[0] - mx) ** 2 for p in points)
    cyy = sum((p[1] - my) ** 2 for p in points)
    cxy = sum((p[0] - mx) * (p[1] - my) for p in points)
    a = 0.5 * math.atan2(2 * cxy, cxx - cyy)
    return (math.cos(a), math.sin(a))


def build_layout(site: dict, look: dict | None = None, flown_pad: str | None = None) -> Layout:
    look = look or load_look()
    pads = site_pads(site)
    pts = [p.pos for p in pads]
    ax = row_axis(pts)
    nrm = (-ax[1], ax[0])
    # Avenue on the side away from the towers.
    offs = [(p.tower[0] - p.pos[0], p.tower[1] - p.pos[1]) for p in pads if p.tower]
    if offs:
        tx = sum(o[0] for o in offs) / len(offs)
        ty = sum(o[1] for o in offs) / len(offs)
        if tx * nrm[0] + ty * nrm[1] > 0:
            nrm = (-nrm[0], -nrm[1])
    av = look["avenue"]
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    along = [(p[0] - cx) * ax[0] + (p[1] - cy) * ax[1] for p in pts]
    across = [(p[0] - cx) * nrm[0] + (p[1] - cy) * nrm[1] for p in pts]
    off = max(across) + float(av["offsetM"])
    s0, s1 = min(along) - float(av["overhangM"]), max(along) + float(av["overhangM"])
    a = (cx + ax[0] * s0 + nrm[0] * off, cy + ax[1] * s0 + nrm[1] * off)
    b = (cx + ax[0] * s1 + nrm[0] * off, cy + ax[1] * s1 + nrm[1] * off)
    lay = Layout(site["id"], pads, ax, nrm, a, b, float(av["widthM"]))

    st = look["stacks"]
    for p in pads:
        if st.get("onEveryPad", True) and not (st.get("skipFlownPad", True) and p.id == flown_pad):
            lay.stacks.append((p.id, p.pos))
    tl = look["towerLights"]
    for p in pads:
        if not p.tower:
            continue
        # The four corners (Ram's catch reference) or the centre column, every workSpacingM, as the C++.
        hw = float(tl.get("towerWidthM", 12.0)) / 2
        corners = [(hw, hw), (-hw, hw), (hw, -hw), (-hw, -hw)] if tl.get("cornerLights", True) else [(0.0, 0.0)]
        h = 20.0
        while h <= p.tower_h - 10.0:
            for cx_, cy_ in corners:
                lay.work_lights.append((p.tower[0] + cx_, p.tower[1] + cy_, h))
            h += float(tl["workSpacingM"])
        lay.beacons.append((p.tower[0], p.tower[1], p.tower_h + 2.0))
        every = float(tl.get("beaconEveryM", 0.0))
        if tl.get("cornerLights", True) and every > 0:
            h = every
            while h < p.tower_h - 5.0:
                for cx_, cy_ in corners:
                    lay.beacons.append((p.tower[0] + cx_ * 1.05, p.tower[1] + cy_ * 1.05, h))
                h += every
    # Gigabays on the tile: a roof beacon and work lights along the door edges (as the C++).
    for bay in site.get("gigabays", []) or []:
        if not bay.get("onTile"):
            continue
        bp = _local(site.get("origin"), bay.get("position"))
        if not bp:
            continue
        bh = float(bay.get("heightM", 100.0))
        lay.beacons.append((bp[0], bp[1], bh + 2.0))
        h = 10.0
        while h <= bh - 5.0:
            for side in (-1, 1):
                lay.work_lights.append((bp[0] + 40.0 * side, bp[1], h))
            h += float(tl["workSpacingM"]) * 0.5
    length = s1 - s0
    # The avenue can be off (launch_golden): no edge lights or centre line then, as in the C++.
    avenue_on = bool(av.get("enabled", True))
    n = int(length // float(av["edgeLightSpacingM"])) + 1 if avenue_on else 0
    half = lay.avenue_width / 2
    for i in range(n):
        t = i * float(av["edgeLightSpacingM"])
        for side in (-1, 1):
            lay.edge_lights.append((a[0] + ax[0] * t + nrm[0] * half * side, a[1] + ax[1] * t + nrm[1] * half * side))
    t = 0.0
    while avenue_on and t + float(av["centreDashM"]) <= length:
        p0 = (a[0] + ax[0] * t, a[1] + ax[1] * t)
        p1 = (a[0] + ax[0] * (t + float(av["centreDashM"])), a[1] + ax[1] * (t + float(av["centreDashM"])))
        lay.centre_dashes.append((p0, p1))
        t += float(av["centreDashM"]) + float(av["centreGapM"])
    per = int(look["serviceVehicles"]["perPad"])
    for p in pads:
        for k in range(per):
            along_off = (k - (per - 1) / 2) * 18.0
            lay.vehicles.append((p.pos[0] + nrm[0] * 45.0 + ax[0] * along_off, p.pos[1] + nrm[1] * 45.0 + ax[1] * along_off))
    return lay


def transporter_position(lay: Layout, t: float, speed: float) -> tuple[float, float]:
    """Back and forth along the avenue centre line, starting at its middle (same as the C++ Tick)."""
    length = math.hypot(lay.avenue_b[0] - lay.avenue_a[0], lay.avenue_b[1] - lay.avenue_a[1])
    if length <= 0:
        return lay.avenue_a
    d = (0.5 * length + t * speed) % (2 * length)
    d = d if d <= length else 2 * length - d
    return (lay.avenue_a[0] + lay.axis[0] * d, lay.avenue_a[1] + lay.axis[1] * d)


def point_segment_distance(p, a, b) -> float:
    vx, vy = b[0] - a[0], b[1] - a[1]
    L2 = vx * vx + vy * vy or 1.0
    u = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2))
    return math.hypot(p[0] - a[0] - u * vx, p[1] - a[1] - u * vy)
