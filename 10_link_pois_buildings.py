"""Link each POI to its nearest building, fill missing address from the
building, and remove exact name+building duplicates from pois.csv."""
import json
import re
import pandas as pd
from shapely.geometry import Point, Polygon, shape
from shapely.strtree import STRtree

pois = pd.read_csv("output/pois.csv")
bld = pd.read_csv("output/buildings.csv")

# build building polygons with attributes
bpolys, bmeta = [], []
osm_b = {}
for line in open("data/raw/features.jsonl", encoding="utf-8"):
    r = json.loads(line)
    if "building" not in r["tags"] or r["geom_type"] != "Polygon":
        continue
    try:
        osm_b[r["osm"]] = Polygon(r["coords"])
    except Exception:
        pass

bld_attr = {str(r["osm_id"]): r for r in bld.to_dict("records")}

for r in bld.to_dict("records"):
    if r["منبع"] == "OSM":
        g = osm_b.get(r["osm_id"])
        if g is not None:
            bpolys.append(g)
            bmeta.append(r["osm_id"])

try:
    gj = json.load(open("output/buildings.geojson", encoding="utf-8"))["features"]
except Exception:
    gj = []
for f in gj:
    try:
        bpolys.append(shape(f["geometry"]))
        bmeta.append(f["properties"]["id"])
    except Exception:
        pass

tree = STRtree(bpolys)
print("building polygons:", len(bpolys))

def nearest(lon, lat):
    p = Point(lon, lat)
    idx = tree.nearest(p)
    g = bpolys[idx]
    d = g.distance(p) * 111320
    if d > 40:
        return None
    bid = bmeta[idx]
    inside = bool(g.contains(p) or g.buffer(0).contains(p))
    attr = bld_attr.get(str(bid), {})
    return bid, round(float(d), 1), inside, attr

new_cols = {"شناسه ساختمان": [], "فاصله تا ساختمان (متر)": [],
            "داخل ساختمان": [], "مساحت ساختمان (مترمربع)": [],
            "طبقات ساختمان": [], "نشانی ساختمان": []}
filled_addr = 0
for r in pois.to_dict("records"):
    res = nearest(r["طول جغرافیایی"], r["عرض جغرافیایی"])
    if res is None:
        new_cols["شناسه ساختمان"].append("")
        new_cols["فاصله تا ساختمان (متر)"].append("")
        new_cols["داخل ساختمان"].append("")
        new_cols["مساحت ساختمان (مترمربع)"].append("")
        new_cols["طبقات ساختمان"].append("")
        new_cols["نشانی ساختمان"].append("")
        continue
    bid, d, inside, attr = res
    new_cols["شناسه ساختمان"].append(bid)
    new_cols["فاصله تا ساختمان (متر)"].append(d)
    new_cols["داخل ساختمان"].append("بله" if inside else "نزدیک")
    new_cols["مساحت ساختمان (مترمربع)"].append(attr.get("مساحت (مترمربع)", ""))
    new_cols["طبقات ساختمان"].append(attr.get("طبقات", ""))
    addr_b = attr.get("آدرس", "")
    new_cols["نشانی ساختمان"].append(addr_b if pd.notna(addr_b) else "")
    # fill POI address
    if (not isinstance(r.get("آدرس"), str) or not str(r.get("آدرس")).strip()) \
            and isinstance(addr_b, str) and addr_b.strip() and d <= 25:
        ix = pois.index[pois["osm_id"] == r["osm_id"]][0]
        pois.loc[ix, "آدرس"] = addr_b
        filled_addr += 1

for c, v in new_cols.items():
    pois[c] = v

# dedupe exact name+building duplicates
def norm_name(s):
    if not isinstance(s, str):
        return ""
    return re.sub(r"\s+", " ", s.strip()).lower()

pois["_key"] = pois["شناسه ساختمان"].astype(str) + "|" + pois["نام"].map(norm_name)
before = len(pois)
# keep row with most info
def score_row(r):
    s = 0
    if isinstance(r.get("تلفن"), str) and r["تلفن"].strip(): s += 2
    if isinstance(r.get("وب‌سایت"), str) and r["وب‌سایت"].strip(): s += 2
    if isinstance(r.get("آدرس"), str) and r["آدرس"].strip(): s += 2
    if r.get("منبع") == "OSM+Overture": s += 3
    if r.get("منبع") == "Overture": s += 1
    return s

# only dedupe where building id present and name present
mask = (pois["شناسه ساختمان"].astype(str).str.strip() != "") & (pois["نام"].notna())
dup_groups = pois[mask].groupby("_key").groups
to_drop = set()
for key, idxs in dup_groups.items():
    if len(idxs) <= 1:
        continue
    idxs = list(idxs)
    # keep best
    best = max(idxs, key=lambda i: score_row(pois.loc[i]))
    for i in idxs:
        if i != best:
            to_drop.add(i)
pois = pois.drop(index=sorted(to_drop)).reset_index(drop=True)
pois = pois.drop(columns=["_key"])
removed = before - len(pois)

pois.to_csv("output/pois.csv", index=False, encoding="utf-8-sig")
print("filled addresses:", filled_addr)
print("removed duplicates:", removed)
print("pois now:", len(pois))

# update master_places building columns already exist; ensure address fill propagated? master has آدرس already.
# update Excel POI sheet
import openpyxl
from openpyxl.utils.dataframe import dataframe_to_rows
wb = openpyxl.load_workbook("output/district16_dataset.xlsx")
if "POI" in wb.sheetnames:
    del wb["POI"]
ws = wb.create_sheet("POI")
for row in dataframe_to_rows(pois, index=False, header=True):
    ws.append(row)
wb.save("output/district16_dataset.xlsx")
print("excel updated")
