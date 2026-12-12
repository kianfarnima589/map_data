"""Deep analytics: heatmap cells, access equity, building population, service gaps,
time-based accessibility, road network. Writes new output files and Excel sheets."""
import json, math, os, re
from collections import Counter, defaultdict, deque

import numpy as np
import pandas as pd
from shapely import wkt
from shapely.geometry import Point, Polygon, shape, LineString, MultiLineString
from shapely.prepared import prep as sprep

OUT = "output"
DISTRICT = wkt.loads(open("data/district16.wkt", encoding="utf-8").read())
minx, miny, maxx, maxy = DISTRICT.bounds
lat0 = (miny + maxy) / 2
M_PER_DEG_LAT = 111320.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(lat0))

def to_xy(lon, lat):
    return (lon - minx) * M_PER_DEG_LON, (lat - miny) * M_PER_DEG_LAT

def to_ll(x, y):
    return minx + x / M_PER_DEG_LON, miny + y / M_PER_DEG_LAT

subs_geo = json.load(open(f"{OUT}/subdistricts.geojson", encoding="utf-8"))
microhoods = [f for f in subs_geo["features"] if f["properties"]["subtype"] == "microhood"]
nh_poly = {}
for f in microhoods:
    g = shape(f["geometry"])
    nh_poly[f["properties"]["name"]] = g

# assign point to microhood
def assign_nahiye(lon, lat):
    p = Point(lon, lat)
    for name, g in nh_poly.items():
        if g.contains(p):
            return name
    # nearest
    best, bd = None, 1e9
    for name, g in nh_poly.items():
        d = g.distance(p)
        if d < bd:
            bd, best = d, name
    return best

# ---------- load data ----------
pois = pd.read_csv(f"{OUT}/pois.csv", encoding="utf-8-sig")
master = pd.read_csv(f"{OUT}/master_places.csv", encoding="utf-8-sig")
bld = pd.read_csv(f"{OUT}/buildings.csv", encoding="utf-8-sig")
transport_raw = pd.read_csv(f"{OUT}/transport.csv", encoding="utf-8-sig")
# assign nahiye to transport rows missing it
for i in transport_raw.index:
    if pd.isna(transport_raw.loc[i, "ناحیه"]) or str(transport_raw.loc[i, "ناحیه"]).strip() in ("", "nan"):
        transport_raw.loc[i, "ناحیه"] = assign_nahiye(transport_raw.loc[i, "طول جغرافیایی"],
                                                      transport_raw.loc[i, "عرض جغرافیایی"])
pop = pd.read_csv(f"{OUT}/population_estimates.csv", encoding="utf-8-sig")
acc = pd.read_csv(f"{OUT}/accessibility.csv", encoding="utf-8-sig")
streets = pd.read_csv(f"{OUT}/streets.csv", encoding="utf-8-sig")

# ensure ناحیه filled
for df in (pois, master, bld):
    if "ناحیه" in df.columns:
        mask = df["ناحیه"].isna() | (df["ناحیه"].astype(str).str.strip() == "")
        for i in df[mask].index:
            df.loc[i, "ناحیه"] = assign_nahiye(df.loc[i, "طول جغرافیایی"], df.loc[i, "عرض جغرافیایی"])

# unified category mapping for service groups
HEALTH_KEYS = ["درمان"]
EDU_KEYS = ["اموزش"]
SPORT_KEYS = ["ورزش و تفریح"]
DAILY_KEYS = ["خرید روزمره"]
TRANSPORT_KEYS = ["حمل‌ونقل"]
SERVICE_GROUPS = {
    "درمان": HEALTH_KEYS, "اموزش": EDU_KEYS, "ورزش": SPORT_KEYS,
    "خرید روزمره": DAILY_KEYS, "حمل‌ونقل": TRANSPORT_KEYS,
}

def group_of(cat):
    c = str(cat or "")
    for g, ks in SERVICE_GROUPS.items():
        if c in ks:
            return g
    return None

NORM_CAT = {"بهداشت و درمان": "درمان", "تفریح و ورزش": "ورزش و تفریح"}
master["دسته یکپارچه"] = master["دسته یکپارچه"].replace(NORM_CAT)
master["گروه خدمت"] = master["دسته یکپارچه"].map(group_of)

# ============================================================
# 1. Heatmap cells (facility concentration grid)
# ============================================================
CELL = 200.0  # meters
Wm = (maxx - minx) * M_PER_DEG_LON
Hm = (maxy - miny) * M_PER_DEG_LAT
nx = int(math.ceil(Wm / CELL))
ny = int(math.ceil(Hm / CELL))

# cell counts
cell_count = defaultdict(int)
cell_cat = defaultdict(Counter)
for r in master.to_dict("records"):
    x, y = to_xy(r["طول جغرافیایی"], r["عرض جغرافیایی"])
    ix = int(x // CELL)
    iy = int(y // CELL)
    if 0 <= ix < nx and 0 <= iy < ny:
        cell_count[(ix, iy)] += 1
        cell_cat[(ix, iy)][r.get("گروه خدمت") or "سایر"] += 1

# district polygon mask: only cells whose center is inside district
cells = []
for iy in range(ny):
    for ix in range(nx):
        cx = (ix + 0.5) * CELL
        cy = (iy + 0.5) * CELL
        lon, lat = to_ll(cx, cy)
        if not DISTRICT.contains(Point(lon, lat)):
            # allow cells partially inside: check any corner
            corners = [(ix*CELL, iy*CELL), ((ix+1)*CELL, iy*CELL),
                       (ix*CELL, (iy+1)*CELL), ((ix+1)*CELL, (iy+1)*CELL)]
            inside = any(DISTRICT.contains(Point(*to_ll(cx, cy))) for cx, cy in corners)
            if not inside:
                continue
        cnt = cell_count.get((ix, iy), 0)
        cats = cell_cat.get((ix, iy), Counter())
        dom = cats.most_common(1)[0][0] if cats else ""
        # polygon corners in lon/lat
        poly_coords = []
        for (xx, yy) in [(ix*CELL, iy*CELL), ((ix+1)*CELL, iy*CELL),
                         ((ix+1)*CELL, (iy+1)*CELL), (ix*CELL, (iy+1)*CELL), (ix*CELL, iy*CELL)]:
            lo, la = to_ll(xx, yy)
            poly_coords.append([lo, la])
        cells.append({
            "cell_id": f"c_{ix}_{iy}",
            "ix": ix, "iy": iy,
            "مرکز طول": round(lon, 6), "مرکز عرض": round(lat, 6),
            "تعداد امکانات": cnt,
            "گروه غالب": dom,
            "ناحیه": assign_nahiye(lon, lat),
        })
        # store polygon
        cells[-1]["_poly"] = poly_coords

maxcnt = max((c["تعداد امکانات"] for c in cells), default=1)
for c in cells:
    c["شدت (0-1)"] = round(c["تعداد امکانات"] / maxcnt, 3)

pd.DataFrame([{k: v for k, v in c.items() if not k.startswith("_")} for c in cells]).to_csv(
    f"{OUT}/heatmap_cells.csv", index=False, encoding="utf-8-sig")

# geojson
features = []
for c in cells:
    features.append({"type": "Feature",
        "properties": {k: v for k, v in c.items() if not k.startswith("_")},
        "geometry": {"type": "Polygon", "coordinates": [c["_poly"]]}})
json.dump({"type": "FeatureCollection", "features": features},
          open(f"{OUT}/heatmap_cells.geojson", "w", encoding="utf-8"), ensure_ascii=False)
print("heatmap cells:", len(cells), "max count", maxcnt)

# ============================================================
# 2. Access equity index per ناحیه
# ============================================================
# centroid of each microhood
centroids = {}
for name, g in nh_poly.items():
    c = g.representative_point()
    centroids[name] = (c.x, c.y)

# service counts & nearest distances per ناحیه
pop_map = dict(zip(pop["ناحیه"], pop["برآورد جمعیت"]))
pop_map = {k: v for k, v in pop_map.items()}

equity_rows = []
for name in sorted(nh_poly.keys()):
    sub_pois = master[master["ناحیه"] == name]
    cx, cy = centroids[name]
    row = {"ناحیه": name, "جمعیت برآوردی": int(pop_map.get(name, 0))}
    total_services = 0
    dists = []
    for gname in ["درمان", "اموزش", "ورزش", "خرید روزمره", "حمل‌ونقل"]:
        if gname == "حمل‌ونقل":
            grp_df = transport_raw[transport_raw["ناحیه"] == name]
        else:
            grp_df = sub_pois[sub_pois["گروه خدمت"] == gname]
        cnt = len(grp_df)
        row[f"تعداد {gname}"] = cnt
        total_services += cnt
        if len(grp_df):
            dmin = min(math.hypot((r["طول جغرافیایی"]-cx)*90000,
                                    (r["عرض جغرافیایی"]-cy)*111000)
                       for r in grp_df.to_dict("records"))
        else:
            dmin = 9999
        row[f"نزدیک‌ترین {gname} (متر)"] = round(dmin)
        dists.append(dmin)
    row["کل خدمات"] = total_services
    row["خدمات به ازای ۱۰ هزار نفر"] = round(total_services / max(row["جمعیت برآوردی"], 1) * 10000, 1)
    row["میانگین فاصله تا خدمت (متر)"] = round(sum(dists) / len(dists))
    # equity score: higher = better
    # normalize per capita and distance
    equity_rows.append(row)

eq = pd.DataFrame(equity_rows)
# compute normalized score
pc = eq["خدمات به ازای ۱۰ هزار نفر"]
pc_norm = (pc - pc.min()) / (pc.max() - pc.min() + 1e-9)
dist_mean = eq["میانگین فاصله تا خدمت (متر)"]
dist_norm = (dist_mean - dist_mean.min()) / (dist_mean.max() - dist_mean.min() + 1e-9)
eq["شاخص عدالت (0-100)"] = (pc_norm * 50 + (1 - dist_norm) * 50).round(1)
# priority: lower score first
eq["اولویت (1=بدترین)"] = eq["شاخص عدالت (0-100)"].rank(ascending=True, method="min").astype(int)
eq = eq.sort_values("اولویت (1=بدترین)")
eq.to_csv(f"{OUT}/access_equity.csv", index=False, encoding="utf-8-sig")
print("equity rows:", len(eq))

# ============================================================
# 3. Building-level population estimation
# ============================================================
# total dwelling units per ناحیه: area * floors / 80
bld["مساحت (مترمربع)"] = pd.to_numeric(bld["مساحت (مترمربع)"], errors="coerce").fillna(0)
bld["طبقات"] = pd.to_numeric(bld["طبقات"], errors="coerce").fillna(1).clip(lower=1)
bld["واحد مسکونی تخمینی"] = (bld["مساحت (مترمربع)"] * bld["طبقات"] / 80.0).round(1)
bld["واحد مسکونی تخمینی"] = bld["واحد مسکونی تخمینی"].clip(lower=0.5)

# per ناحیه totals
bld["ناحیه"] = bld["ناحیه"].fillna("").astype(str)
units_by_nah = bld.groupby("ناحیه")["واحد مسکونی تخمینی"].sum()

pop_by_nah = dict(zip(pop["ناحیه"], pop["برآورد جمعیت"]))
bld["جمعیت برآوردی ساختمان"] = 0.0
for nah, g in bld.groupby("ناحیه"):
    tot_units = units_by_nah.get(nah, 0)
    p = pop_by_nah.get(nah, 0)
    if tot_units > 0 and p > 0:
        bld.loc[g.index, "جمعیت برآوردی ساختمان"] = (g["واحد مسکونی تخمینی"] / tot_units * p).round(1)

# per-capita service within 200m
svc_points = []
for r in master.to_dict("records"):
    g = r.get("گروه خدمت")
    if g in SERVICE_GROUPS:
        svc_points.append((r["طول جغرافیایی"], r["عرض جغرافیایی"], g))
for r in transport_raw.to_dict("records"):
    svc_points.append((r["طول جغرافیایی"], r["عرض جغرافیایی"], "حمل‌ونقل"))

def count_nearby_services(lon, lat, radius_m=200):
    cnts = {g: 0 for g in SERVICE_GROUPS}
    for (slon, slat, g) in svc_points:
        d = math.hypot((slon-lon)*90000, (slat-lat)*111000)
        if d <= radius_m and g in cnts:
            cnts[g] += 1
    return cnts

# compute for each building (may be slow but ok: 10401 * 1079 ~ 11M, acceptable)
# optimize with spatial: use simple loop but sample? Do full but maybe limit. Let's do full.
near_service = []
for r in bld.to_dict("records"):
    cnts = count_nearby_services(r["طول جغرافیایی"], r["عرض جغرافیایی"], 200)
    near_service.append(cnts)
ndf = pd.DataFrame(near_service)
for c in ndf.columns:
    bld[f"خدمات ۲۰۰م {c}"] = ndf[c].values
bld["کل خدمات ۲۰۰م"] = ndf.sum(axis=1).values

# save building population file (subset of columns)
bp_cols = ["osm_id", "نام", "ناحیه", "محله", "نوع ساختمان", "طبقات",
           "مساحت (مترمربع)", "واحد مسکونی تخمینی", "جمعیت برآوردی ساختمان",
           "عرض جغرافیایی", "طول جغرافیایی", "کل خدمات ۲۰۰م"]
bp_cols = [c for c in bp_cols if c in bld.columns]
bld[bp_cols].to_csv(f"{OUT}/building_population.csv", index=False, encoding="utf-8-sig")

# augment buildings.csv with new columns
for c in ["واحد مسکونی تخمینی", "جمعیت برآوردی ساختمان", "کل خدمات ۲۰۰م"]:
    if c in bld.columns:
        bld.to_csv(f"{OUT}/buildings.csv", index=False, encoding="utf-8-sig")
        break
# rewrite buildings.csv fully with new cols
bld.to_csv(f"{OUT}/buildings.csv", index=False, encoding="utf-8-sig")
print("building population done; total pop", round(bld["جمعیت برآوردی ساختمان"].sum()))

# ============================================================
# 4. Service gap analysis
# ============================================================
THRESHOLDS = {"درمان": 600, "اموزش": 700, "ورزش": 500, "خرید روزمره": 400, "حمل‌ونقل": 500}
gaps = []
for name in sorted(nh_poly.keys()):
    sub_pois = master[master["ناحیه"] == name]
    cx, cy = centroids[name]
    for gname, thr in THRESHOLDS.items():
        if gname == "حمل‌ونقل":
            grp = transport_raw[transport_raw["ناحیه"] == name]
        else:
            grp = sub_pois[sub_pois["گروه خدمت"] == gname]
        cnt = len(grp)
        if cnt:
            dmin = min(math.hypot((r["طول جغرافیایی"]-cx)*90000,
                                    (r["عرض جغرافیایی"]-cy)*111000)
                       for r in grp.to_dict("records"))
        else:
            dmin = 9999
        gap = (cnt < 3) or (dmin > thr)
        gaps.append({
            "ناحیه": name,
            "گروه خدمت": gname,
            "تعداد": cnt,
            "نزدیک‌ترین (متر)": round(dmin) if dmin < 9999 else "",
            "آستانه (متر)": thr,
            "کمبود": "بله" if gap else "خیر",
            "شدت": "بالا" if (cnt == 0 or dmin > thr*1.5) else ("متوسط" if gap else "کم"),
        })
gap_df = pd.DataFrame(gaps)
gap_df.to_csv(f"{OUT}/service_gaps.csv", index=False, encoding="utf-8-sig")
print("service gaps:", len(gap_df), "gaps:", (gap_df["کمبود"]=="بله").sum())

# ============================================================
# 5. Time-based accessibility
# ============================================================
# hourly open counts per ناحیه
def parse_hours(row):
    # returns set of hours open (0-23) for a typical day; if no hours, assume unknown (skip)
    s = row.get("ساعت شروع")
    e = row.get("ساعت پایان")
    if (not isinstance(s, str) or not s.strip()) or (not isinstance(e, str) or not e.strip()):
        return None
    try:
        h1 = int(s.split(":")[0])
        h2 = int(e.split(":")[0])
    except Exception:
        return None
    hours = set()
    if h2 <= h1:
        h2 += 24
    for h in range(h1, min(h2, h1+24)):
        hours.add(h % 24)
    if not hours:
        return None
    return hours

master["hours_set"] = master.apply(parse_hours, axis=1)

hourly_rows = []
for name in sorted(nh_poly.keys()):
    sub = master[master["ناحیه"] == name]
    for hour in range(24):
        open_pois = sum(1 for r in sub.to_dict("records")
                        if r["hours_set"] is not None and hour in r["hours_set"])
        total_known = sum(1 for r in sub.to_dict("records") if r["hours_set"] is not None)
        hourly_rows.append({
            "ناحیه": name,
            "ساعت": hour,
            "تعداد باز": open_pois,
            "تعداد با ساعت کاری مشخص": total_known,
        })
hourly_df = pd.DataFrame(hourly_rows)
hourly_df.to_csv(f"{OUT}/time_accessibility.csv", index=False, encoding="utf-8-sig")

# walk accessibility: counts within walking minutes
WALK_SPEED = 5000/3600.0  # m/s ~1.39
walk_rows = []
for name in sorted(nh_poly.keys()):
    cx, cy = centroids[name]
    sub = master[master["ناحیه"] == name]
    for mins in [5, 10, 15, 20, 30]:
        radius = WALK_SPEED * mins * 60
        cnt = sum(1 for r in sub.to_dict("records")
                  if math.hypot((r["طول جغرافیایی"]-cx)*90000, (r["عرض جغرافیایی"]-cy)*111000) <= radius)
        walk_rows.append({"ناحیه": name, "پیاده‌روی (دقیقه)": mins,
                          "شعاع (متر)": round(radius), "تعداد امکانات در شعاع": cnt})
walk_df = pd.DataFrame(walk_rows)
walk_df.to_csv(f"{OUT}/walk_accessibility.csv", index=False, encoding="utf-8-sig")
print("time/walk accessibility done")

# ============================================================
# 6. Road network analysis
# ============================================================
# build graph from raw features highways
feats = [json.loads(l) for l in open("data/raw/features.jsonl", encoding="utf-8")]
# collect ways with highway in ROAD classes
ROAD_CLASSES = {"motorway","trunk","primary","secondary","tertiary","unclassified","residential",
                "living_street","service","pedestrian","footway","steps","path","cycleway","track",
                "motorway_link","trunk_link","primary_link","secondary_link","tertiary_link","road","busway"}
ways = []
for r in feats:
    t = r["tags"]
    hw = t.get("highway")
    if hw in ROAD_CLASSES and r["geom_type"] == "LineString":
        ways.append(r)

def rnd(p):
    return (round(p[0], 6), round(p[1], 6))

# adjacency
adj = defaultdict(set)
node_degree = defaultdict(int)
all_nodes = set()
for r in ways:
    coords = r["coords"]
    for i in range(len(coords)-1):
        a = rnd(tuple(coords[i]))
        b = rnd(tuple(coords[i+1]))
        if a == b:
            continue
        if b not in adj[a]:
            adj[a].add(b)
            adj[b].add(a)
        all_nodes.add(a); all_nodes.add(b)

# degree
for n in all_nodes:
    node_degree[n] = len(adj[n])

deadends = [n for n in all_nodes if node_degree[n] == 1]
# isolated nodes (degree 0) none

# connected components
seen = set()
components = []
for n in all_nodes:
    if n in seen:
        continue
    # BFS
    comp = []
    dq = deque([n])
    seen.add(n)
    while dq:
        u = dq.popleft()
        comp.append(u)
        for v in adj[u]:
            if v not in seen:
                seen.add(v)
                dq.append(v)
    components.append(comp)

# assign deadend to ناحیه
deadend_rows = []
for (lon, lat) in deadends:
    deadend_rows.append({
        "طول جغرافیایی": lon, "عرض جغرافیایی": lat,
        "ناحیه": assign_nahiye(lon, lat),
    })
deadend_df = pd.DataFrame(deadend_rows)
deadend_df.to_csv(f"{OUT}/deadends.csv", index=False, encoding="utf-8-sig")

# per-nahiye deadend counts
deadend_by_nah = deadend_df["ناحیه"].value_counts().to_dict() if len(deadend_df) else {}

# walkability quality metrics
def is_walkable(hw):
    return hw in ("footway","pedestrian","path","steps","living_street","cycleway")
walkable_ways = [r for r in ways if r["tags"].get("highway") in ("footway","pedestrian","path","steps","living_street","cycleway")]
# surface known
surface_known = sum(1 for r in ways if r["tags"].get("surface"))
named = sum(1 for r in ways if r["tags"].get("name"))

# per-nahiye road metrics: count ways whose centroid in nahiye
road_by_nah = defaultdict(lambda: {"segments":0,"length":0.0,"walkable":0,"deadends":0})
for r in ways:
    coords = r["coords"]
    clon = sum(p[0] for p in coords)/len(coords)
    clat = sum(p[1] for p in coords)/len(coords)
    nah = assign_nahiye(clon, clat)
    road_by_nah[nah]["segments"] += 1
    road_by_nah[nah]["length"] += r.get("length_m") or 0
    if r["tags"].get("highway") in ("footway","pedestrian","path","steps","living_street","cycleway"):
        road_by_nah[nah]["walkable"] += 1
for nah, c in deadend_by_nah.items():
    road_by_nah[nah]["deadends"] = c

road_net_rows = []
for name in sorted(nh_poly.keys()):
    d = road_by_nah[name]
    segs = d["segments"]
    road_net_rows.append({
        "ناحیه": name,
        "تعداد قطعات معبر": segs,
        "طول کل معبر (متر)": round(d["length"]),
        "قطعات پیاده‌رو/مسیر": d["walkable"],
        "سهم پیاده‌رو": round(d["walkable"]/max(segs,1)*100, 1),
        "بن‌بست": d["deadends"],
        "بن‌بست به ازای کیلومتر": round(d["deadends"]/max(d["length"]/1000,0.001), 1),
    })
road_net_df = pd.DataFrame(road_net_rows)
road_net_df.to_csv(f"{OUT}/road_network.csv", index=False, encoding="utf-8-sig")

network_summary = {
    "nodes": len(all_nodes),
    "edges": sum(len(v) for v in adj.values())//2,
    "connected_components": len(components),
    "largest_component_nodes": max((len(c) for c in components), default=0),
    "deadends": len(deadends),
    "deadend_ratio_pct": round(len(deadends)/max(len(all_nodes),1)*100, 2),
    "avg_degree": round(sum(node_degree.values())/max(len(all_nodes),1), 3),
    "walkable_segments": len(walkable_ways),
    "walkable_share_pct": round(len(walkable_ways)/max(len(ways),1)*100, 1),
    "surface_known": surface_known,
    "surface_known_pct": round(surface_known/max(len(ways),1)*100, 1),
    "named_segments": named,
    "named_share_pct": round(named/max(len(ways),1)*100, 1),
    "total_segments": len(ways),
}
json.dump(network_summary, open(f"{OUT}/road_network_summary.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
print("road network:", network_summary)

# ============================================================
# 7. Update Excel with new sheets
# ============================================================
import openpyxl
from openpyxl.utils.dataframe import dataframe_to_rows
wb = openpyxl.load_workbook(f"{OUT}/district16_dataset.xlsx")
new_sheets = {
    "سلول‌های حرارتی": pd.read_csv(f"{OUT}/heatmap_cells.csv", encoding="utf-8-sig"),
    "شاخص عدالت": eq,
    "جمعیت ساختمان": pd.read_csv(f"{OUT}/building_population.csv", encoding="utf-8-sig"),
    "شکاف خدمات": gap_df,
    "دسترسی زمانی": hourly_df,
    "دسترسی پیاده": walk_df,
    "شبکه معبر": road_net_df,
    "بن‌بست‌ها": deadend_df,
}
for name, df in new_sheets.items():
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(name)
    for row in dataframe_to_rows(df, index=False, header=True):
        ws.append(row)
# network summary sheet
if "خلاصه شبکه" in wb.sheetnames:
    del wb["خلاصه شبکه"]
ws = wb.create_sheet("خلاصه شبکه")
ws.append(["پارامتر", "مقدار"])
for k, v in network_summary.items():
    ws.append([k, v])
wb.save(f"{OUT}/district16_dataset.xlsx")
print("excel updated; sheets:", wb.sheetnames)
print("ALL DONE")
