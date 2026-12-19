#!/usr/bin/env python3
r"""Build Unreal Engine Landscape inputs from free government elevation and imagery.

Earth sites (USGS 3DEP elevation + USGS NAIP Plus / USDA NAIP imagery), the Moon (NASA GSFC PGDA
LOLA 5 m DEM) and Mars (USGS Mars 2020 TRN HiRISE DTM mosaic, or MOLA 463 m fallback).

For every tile it writes, under --out/<id>/:
  heightmap.png   16-bit grayscale, a valid UE landscape size (e.g. 2017 x 2017)
  heightmap.r16   same data, raw little-endian uint16 (UE "RAW" import)
  color.jpg       colour texture covering the same footprint
  preview.jpg     small hillshade preview for a quick look
  landscape.json  the numbers to type into Unreal's Landscape import (XY scale, Z scale, location Z),
                  elevation range, CRS, sources and licences

Large rasters are cached in --cache and are never meant to be committed.

Usage (Windows or Linux):
  python -m venv .venv && .venv\Scripts\activate   (Linux: . .venv/bin/activate)
  pip install -r tools/terrain/requirements.txt
  python tools/terrain/build_terrain.py --tiles all
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
UE_LANDSCAPE_SIZES = (127, 253, 505, 1009, 2017, 4033, 8129)

THREEDEP = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage"
NAIP_PLUS = "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer/exportImage"
NAIP_USDA = "https://gis.apfo.usda.gov/arcgis/rest/services/NAIP/USDA_CONUS_PRIME/ImageServer/exportImage"
MARS_RADIUS_M = 3396190.0  # IAU Mars sphere used by the USGS equirectangular mosaics (MOLA 463 m pixel = 2*pi*R/46080)
MOLA_LOCAL = REPO.parent / "grounding" / "assets" / "mars" / "Mars_MGS_MOLA_DEM_mosaic_global_463m.tif"
VIKING_LOCAL = REPO.parent / "grounding" / "assets" / "mars" / "mars_viking_mdim21_clrmosaic_1km.jpg"
MOLA_URL = "https://planetarymaps.usgs.gov/mosaic/Mars_MGS_MOLA_DEM_mosaic_global_463m.tif"

SOURCES = {
    "3dep": {
        "name": "USGS 3D Elevation Program (3DEP) Bare Earth DEM, dynamic ImageServer (best available: 1 m lidar where flown, else 1/3 arc-second)",
        "url": "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
        "license": "Public domain (US Government work). USGS asks for credit.",
        "credit": "U.S. Geological Survey, 3D Elevation Program",
        "commercial_ok": True,
    },
    "naip_plus": {
        "name": "USGS The National Map NAIP Plus orthoimagery (NAIP + high-resolution orthoimagery)",
        "url": "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer",
        "license": "Public domain (US Government; NAIP is USDA FSA imagery). Check HRO tiles in the service metadata.",
        "credit": "USGS The National Map; USDA Farm Service Agency NAIP",
        "commercial_ok": True,
    },
    "naip_usda": {
        "name": "USDA FPAC-BC APFO NAIP CONUS ImageServer",
        "url": "https://gis.apfo.usda.gov/arcgis/rest/services/NAIP/USDA_CONUS_PRIME/ImageServer",
        "license": "Public domain (US Government).",
        "credit": "USDA Farm Service Agency, NAIP",
        "commercial_ok": True,
    },
    "noaa_cusp": {
        "name": "NOAA National Geodetic Survey Continuously Updated Shoreline Product (CUSP)",
        "url": "https://shoreline.noaa.gov/cusp.html",
        "license": "Public domain (US Government work).",
        "credit": "NOAA National Geodetic Survey (NGS), CUSP",
        "commercial_ok": True,
    },
    "osm": {
        "name": "OpenStreetMap roads, building footprints, pads, and towers",
        "url": "https://www.openstreetmap.org/copyright",
        "license": "Open Database License (ODbL 1.0). Attribution required.",
        "credit": "© OpenStreetMap contributors (ODbL)",
        "commercial_ok": True,
    },
    "lola_pgda": {
        "name": "NASA GSFC PGDA High-Resolution LOLA Topography for Lunar South Pole Sites (5 m/pix)",
        "url": "https://pgda.gsfc.nasa.gov/products/78",
        "license": "NASA data; generally not subject to US copyright. Acknowledge NASA. Cite Barker et al. (2021), doi:10.1016/j.pss.2020.105119.",
        "credit": "NASA GSFC / LRO LOLA team (Barker et al. 2021)",
        "commercial_ok": True,
    },
    "hirise_trn": {
        "name": "USGS Mars 2020 Terrain Relative Navigation HiRISE DTM Mosaic (1 m)",
        "url": "https://doi.org/10.5066/P9REJ9JN",
        "license": "CC0 1.0 (USGS data release)",
        "credit": "USGS Astrogeology Science Center (Fergason et al. 2020); HiRISE: NASA/JPL/University of Arizona",
        "commercial_ok": True,
    },
    "mola": {
        "name": "USGS Astropedia Mars MGS MOLA DEM 463 m",
        "url": "https://astrogeology.usgs.gov/search/map/mars_mgs_mola_dem_463m",
        "license": "CC0 (public domain)",
        "credit": "USGS Astrogeology Science Center / NASA (MOLA Science Team)",
        "commercial_ok": True,
    },
    "viking": {
        "name": "USGS Astropedia Mars Viking Colorized Global Mosaic (MDIM 2.1), 1 km/pix",
        "url": "https://astrogeology.usgs.gov/search/map/mars_viking_colorized_global_mosaic_232m",
        "license": "Public domain",
        "credit": "USGS Astrogeology Science Center / NASA",
        "commercial_ok": True,
    },
}


# ----------------------------------------------------------------------------- pure helpers (unit-tested)

def check_ue_size(n: int) -> int:
    if n not in UE_LANDSCAPE_SIZES:
        raise ValueError(f"{n} is not a valid UE landscape size; use one of {UE_LANDSCAPE_SIZES}")
    return n


def fill_nodata(elev: np.ndarray) -> tuple[np.ndarray, float]:
    """Replace NaN / huge negative nodata with the median of valid samples. Returns (array, fraction filled)."""
    a = elev.astype(np.float64, copy=True)
    bad = ~np.isfinite(a) | (a < -1e20)
    frac = float(bad.mean())
    if frac >= 1.0:
        raise ValueError("tile has no valid elevation samples")
    if frac > 0:
        a[bad] = float(np.median(a[~bad]))
    return a, frac


def to_heightmap(elev_m: np.ndarray, ref_elev_m: float, pixel_m: float, min_range_m: float = 2.0) -> tuple[np.ndarray, dict]:
    """Map elevations (metres) onto UE's 16-bit landscape range.

    UE: height_cm = (value - 32768) / 128 * ZScale. Full 0..65535 spans 512 * ZScale cm, so
    ZScale = range_m * 100 / 512 and the landscape actor's Z = (mid - ref) * 100 cm puts the
    reference point (the pad) at world Z = 0.
    """
    a, filled = fill_nodata(elev_m)
    lo, hi = float(a.min()), float(a.max())
    if hi - lo < min_range_m:  # flat coastal tiles: keep some headroom so Z scale is not degenerate
        mid = (hi + lo) / 2
        lo, hi = mid - min_range_m / 2, mid + min_range_m / 2
    u16 = np.clip(np.rint((a - lo) / (hi - lo) * 65535.0), 0, 65535).astype(np.uint16)
    z_scale = (hi - lo) * 100.0 / 512.0
    meta = {
        "elev_min_m": round(float(a.min()), 3),
        "elev_max_m": round(float(a.max()), 3),
        "mapped_range_m": [round(lo, 3), round(hi, 3)],
        "ref_elev_m": round(float(ref_elev_m), 3),
        "nodata_filled_fraction": round(filled, 6),
        "ue_import": {
            "scale_x_cm": round(pixel_m * 100.0, 4),
            "scale_y_cm": round(pixel_m * 100.0, 4),
            "scale_z_percent": round(z_scale, 6),
            "location_z_cm": round(((lo + hi) / 2 - ref_elev_m) * 100.0, 2),
            "footprint_m": round((a.shape[1] - 1) * pixel_m, 2),
        },
    }
    return u16, meta


def decode_height(u16: np.ndarray, meta: dict) -> np.ndarray:
    """Inverse of to_heightmap, relative to the reference point (metres). Used by tests and sanity checks."""
    z = meta["ue_import"]["scale_z_percent"]
    loc = meta["ue_import"]["location_z_cm"]
    return ((u16.astype(np.float64) - 32768.0) / 128.0 * z + loc) / 100.0


def hillshade(elev: np.ndarray, pixel_m: float, azimuth_deg: float = 315.0, altitude_deg: float = 35.0) -> np.ndarray:
    gy, gx = np.gradient(elev.astype(np.float64), pixel_m)
    slope = np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    az = math.radians(azimuth_deg)
    alt = math.radians(altitude_deg)
    shade = np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)
    return np.clip(shade, 0, 1)


def utm_epsg(lat: float, lon: float) -> int:
    zone = int((lon + 180) // 6) + 1
    return (32600 if lat >= 0 else 32700) + zone


def write_outputs(out_dir: Path, tile: dict, u16: np.ndarray, meta: dict, color: Image.Image, shade: np.ndarray, extra: dict) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    Image.fromarray(u16).save(out_dir / "heightmap.png")  # uint16 -> 16-bit grayscale PNG
    u16.astype("<u2").tofile(out_dir / "heightmap.r16")
    color.convert("RGB").save(out_dir / "color.jpg", quality=90)
    prev = Image.fromarray((shade * 255).astype(np.uint8)).resize((512, 512))
    prev.save(out_dir / "preview.jpg", quality=85)
    info = {"id": tile["id"], "name": tile["name"], "size_px": int(u16.shape[0]), **meta, **extra,
            "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    (out_dir / "landscape.json").write_text(json.dumps(info, indent=2) + "\n")
    return info


# ----------------------------------------------------------------------------- network / IO

def _get(url: str, params: dict, timeout: int = 300) -> bytes:
    import requests
    for attempt in range(4):
        try:
            r = requests.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            if r.headers.get("content-type", "").startswith(("application/json", "text/")):
                raise RuntimeError(f"server returned an error: {r.text[:300]}")
            return r.content
        except Exception as exc:  # noqa: BLE001
            if attempt == 3:
                raise
            print(f"  retry {attempt + 1} after: {exc}")
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def download(url: str, dest: Path) -> Path:
    import requests
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"  downloading {url}")
    with requests.get(url, stream=True, timeout=600) as r:
        r.raise_for_status()
        tmp = dest.with_suffix(dest.suffix + ".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        tmp.replace(dest)
    return dest


def geotiff_grid(path: Path):
    """Return (memmapped array, x0, y0, pixel_x, pixel_y, nodata) from an uncompressed GeoTIFF."""
    import tifffile
    with tifffile.TiffFile(path) as tf:
        page = tf.pages[0]
        scale = page.tags["ModelPixelScaleTag"].value
        tie = page.tags["ModelTiepointTag"].value
        nod = page.tags.get("GDAL_NODATA")
        nodata = float(nod.value) if nod is not None and nod.value.strip().lower() != "nan" else None
    arr = tifffile.memmap(path, mode="r")
    return arr, float(tie[3]), float(tie[4]), float(scale[0]), float(scale[1]), nodata


def condition_shoreline_dem(
    elev: np.ndarray,
    x0: float,
    y1: float,
    res: float,
    epsg: int,
    cusp_geojson: Path,
    sea_elev_m: float | None = None,
    swash_m: float = 24.0,
    min_easting_m: float = 684850.0,
) -> tuple[np.ndarray, int]:
    """Hydro-condition the coastal surf/swash zone to the official NOAA NGS CUSP shoreline.

    USGS 3DEP hydro-flattens Gulf water at -1.01 m NAVD88, while dynamic Gulf beach sandbars
    can shift 10-25 m between lidar flight date and NOAA CUSP / NAIP ortho date. This pass
    only adjusts pixels in the swash zone (east of the NOAA CUSP line minus swash_m) so the
    sea_elev_m waterline matches NOAA CUSP within ~1-2 m while leaving all inland elevations
    (pads, towers, tank farm, roads, dunes, delta) 100% untouched raw 3DEP.
    """
    from pyproj import Transformer
    gj = json.loads(cusp_geojson.read_text(encoding="utf-8"))
    fwd = Transformer.from_crs(4326, epsg, always_xy=True)
    h, w = elev.shape
    row_cols: dict[int, list[float]] = {}
    for feat in gj.get("features", []):
        coords = feat.get("geometry", {}).get("coordinates", [])
        if len(coords) < 2:
            continue
        pts_px = []
        for lon, lat in coords:
            ux, uy = fwd.transform(lon, lat)
            # Restrict to open-ocean beach (east of launch pads)
            if ux < min_easting_m:
                continue
            c = (ux - x0) / res - 0.5
            r = (y1 - uy) / res - 0.5
            pts_px.append((r, c))
        for (r0, c0), (r1, c1) in zip(pts_px, pts_px[1:]):
            if max(r0, r1) < 0 or min(r0, r1) > h - 1:
                continue
            r_lo = max(0, int(math.floor(min(r0, r1))))
            r_hi = min(h - 1, int(math.ceil(max(r0, r1))))
            dr = r1 - r0
            for ri in range(r_lo, r_hi + 1):
                t = 0.0 if abs(dr) < 1e-6 else (ri - r0) / dr
                if -0.01 <= t <= 1.01:
                    ci = c0 + max(0.0, min(1.0, t)) * (c1 - c0)
                    if 0 <= ci <= w - 1:
                        row_cols.setdefault(ri, []).append(ci)
    if not row_cols:
        return elev, 0
    out = elev.copy()
    gulf_floor = float(np.nanmin(elev))
    if sea_elev_m is None:
        # Derive waterline threshold just above the 3DEP ocean hydro-flattened floor
        sea_elev_m = round(gulf_floor + 0.06, 3)
    swash_px = max(4.0, swash_m / res)
    conditioned_rows = 0
    for ri, cs in row_cols.items():
        c_shore = max(cs)  # easternmost (open-Gulf) beach shoreline on this row
        c_dry = max(0, int(math.floor(c_shore - swash_px)))
        c_wet = min(w - 1, int(math.ceil(c_shore + 2.0 / res)))
        z_dry = float(out[ri, c_dry])
        if not np.isfinite(z_dry):
            continue
        z_dry = max(z_dry, sea_elev_m + 0.25)
        for ci in range(c_dry, c_wet + 1):
            if ci <= c_shore:
                u = (ci - c_dry) / max(1e-6, c_shore - c_dry)
                out[ri, ci] = z_dry * (1.0 - u) + sea_elev_m * u
            else:
                u = (ci - c_shore) / max(1e-6, c_wet - c_shore)
                out[ri, ci] = sea_elev_m * (1.0 - u) + gulf_floor * u
        if c_wet + 1 < w:
            out[ri, c_wet + 1:] = np.minimum(out[ri, c_wet + 1:], gulf_floor)
        conditioned_rows += 1
    return out, conditioned_rows


def fetch_earth(tile: dict, cache: Path) -> tuple[np.ndarray, Image.Image, float, dict]:
    from pyproj import Transformer
    size = check_ue_size(tile["size_px"])
    res = float(tile["resolution_m"])
    lat, lon = tile["center"]["lat"], tile["center"]["lon"]
    epsg = utm_epsg(lat, lon)
    fwd = Transformer.from_crs(4326, epsg, always_xy=True)
    cx, cy = fwd.transform(lon, lat)
    half = (size - 1) * res / 2  # pixel centres on the footprint edges
    x0, y0, x1, y1 = cx - half - res / 2, cy - half - res / 2, cx + half + res / 2, cy + half + res / 2
    bbox = f"{x0},{y0},{x1},{y1}"

    dem_path = cache / f"{tile['id']}_3dep_{size}.npy"
    if not dem_path.exists():
        print(f"  3DEP {size}x{size} @ {res} m, EPSG:{epsg}")
        np.save(dem_path, fetch_dem_tiled(x0, y1, res, size, epsg))
    elev = np.load(dem_path).astype(np.float64)
    if elev.shape != (size, size):
        raise RuntimeError(f"3DEP returned {elev.shape}, expected {(size, size)}")
    elev[elev < -1000] = np.nan  # ArcGIS nodata

    rx, ry = fwd.transform(tile["ref"]["lon"], tile["ref"]["lat"])
    col = int(round((rx - x0) / res - 0.5))
    row = int(round((y1 - ry) / res - 0.5))
    ref_elev = float(np.nanmedian(elev[max(0, row - 5):row + 6, max(0, col - 5):col + 6]))

    sources = {"elevation": SOURCES["3dep"], "imagery": None, "vectors": SOURCES["osm"]}
    cusp_file = cache / f"{tile['id']}_noaa_cusp_shoreline.geojson"
    shoreline_conditioned_rows = 0
    if cusp_file.exists():
        min_e = 684850.0 if tile["id"] == "starbase" else (rx + 150.0)
        sea_z = -0.95 if tile["id"] == "starbase" else -0.50
        elev, shoreline_conditioned_rows = condition_shoreline_dem(
            elev, x0, y1, res, epsg, cusp_file, sea_elev_m=sea_z, min_easting_m=min_e
        )
        if shoreline_conditioned_rows > 0:
            sources["shoreline"] = SOURCES["noaa_cusp"]
            print(f"  NOAA CUSP shoreline conditioned on {shoreline_conditioned_rows} rows (min_easting={min_e:.1f})")

    color, img_src = fetch_imagery(tile["id"], bbox, epsg, size, cache)
    sources["imagery"] = SOURCES[img_src]
    extra = {"crs": f"EPSG:{epsg}", "bbox_utm": [round(v, 2) for v in (x0, y0, x1, y1)], "pixel_m": res,
             "ref": tile["ref"], "ref_pixel": [row, col],
             "shoreline_conditioned_rows": shoreline_conditioned_rows,
             "sources": sources}
    return elev, color, ref_elev, extra


def fetch_dem_tiled(x0: float, y1: float, res: float, size: int, epsg: int, tile_px: int = 2048) -> np.ndarray:
    """3DEP exportImage in tiles (the server rejects very large single requests) stitched on the exact pixel grid."""
    import tifffile
    out = np.full((size, size), np.nan, dtype=np.float32)
    n = math.ceil(size / tile_px)
    for j in range(n):
        for i in range(n):
            px0, py0 = i * tile_px, j * tile_px
            w, h = min(tile_px, size - px0), min(tile_px, size - py0)
            tb = f"{x0 + px0 * res},{y1 - (py0 + h) * res},{x0 + (px0 + w) * res},{y1 - py0 * res}"
            print(f"  3DEP tile {i},{j} ({w}x{h})")
            data = _get(THREEDEP, {"bbox": tb, "bboxSR": epsg, "imageSR": epsg, "size": f"{w},{h}", "format": "tiff",
                                   "pixelType": "F32", "interpolation": "RSP_BilinearInterpolation", "f": "image"})
            part = tifffile.imread(io.BytesIO(data))
            if part.shape != (h, w):
                raise RuntimeError(f"3DEP tile returned {part.shape}, expected {(h, w)}")
            out[py0:py0 + h, px0:px0 + w] = part
    return out


def fetch_imagery(tid: str, bbox: str, epsg: int, size: int, cache: Path) -> tuple[Image.Image, str]:
    path = cache / f"{tid}_naip_{size}.jpg"
    src_file = cache / f"{tid}_naip_{size}.src"
    if path.exists() and src_file.exists():
        return Image.open(path), src_file.read_text().strip()
    x0, y0, x1, y1 = (float(v) for v in bbox.split(","))
    last_err = None
    for key, url in (("naip_plus", NAIP_PLUS), ("naip_usda", NAIP_USDA)):
        try:
            tile_px = 2048
            n = math.ceil(size / tile_px)
            step = (x1 - x0) / size
            mosaic = Image.new("RGB", (size, size))
            for j in range(n):
                for i in range(n):
                    px0, py0 = i * tile_px, j * tile_px
                    w, h = min(tile_px, size - px0), min(tile_px, size - py0)
                    tb = f"{x0 + px0 * step},{y1 - (py0 + h) * step},{x0 + (px0 + w) * step},{y1 - py0 * step}"
                    print(f"  {key} imagery tile {i},{j} ({w}x{h})")
                    data = _get(url, {"bbox": tb, "bboxSR": epsg, "imageSR": epsg, "size": f"{w},{h}", "format": "jpg",
                                      "compressionQuality": 90, "bandIds": "0,1,2", "f": "image"})
                    mosaic.paste(Image.open(io.BytesIO(data)).convert("RGB").resize((w, h)), (px0, py0))
            mosaic.save(path, quality=92)
            src_file.write_text(key)
            return mosaic, key
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            print(f"  {key} failed: {exc}")
    raise RuntimeError(f"no imagery source worked: {last_err}")


def center_crop(arr, size: int, row_c: int | None = None, col_c: int | None = None) -> tuple[np.ndarray, int, int]:
    rows, cols = arr.shape[:2]
    rc = rows // 2 if row_c is None else row_c
    cc = cols // 2 if col_c is None else col_c
    r0, c0 = rc - size // 2, cc - size // 2
    if r0 < 0 or c0 < 0 or r0 + size > rows or c0 + size > cols:
        raise ValueError(f"crop {size} at ({rc},{cc}) falls outside raster {arr.shape}")
    return np.asarray(arr[r0:r0 + size, c0:c0 + size]), r0, c0


def tinted(shade: np.ndarray, rgb: tuple[int, int, int]) -> Image.Image:
    s = (0.25 + 0.75 * shade)[..., None]
    return Image.fromarray(np.clip(s * np.array(rgb, dtype=np.float64), 0, 255).astype(np.uint8))


def fetch_moon(tile: dict, cache: Path):
    size = check_ue_size(tile["size_px"])
    path = download(tile["dem_url"], cache / Path(tile["dem_url"]).name)
    arr, x0, y0, px, py, _ = geotiff_grid(path)
    crop, r0, c0 = center_crop(arr, size)
    elev, _ = fill_nodata(crop)
    ref = float(elev[size // 2, size // 2])
    shade = hillshade(elev, px)
    # LOLA is laser altimetry with no colour; the texture is a neutral grey hillshade (labelled as such).
    color = tinted(shade, (190, 188, 182))
    extra = {"crs": "Moon south polar stereographic (MOON_ME, DE421), metres", "pixel_m": px,
             "window_xy_m": [x0 + c0 * px, y0 - r0 * py], "ref": {"note": "tile centre"},
             "color_note": "Hillshade-derived grey; LOLA has no colour. Replace with an LROC NAC mosaic if you have one.",
             "sources": {"elevation": SOURCES["lola_pgda"]}}
    return elev, color, ref, px, extra


def fetch_mars(tile: dict, cache: Path, source: str):
    if source == "hirise":
        size = check_ue_size(tile["size_px"])
        path = download(tile["dem_url"], cache / "JEZ_hirise_trn_dtm_1m.tif")
        arr, x0, y0, px, py, nodata = geotiff_grid(path)
        # Centre of the valid data (the mosaic is a footprint inside a rectangular raster).
        sub = np.asarray(arr[::64, ::64]).astype(np.float64)
        valid = np.isfinite(sub) & (sub > -1e20)
        if nodata is not None:
            valid &= sub != nodata
        rr, cc = np.nonzero(valid)
        row_c, col_c = int(np.median(rr) * 64), int(np.median(cc) * 64)
        crop, r0, c0 = center_crop(arr, size, row_c, col_c)
        crop = crop.astype(np.float64)
        if nodata is not None:
            crop[crop == nodata] = np.nan
        elev, _ = fill_nodata(crop)
        cx_m, cy_m = x0 + (c0 + size / 2) * px, y0 - (r0 + size / 2) * py
        lon, lat = math.degrees(cx_m / MARS_RADIUS_M), math.degrees(cy_m / MARS_RADIUS_M)
        srcs = {"elevation": SOURCES["hirise_trn"]}
    else:
        size = check_ue_size(tile["fallback"]["size_px"])
        path = MOLA_LOCAL if MOLA_LOCAL.exists() else download(MOLA_URL, cache / MOLA_LOCAL.name)
        arr, x0, y0, px, py, nodata = geotiff_grid(path)
        lat, lon = tile["fallback"]["center"]["lat"], tile["fallback"]["center"]["lon"]
        col = int((math.radians(lon) * MARS_RADIUS_M - x0) / px)
        row = int((y0 - math.radians(lat) * MARS_RADIUS_M) / py)
        crop, r0, c0 = center_crop(arr, size, row, col)
        crop = crop.astype(np.float64)
        if nodata is not None:
            crop[crop == nodata] = np.nan
        elev, _ = fill_nodata(crop)
        srcs = {"elevation": SOURCES["mola"]}
    ref = float(elev[size // 2, size // 2])
    shade = hillshade(elev, px)
    color = mars_color(lat, lon, size, px, shade)
    if VIKING_LOCAL.exists():
        srcs["color"] = SOURCES["viking"]
    extra = {"crs": "Mars equirectangular (sphere R=3396190 m, lat_ts=0, lon_0=0), metres", "pixel_m": px,
             "center_latlon": [round(lat, 5), round(lon, 5)], "ref": {"note": "tile centre"},
             "color_note": "Viking MDIM 2.1 colour (1 km/pix, upsampled) multiplied by a hillshade of the DEM." if VIKING_LOCAL.exists() else "Hillshade tinted with a Mars colour (Viking mosaic not found).",
             "sources": srcs}
    return elev, color, ref, px, extra


def mars_color(lat: float, lon: float, size: int, px: float, shade: np.ndarray) -> Image.Image:
    if not VIKING_LOCAL.exists():
        return tinted(shade, (196, 132, 92))
    Image.MAX_IMAGE_PIXELS = None
    vik = Image.open(VIKING_LOCAL)
    w, h = vik.size
    km = size * px / 1000.0
    deg = km / (2 * math.pi * MARS_RADIUS_M / 1000.0) * 360.0
    cx, cy = (lon + 180) / 360 * w, (90 - lat) / 180 * h
    half_px = max(2.0, deg / 360 * w / 2)
    box = (int(cx - half_px), int(cy - half_px), int(math.ceil(cx + half_px)), int(math.ceil(cy + half_px)))
    base = np.asarray(vik.crop(box).resize((size, size), Image.BICUBIC).convert("RGB"), dtype=np.float64)
    s = (0.35 + 0.65 * shade)[..., None]
    return Image.fromarray(np.clip(base * s * 1.15, 0, 255).astype(np.uint8))


# ----------------------------------------------------------------------------- main

def build(tile: dict, out: Path, cache: Path, mars_source: str) -> dict:
    print(f"[{tile['id']}] {tile['name']}")
    if tile["kind"] == "earth":
        elev, color, ref, extra = fetch_earth(tile, cache)
        px = float(tile["resolution_m"])
        elev, _ = fill_nodata(elev)
    elif tile["kind"] == "moon":
        elev, color, ref, px, extra = fetch_moon(tile, cache)
    else:
        elev, color, ref, px, extra = fetch_mars(tile, cache, mars_source)
    u16, meta = to_heightmap(elev, ref, px)
    info = write_outputs(out / tile["id"], tile, u16, meta, color, hillshade(elev, px), extra)
    print(f"  -> {u16.shape[1]}x{u16.shape[0]}, elevation {meta['elev_min_m']}..{meta['elev_max_m']} m, "
          f"Z scale {meta['ue_import']['scale_z_percent']}, location Z {meta['ue_import']['location_z_cm']} cm")
    return info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tiles", default="all", help="comma-separated tile ids from terrain_sites.json, or 'all'")
    ap.add_argument("--out", type=Path, default=REPO / "unreal" / "TerrainData")
    ap.add_argument("--cache", type=Path, default=REPO / "unreal" / "TerrainCache")
    ap.add_argument("--mars-source", choices=("hirise", "mola"), default="hirise",
                    help="hirise = 1.8 GB USGS 1 m DTM mosaic (default); mola = 463 m global DEM (coarse)")
    ap.add_argument("--summary", type=Path, default=REPO / "unreal" / "StarshipLanding" / "Content" / "Data" / "Terrain",
                    help="where to copy the small landscape.json files (committed)")
    args = ap.parse_args(argv)
    cfg = json.loads((HERE / "terrain_sites.json").read_text())
    tiles = cfg["tiles"] if args.tiles == "all" else [t for t in cfg["tiles"] if t["id"] in args.tiles.split(",")]
    if not tiles:
        print("no matching tiles", file=sys.stderr)
        return 2
    args.cache.mkdir(parents=True, exist_ok=True)
    args.summary.mkdir(parents=True, exist_ok=True)
    failed = []
    for t in tiles:
        try:
            info = build(t, args.out, args.cache, args.mars_source)
            (args.summary / f"{t['id']}.json").write_text(json.dumps(info, indent=2) + "\n")
        except Exception as exc:  # noqa: BLE001
            print(f"  FAILED {t['id']}: {exc}", file=sys.stderr)
            failed.append(t["id"])
    if failed:
        print(f"failed tiles: {failed}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
