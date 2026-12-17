"""Independent check that the app's indicators come from real satellite scenes.

    python -m tests.satellite_audit YOUR_PROJECT_ID

Lists the actual Sentinel-2 and Landsat scene identifiers used over the test area, then recomputes NDVI / NDRE / NDMI and
surface temperature for one zone straight from the raw bands (its own cloud mask and formulas, none of the app's
processing code) and compares the result with what the app's pipeline returns.
"""
import sys

import ee
import pandas as pd

from src import data_acquisition as gee
from src import sites

SITE = {"id": "audit", "kind": "user", "lat": 27.3986, "lon": 42.5262, "half_km": 1.8, "boundary": None}
TOLERANCE = {"NDVI": 0.01, "NDRE": 0.01, "NDMI": 0.01, "LST": 0.5}


def scenes(collection: str, region, start: str, end: str, cloud: str) -> list[tuple]:
    col = ee.ImageCollection(collection).filterBounds(region).filterDate(start, end)
    cols = [col.aggregate_array(k).getInfo() for k in ("system:index", "system:time_start", cloud)]
    return sorted(zip(*cols, strict=True), key=lambda r: r[1])


def when(ms: int) -> str:
    return pd.to_datetime(ms, unit="ms").strftime("%Y-%m-%d %H:%M UTC")


def main(project: str) -> int:
    ok, msg = gee.init_earth_engine(project)
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        return 1
    zones, bounds = sites.grid(SITE), sites.bounds(SITE)
    records = zones.drop(columns="in_boundary").to_dict("records")
    z = records[5]  # B2
    rect = ee.Geometry.Rectangle([z["min_lon"], z["min_lat"], z["max_lon"], z["max_lat"]])
    end = pd.Timestamp.today().normalize() + pd.Timedelta(days=1)
    start = str((end - pd.Timedelta(days=60)).date())
    end = str(end.date())
    fail = 0

    app = gee.zone_timeseries(bounds, records, start, end, 60)
    app = app[(app.zone_id == z["zone_id"]) & (app.clear > 0.95)].sort_values("date")
    day = app.date.iloc[-1]
    s2 = scenes("COPERNICUS/S2_SR_HARMONIZED", rect, str(day.date()), str((day + pd.Timedelta(days=1)).date()), "CLOUDY_PIXEL_PERCENTAGE")
    for sid, t, cloud in s2:
        print(f"Sentinel-2 scene {sid}  acquired {when(t)}  granule cloud {cloud:.1f}%")

    def indices(img):
        scl = img.select("SCL")
        bad = scl.eq(0).Or(scl.eq(1)).Or(scl.eq(3)).Or(scl.gte(8).And(scl.lte(11)))
        r = img.select(["B4", "B5", "B8", "B11"]).multiply(0.0001).updateMask(bad.Not())
        nd = lambda a, b, n: r.select(a).subtract(r.select(b)).divide(r.select(a).add(r.select(b))).rename(n)  # noqa: E731
        return nd("B8", "B4", "NDVI").addBands(nd("B8", "B5", "NDRE")).addBands(nd("B8", "B11", "NDMI"))

    raw = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(rect).filterDate(str(day.date()), str((day + pd.Timedelta(days=1)).date()))
    mine = raw.map(indices).mean().reduceRegion(ee.Reducer.mean(), rect, 20, maxPixels=1e9).getInfo()
    for k in ("NDVI", "NDRE", "NDMI"):
        good = abs(mine[k] - app[k].iloc[-1]) <= TOLERANCE[k]
        fail += not good
        print(f"{'PASS' if good else 'FAIL'} zone {z['zone_id']} {day.date()} {k}: app {app[k].iloc[-1]:.4f}, recomputed from raw bands {mine[k]:.4f}")

    lst = gee.zone_lst_timeseries(bounds, records, start, end)
    lst = lst[lst.zone_id == z["zone_id"]].sort_values("date")
    if lst.empty:
        print("INFO no clear Landsat observation of this zone in the last 60 days")
    else:
        day = lst.date.iloc[-1]
        span = (str(day.date()), str((day + pd.Timedelta(days=1)).date()))
        imgs = []
        for c in ("LANDSAT/LC08/C02/T1_L2", "LANDSAT/LC09/C02/T1_L2"):
            for sid, t, cloud in scenes(c, rect, *span, "CLOUD_COVER"):
                print(f"Landsat scene {sid} ({c.split('/')[1]})  acquired {when(t)}  scene cloud {cloud:.1f}%")
                imgs.append(ee.Image(f"{c}/{sid}"))

        def kelvin(img):
            qa = img.select("QA_PIXEL")
            clear = qa.bitwiseAnd(0b11111).eq(0)  # fill, dilated cloud, cirrus, cloud, shadow
            return img.select("ST_B10").multiply(0.00341802).add(149.0 - 273.15).updateMask(clear).rename("LST")

        got = ee.ImageCollection(imgs).map(kelvin).mean().reduceRegion(ee.Reducer.mean(), rect, 30, maxPixels=1e9).getInfo()["LST"]
        good = got is not None and abs(got - lst.LST.iloc[-1]) <= TOLERANCE["LST"]
        fail += not good
        print(f"{'PASS' if good else 'FAIL'} zone {z['zone_id']} {day.date()} LST: app {lst.LST.iloc[-1]:.2f} C, recomputed {got:.2f} C")
    print("\nALL PASS" if not fail else f"\n{fail} FAILURE(S)")
    return int(bool(fail))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
