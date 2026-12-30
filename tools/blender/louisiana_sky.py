"""The sky over Starbase Louisiana for the Flight 92 film: a low golden sun behind broken grey cumulus, haze, and shafts of
light over the Gulf, after SpaceX's Starbase Louisiana video (Aug 25, 2026).

The clouds are marched once here, outside Blender, into two pictures that the film's shaders read: the whole sky, and the
clouds' shadow on the ground. Cloud volumes in the film itself would cost minutes a frame.

    python3 tools/blender/louisiana_sky.py OUT_DIR [--width 12288]          # needs numpy and numba; about 5 minutes

Every number here is a film assumption judged against that video.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

SUN = (9.0, 32.0)              # elevation, azimuth from east toward inland: a summer morning, ahead when looking along the pads
BASE, TOP = 1150.0, 2300.0     # m, the cloud deck
SPAN = 90000.0                 # m, width of the shadow picture, centred on the origin
UP_MAX = 90.0                  # degrees at the top of the sky picture; rows are spaced as the square of their share


def row_elevation(v):
    """Elevation in degrees at share v (0 bottom, 1 top) of the sky picture: finest at the horizon."""
    return UP_MAX * v * v


def sun_dir():
    el, az = map(math.radians, SUN)
    return math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)


def bake(out: Path, width: int) -> None:
    import numpy as np
    from numba import njit, prange
    rnd = np.random.default_rng(92)
    N = 64
    tile = rnd.random((N, N, N)).astype(np.float32)
    S = np.array(sun_dir())
    grain = rnd.random((251, 257)).astype(np.float32)

    @njit(fastmath=True, cache=False)
    def vn(x, y, z):
        xi, yi, zi = math.floor(x), math.floor(y), math.floor(z)
        fx, fy, fz = x - xi, y - yi, z - zi
        fx, fy, fz = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy), fz * fz * (3 - 2 * fz)
        a, b, c = int(xi) & 63, int(yi) & 63, int(zi) & 63
        a1, b1, c1 = (a + 1) & 63, (b + 1) & 63, (c + 1) & 63
        t = tile
        return ((t[a, b, c] * (1 - fx) + t[a1, b, c] * fx) * (1 - fy) + (t[a, b1, c] * (1 - fx) + t[a1, b1, c] * fx) * fy) * (1 - fz) \
            + ((t[a, b, c1] * (1 - fx) + t[a1, b, c1] * fx) * (1 - fy) + (t[a, b1, c1] * (1 - fx) + t[a1, b1, c1] * fx) * fy) * fz

    @njit(fastmath=True, cache=False)
    def dens(x, y, z, fine):
        h = (z - BASE) / (TOP - BASE)
        if h <= 0.0 or h >= 1.0:
            return 0.0
        # Streets of cloud, with clear lanes: a broad pattern sets how high each patch may grow.
        big = 0.40 * vn(x / 5200.0 + 7.3, y / 4100.0 + 1.7, 0.5) + 0.35 * vn(x / 1500.0 + 3.1, y / 1300.0 + 9.2, 4.5) \
            + 0.25 * vn(x / 620.0 + 23.1, y / 560.0 + 19.2, 8.5)
        room = (big - 0.50) * 4.6
        if room <= 0.0:
            return 0.0
        room = min(room, 1.0)
        lump, amp, f, tot = 0.0, 0.5, 1.0 / 430.0, 0.0
        for k in range(5 if fine else 2):
            n = vn(x * f + 11.0 * k, y * f + 5.0 * k, z * f * 1.15 + 3.0 * k)
            lump += amp * (1.0 - abs(2.0 * n - 1.0))
            tot += amp
            amp *= 0.55
            f *= 2.13
        lump /= tot
        shape = min(1.0, h / 0.16) * (1.0 - h / max(room, 0.05))        # nearly flat below, domed above
        d = shape * 1.25 + (lump - 0.66) * 2.1
        return max(0.0, min(1.0, d * 3.2))

    SIG = 0.020

    @njit(fastmath=True, cache=False)
    def to_sun(x, y, z):
        s, step, tau = 40.0, 70.0, 0.0
        for _ in range(7):
            tau += dens(x + S[0] * s, y + S[1] * s, z + S[2] * s, False) * step
            s += step
            step *= 1.6
        return tau * SIG

    M = 3000

    @njit(parallel=True, fastmath=True, cache=False)
    def shadow():
        out = np.zeros((M, M), np.float32)
        for j in prange(M):
            for i in range(M):
                x, y = ((i + 0.5) / M - 0.5) * SPAN, ((j + 0.5) / M - 0.5) * SPAN
                tau, n = 0.0, 40
                ds = (TOP - BASE) / S[2] / n
                for k in range(n):
                    s = (BASE + (k + 0.5) * (TOP - BASE) / n) / S[2]
                    tau += dens(x + S[0] * s, y + S[1] * s, S[2] * s, False) * ds
                out[j, i] = math.exp(-min(30.0, tau * SIG * 0.5))
        return out

    shade = shadow()

    @njit(fastmath=True, cache=False)
    def lit(x, y, z):
        s = z / S[2]                                      # the ground point in the same shaft of light
        u, v = ((x - S[0] * s) / SPAN + 0.5) * M, ((y - S[1] * s) / SPAN + 0.5) * M
        if u < 0 or v < 0 or u >= M or v >= M:
            return 0.55
        return shade[int(v), int(u)]

    height = width // 6

    @njit(parallel=True, fastmath=True, cache=False)
    def sky():
        out = np.zeros((height, width, 3), np.float32)
        for j in prange(height):
            v = (j + 0.5) / height
            el = math.radians(UP_MAX * v * v)
            ce, se = math.cos(el), max(math.sin(el), 1e-4)
            for i in range(width):
                az = 2 * math.pi * (i + 0.5) / width - math.pi
                dx, dy = ce * math.cos(az), ce * math.sin(az)
                cs = dx * S[0] + dy * S[1] + se * S[2]
                near = math.exp((cs - 1.0) / 0.22)                        # toward the sun
                disc = math.exp((cs - 1.0) / 0.006)
                low = math.exp(-se / 0.13)
                hug = math.exp(-se / 0.035)
                r = 0.190 + 0.40 * low + 0.30 * hug + near * (0.30 + 0.34 * low) + 1.6 * disc
                g = 0.180 + 0.22 * low + 0.15 * hug + near * (0.19 + 0.20 * low) + 1.1 * disc
                b = 0.225 + 0.07 * low + 0.01 * hug + near * (0.10 + 0.07 * low) + 0.6 * disc
                # What the haze scatters toward us, shaft by shaft.
                reach = min(BASE / se, 32000.0)
                acc, wt = 0.0, 0.0
                jit = grain[j % 251, i % 257]
                for k in range(28):
                    s = reach * (k + jit) / 28
                    w = math.exp(-s / 14000.0) * math.exp(-s * se / 1300.0)
                    acc += w * lit(dx * s, dy * s, se * s)
                    wt += w
                shaft = acc / wt - 0.55
                k = shaft * (0.10 + 0.55 * near) * (1.0 - math.exp(-reach / 9000.0))
                r, g, b = r + 0.95 * k, g + 0.66 * k, b + 0.38 * k
                # The clouds.
                d0, d1 = BASE / se, min(TOP / se, BASE / se + 16000.0)
                if d0 < 95000.0:
                    fine = 16.0 + 0.0022 * d0                 # short steps inside a cloud, long ones between clouds
                    s, ds = d0 + jit * fine, fine
                    T, cr, cg, cb, first = 1.0, 0.0, 0.0, 0.0, 0.0
                    while s < d1:
                        x, y, z = dx * s, dy * s, se * s
                        a = dens(x, y, z, True)
                        ds = fine if a > 0.0 else 2.5 * fine
                        s += ds
                        if a > 0.004:
                            al = 1.0 - math.exp(-a * SIG * ds)
                            tau = to_sun(x, y, z)
                            light = 0.75 * math.exp(-tau) + 0.25 * math.exp(-0.25 * tau)
                            light *= 0.55 + 2.0 * math.exp((cs - 1.0) / 0.10) + 0.55 * (1.0 - math.exp(-a * 3.0))
                            h = (z - BASE) / (TOP - BASE)
                            am = 0.55 + 0.75 * h
                            if first == 0.0:
                                first = s
                            cr += T * al * (1.05 * light + 0.092 * am)
                            cg += T * al * (0.72 * light + 0.084 * am)
                            cb += T * al * (0.47 * light + 0.095 * am)
                            T *= 1.0 - al
                            if T < 0.01:
                                break
                    air = math.exp(-first / 62000.0) if first > 0 else 1.0
                    fade = max(0.0, min(1.0, (95000.0 - d0) / 45000.0))
                    cov = (1.0 - T) * fade
                    if cov > 0.0:
                        cr, cg, cb = cr / (1.0 - T), cg / (1.0 - T), cb / (1.0 - T)
                        r += cov * air * (cr - r)
                        g += cov * air * (cg - g)
                        b += cov * air * (cb - b)
                out[j, i, 0], out[j, i, 1], out[j, i, 2] = r, g, b
        return out

    img = sky()
    out.mkdir(parents=True, exist_ok=True)
    from PIL import Image
    # Stored as the square root of the light over 4, in ordinary 8-bit pictures; dithered, so slow gradients don't band.
    e = np.sqrt(np.clip(img / 4.0, 0, 1)) * 255 + rnd.random(img.shape) - 0.5
    Image.fromarray(np.clip(e + 0.5, 0, 255).astype(np.uint8)[::-1]).save(out / "louisiana_sky.jpg", quality=93, subsampling=0)
    s = Image.fromarray((shade * 255).astype(np.uint8)[::-1]).resize((2048, 2048), Image.LANCZOS)
    s.save(out / "louisiana_shadow.jpg", quality=90)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--width", type=int, default=12288)
    a = ap.parse_args()
    bake(a.out, a.width)
