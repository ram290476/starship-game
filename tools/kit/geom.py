"""Geometry primitives in Unreal local metres (+X forward, +Y right, +Z up).

All primitives emit outward-facing faces with consistent winding matching glb.ue_to_gltf().
"""
from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

from glb import PrimitiveData, Vec3


def _add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a: Vec3) -> Vec3:
    l = math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
    if l < 1e-12:
        return (0.0, 0.0, 1.0)
    return (a[0] / l, a[1] / l, a[2] / l)


class MeshBuilder:
    """Collects geometry into per-material PrimitiveData slots in UE local metres."""

    def __init__(self) -> None:
        self._slots: Dict[str, PrimitiveData] = {}

    def slot(self, mat: str) -> PrimitiveData:
        if mat not in self._slots:
            self._slots[mat] = PrimitiveData(mat)
        return self._slots[mat]

    def primitives(self) -> List[PrimitiveData]:
        return [self._slots[k] for k in sorted(self._slots)]

    def triangle_count(self) -> int:
        return sum(len(p.indices) // 3 for p in self._slots.values())

    def bounds(self) -> Tuple[Vec3, Vec3]:
        pts = [v for p in self._slots.values() for v in p.positions]
        if not pts:
            return ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
        return (
            (min(v[0] for v in pts), min(v[1] for v in pts), min(v[2] for v in pts)),
            (max(v[0] for v in pts), max(v[1] for v in pts), max(v[2] for v in pts)),
        )

    def add_oriented_box(
        self,
        center: Vec3,
        ux: Vec3,
        uy: Vec3,
        uz: Vec3,
        hx: float,
        hy: float,
        hz: float,
        mat: str,
    ) -> None:
        """Add an oriented box from orthonormal basis (ux, uy, uz) and half-extents (hx, hy, hz)."""
        s = self.slot(mat)
        dx, dy, dz = _scale(ux, hx), _scale(uy, hy), _scale(uz, hz)

        def pt(sx: float, sy: float, sz: float) -> Vec3:
            return (
                center[0] + sx * dx[0] + sy * dy[0] + sz * dz[0],
                center[1] + sx * dx[1] + sy * dy[1] + sz * dz[1],
                center[2] + sx * dx[2] + sy * dy[2] + sz * dz[2],
            )

        # Six faces; winding is CCW when viewed from outside in right-handed space,
        # and glb.build_glb_bytes flips winding for the RH<->LH transform.
        # In UE (+X, +Y, +Z) with ue_to_gltf(x,y,z)=(x,z,-y), outward normal n matches RH (p1-p0)x(p2-p0).
        faces = [
            (pt(1, -1, -1), pt(1, 1, -1), pt(1, 1, 1), pt(1, -1, 1), ux),
            (pt(-1, 1, -1), pt(-1, -1, -1), pt(-1, -1, 1), pt(-1, 1, 1), _scale(ux, -1)),
            (pt(1, 1, -1), pt(-1, 1, -1), pt(-1, 1, 1), pt(1, 1, 1), uy),
            (pt(-1, -1, -1), pt(1, -1, -1), pt(1, -1, 1), pt(-1, -1, 1), _scale(uy, -1)),
            (pt(-1, -1, 1), pt(1, -1, 1), pt(1, 1, 1), pt(-1, 1, 1), uz),
            (pt(-1, 1, -1), pt(1, 1, -1), pt(1, -1, -1), pt(-1, -1, -1), _scale(uz, -1)),
        ]
        for p0, p1, p2, p3, n in faces:
            s.add_quad(p0, p1, p2, p3, n)

    def add_box(
        self,
        center: Vec3,
        size: Vec3,
        mat: str,
        yaw_deg: float = 0.0,
    ) -> None:
        rad = math.radians(yaw_deg)
        c, sn = math.cos(rad), math.sin(rad)
        ux = (c, sn, 0.0)
        uy = (-sn, c, 0.0)
        uz = (0.0, 0.0, 1.0)
        self.add_oriented_box(center, ux, uy, uz, size[0] * 0.5, size[1] * 0.5, size[2] * 0.5, mat)

    def add_box_minmax(self, pmin: Vec3, pmax: Vec3, mat: str) -> None:
        center = ((pmin[0] + pmax[0]) * 0.5, (pmin[1] + pmax[1]) * 0.5, (pmin[2] + pmax[2]) * 0.5)
        size = (pmax[0] - pmin[0], pmax[1] - pmin[1], pmax[2] - pmin[2])
        self.add_box(center, size, mat)

    def add_beam(self, p0: Vec3, p1: Vec3, width: float, depth: float, mat: str) -> None:
        """Add a rectangular structural beam connecting p0 and p1."""
        d = _sub(p1, p0)
        length = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
        if length < 1e-6:
            return
        ux = _scale(d, 1.0 / length)
        ref = (0.0, 0.0, 1.0) if abs(ux[2]) < 0.95 else (1.0, 0.0, 0.0)
        uy = _norm(_cross(ref, ux))
        uz = _norm(_cross(ux, uy))
        center = ((p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5, (p0[2] + p1[2]) * 0.5)
        self.add_oriented_box(center, ux, uy, uz, length * 0.5, width * 0.5, depth * 0.5, mat)

    def add_tube(self, p0: Vec3, p1: Vec3, radius: float, mat: str, segments: int = 10) -> None:
        """Add a capped cylinder/tube connecting p0 and p1."""
        d = _sub(p1, p0)
        length = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
        if length < 1e-6:
            return
        axis = _scale(d, 1.0 / length)
        ref = (0.0, 0.0, 1.0) if abs(axis[2]) < 0.95 else (1.0, 0.0, 0.0)
        u = _norm(_cross(ref, axis))
        v = _norm(_cross(axis, u))
        s = self.slot(mat)

        ring0: List[Vec3] = []
        ring1: List[Vec3] = []
        nrms: List[Vec3] = []
        for i in range(segments):
            ang = 2.0 * math.pi * i / segments
            ca, sa = math.cos(ang), math.sin(ang)
            n = _add(_scale(u, ca), _scale(v, sa))
            off = _scale(n, radius)
            ring0.append(_add(p0, off))
            ring1.append(_add(p1, off))
            nrms.append(n)

        neg_axis = _scale(axis, -1.0)
        for i in range(segments):
            j = (i + 1) % segments
            n_mid = _norm(_add(nrms[i], nrms[j]))
            s.add_quad(ring0[i], ring0[j], ring1[j], ring1[i], n_mid)
            s.add_triangle(p0, ring0[j], ring0[i], neg_axis)
            s.add_triangle(p1, ring1[i], ring1[j], axis)

    def add_ring(
        self,
        center_z0: Vec3,
        inner_r: float,
        outer_r: float,
        height: float,
        mat: str,
        segments: int = 24,
    ) -> None:
        """Add an annular ring (e.g. OLM deck ring) with base at center_z0.z."""
        cx, cy, z0 = center_z0
        z1 = z0 + height
        s = self.slot(mat)
        for i in range(segments):
            a0 = 2.0 * math.pi * i / segments
            a1 = 2.0 * math.pi * (i + 1) / segments
            c0, s0 = math.cos(a0), math.sin(a0)
            c1, s1 = math.cos(a1), math.sin(a1)
            am = 0.5 * (a0 + a1)
            no = (math.cos(am), math.sin(am), 0.0)
            ni = (-no[0], -no[1], 0.0)

            o00 = (cx + outer_r * c0, cy + outer_r * s0, z0)
            o10 = (cx + outer_r * c1, cy + outer_r * s1, z0)
            o11 = (cx + outer_r * c1, cy + outer_r * s1, z1)
            o01 = (cx + outer_r * c0, cy + outer_r * s0, z1)

            i00 = (cx + inner_r * c0, cy + inner_r * s0, z0)
            i10 = (cx + inner_r * c1, cy + inner_r * s1, z0)
            i11 = (cx + inner_r * c1, cy + inner_r * s1, z1)
            i01 = (cx + inner_r * c0, cy + inner_r * s0, z1)

            s.add_quad(o00, o10, o11, o01, no)
            s.add_quad(i10, i00, i01, i11, ni)
            s.add_quad(i01, o01, o11, i11, (0.0, 0.0, 1.0))
            s.add_quad(o00, i00, i10, o10, (0.0, 0.0, -1.0))

    def add_capsule(
        self,
        p0: Vec3,
        p1: Vec3,
        radius: float,
        mat: str,
        segments: int = 16,
        dome_rings: int = 3,
        dome_ratio: float = 0.55,
    ) -> None:
        """Add a cylindrical pressure vessel from p0 to p1 with ellipsoidal dome heads.

        Total tip-to-tip length equals |p1 - p0|, and outer diameter equals 2 * radius.
        """
        dv = _sub(p1, p0)
        length = math.sqrt(dv[0] * dv[0] + dv[1] * dv[1] + dv[2] * dv[2])
        if length < 1e-6 or radius < 1e-6:
            return
        axis = _scale(dv, 1.0 / length)
        dome_len = min(radius * dome_ratio, length * 0.45)
        ref = (0.0, 0.0, 1.0) if abs(axis[2]) < 0.9 else (1.0, 0.0, 0.0)
        u = _norm(_cross(ref, axis))
        v = _cross(axis, u)
        s = self.slot(mat)

        stations: List[Tuple[float, float, float]] = []
        for k in range(dome_rings + 1):
            phi = (math.pi * 0.5) * (k / dome_rings)
            t = dome_len * (1.0 - math.cos(phi))
            r = radius * math.sin(phi)
            nz = -math.cos(phi) / max(dome_ratio, 1e-3)
            stations.append((t, r, nz))
        for k in range(dome_rings + 1):
            phi = (math.pi * 0.5) * (1.0 - k / dome_rings)
            t = length - dome_len * (1.0 - math.cos(phi))
            r = radius * math.sin(phi)
            nz = math.cos(phi) / max(dome_ratio, 1e-3)
            stations.append((t, r, nz))

        def ring_pts(t: float, r: float, nz: float) -> Tuple[List[Vec3], List[Vec3]]:
            c = _add(p0, _scale(axis, t))
            pts: List[Vec3] = []
            nrms: List[Vec3] = []
            for i in range(segments):
                ang = 2.0 * math.pi * i / segments
                ca, sa = math.cos(ang), math.sin(ang)
                rad_dir = _add(_scale(u, ca), _scale(v, sa))
                pts.append(_add(c, _scale(rad_dir, r)))
                nrms.append(_norm(_add(rad_dir, _scale(axis, nz))) if r > 1e-6 else (_scale(axis, 1.0 if nz >= 0 else -1.0)))
            return pts, nrms

        rings = [ring_pts(t, r, nz) for (t, r, nz) in stations]
        for st in range(len(rings) - 1):
            pts0, n0 = rings[st]
            pts1, n1 = rings[st + 1]
            r0 = stations[st][1]
            r1 = stations[st + 1][1]
            for i in range(segments):
                j = (i + 1) % segments
                if r0 < 1e-6 and r1 >= 1e-6:
                    n_mid = _norm(_add(n1[i], n1[j]))
                    s.add_triangle(pts0[0], pts1[j], pts1[i], n_mid)
                elif r1 < 1e-6 and r0 >= 1e-6:
                    n_mid = _norm(_add(n0[i], n0[j]))
                    s.add_triangle(pts0[i], pts0[j], pts1[0], n_mid)
                else:
                    n_mid = _norm(_add(_add(n0[i], n0[j]), _add(n1[i], n1[j])))
                    s.add_quad(pts0[i], pts0[j], pts1[j], pts1[i], n_mid)

    def add_open_band(
        self,
        p0: Vec3,
        p1: Vec3,
        radius: float,
        mat: str,
        segments: int = 16,
    ) -> None:
        """Add an open cylindrical sleeve/band from p0 to p1 without interior end-cap disks."""
        dv = _sub(p1, p0)
        length = math.sqrt(dv[0] * dv[0] + dv[1] * dv[1] + dv[2] * dv[2])
        if length < 1e-6 or radius < 1e-6:
            return
        axis = _scale(dv, 1.0 / length)
        ref = (0.0, 0.0, 1.0) if abs(axis[2]) < 0.9 else (1.0, 0.0, 0.0)
        u = _norm(_cross(ref, axis))
        v = _cross(axis, u)
        s = self.slot(mat)
        ring0, ring1, nrms = [], [], []
        for i in range(segments):
            ang = 2.0 * math.pi * i / segments
            ca, sa = math.cos(ang), math.sin(ang)
            n = _add(_scale(u, ca), _scale(v, sa))
            off = _scale(n, radius)
            ring0.append(_add(p0, off))
            ring1.append(_add(p1, off))
            nrms.append(n)
        for i in range(segments):
            j = (i + 1) % segments
            n_mid = _norm(_add(nrms[i], nrms[j]))
            s.add_quad(ring0[i], ring0[j], ring1[j], ring1[i], n_mid)

    def add_polygon_prism(
        self,
        poly_xy: Sequence[Tuple[float, float]],
        z0: float,
        z1: float,
        mat_wall: str,
        mat_roof: str | None = None,
    ) -> None:
        """Extrude a simple (possibly concave) 2D XY polygon from z0 to z1 with outward normals."""
        pts = [(float(x), float(y)) for x, y in poly_xy]
        if len(pts) < 3 or z1 <= z0:
            return
        # Ensure CCW order in (X, Y) so signed area > 0
        area2 = 0.0
        n = len(pts)
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            area2 += x0 * y1 - x1 * y0
        if area2 < 0.0:
            pts.reverse()

        sw = self.slot(mat_wall)
        sr = self.slot(mat_roof or mat_wall)
        # Side walls
        for i in range(n):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % n]
            dx, dy = bx - ax, by - ay
            elen = math.hypot(dx, dy)
            if elen < 1e-6:
                continue
            nrm = (dy / elen, -dx / elen, 0.0)
            sw.add_quad((ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1), nrm)

        # Ear-clipping triangulation for top and bottom caps
        def _cross2(o, a, b):
            return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

        def _in_tri(p, a, b, c):
            c1 = _cross2(a, b, p)
            c2 = _cross2(b, c, p)
            c3 = _cross2(c, a, p)
            return c1 >= -1e-9 and c2 >= -1e-9 and c3 >= -1e-9

        idx = list(range(n))
        tris: List[Tuple[int, int, int]] = []
        guard = 0
        while len(idx) > 3 and guard < n * n + 10:
            guard += 1
            clipped = False
            m = len(idx)
            for k in range(m):
                i_prev = idx[(k - 1) % m]
                i_curr = idx[k]
                i_next = idx[(k + 1) % m]
                a, b, c = pts[i_prev], pts[i_curr], pts[i_next]
                if _cross2(a, b, c) <= 1e-9:
                    continue
                if any(_in_tri(pts[j], a, b, c) for j in idx if j not in (i_prev, i_curr, i_next)):
                    continue
                tris.append((i_prev, i_curr, i_next))
                idx.pop(k)
                clipped = True
                break
            if not clipped:
                # Fallback fan if degenerate collinear vertices remain
                for k in range(1, len(idx) - 1):
                    tris.append((idx[0], idx[k], idx[k + 1]))
                break
        if len(idx) == 3:
            tris.append((idx[0], idx[1], idx[2]))

        for i0, i1, i2 in tris:
            p0, p1, p2 = pts[i0], pts[i1], pts[i2]
            sr.add_triangle((p0[0], p0[1], z1), (p1[0], p1[1], z1), (p2[0], p2[1], z1), (0.0, 0.0, 1.0))
            sw.add_triangle((p0[0], p0[1], z0), (p2[0], p2[1], z0), (p1[0], p1[1], z0), (0.0, 0.0, -1.0))
