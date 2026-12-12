"""Build sub-district polygons (ناحیه/محله) from Overture divisions, clipped to district 16."""
import json

import pandas as pd
from shapely import wkt
from shapely.geometry import mapping
from shapely.ops import unary_union

district = wkt.loads(open("data/district16.wkt").read())
divs = json.load(open("data/overture_divisions.json", encoding="utf-8"))

rows = []
for d in divs:
    g = wkt.loads(d["wkt"])
    if not g.is_valid:
        g = g.buffer(0)
    g = g.intersection(district)
    if g.is_empty or g.area < 1e-6:
        continue
    share = g.area / wkt.loads(d["wkt"]).area
    if d["subtype"] in ("microhood", "neighborhood") and share < 0.35:
        continue
    rows.append({"name": d["name"], "subtype": d["subtype"], "id": d["id"],
                 "share": round(share, 3), "area_km2": round(g.area * 111.32 * 111.32 * 0.81, 3),
                 "geom": g})

# one polygon per (name, subtype): keep the largest piece
best = {}
for r in rows:
    k = (r["name"], r["subtype"])
    if k not in best or r["geom"].area > best[k]["geom"].area:
        best[k] = r
rows = list(best.values())

# neighbourhoods that overlap each other: keep them all, assignment uses the smallest polygon
feats = []
for r in rows:
    feats.append({"type": "Feature",
                  "properties": {"name": r["name"], "subtype": r["subtype"],
                                 "area_km2": r["area_km2"], "share": r["share"]},
                  "geometry": mapping(r["geom"])})
json.dump({"type": "FeatureCollection", "features": feats},
          open("output/subdistricts.geojson", "w", encoding="utf-8"), ensure_ascii=False)

meta = pd.DataFrame([{"نام": r["name"], "نوع": {"microhood": "ناحیه", "neighborhood": "محله",
                                                "macrohood": "منطقه", "localadmin": "شهرستان"}.get(r["subtype"], r["subtype"]),
                      "مساحت داخل منطقه (کیلومترمربع)": r["area_km2"],
                      "سهم از کل پهنه": r["share"], "osm_overture_id": r["id"]} for r in rows])
meta = meta.sort_values(["نوع", "نام"])
meta.to_csv("output/subdistricts.csv", index=False, encoding="utf-8-sig")
print(meta.to_string())
