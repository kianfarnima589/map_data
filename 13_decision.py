"""Decision analytics: sensitivity of coverage to assumptions, optimal siting,
pedestrian/rail barriers, and a composite neighbourhood priority index."""
import json, math
from collections import defaultdict, deque

import numpy as np
import pandas as pd
from shapely import wkt
from shapely.geometry import Point, LineString, shape
from shapely.ops import unary_union
from shapely.prepared import prep

OUT = "output"
DISTRICT = wkt.loads(open("data/district16.wkt", encoding="utf-8").read())
minx, miny, maxx, maxy = DISTRICT.bounds
lat0 = (miny + maxy) / 2
M_LAT = 111320.0
M_LON = 111320.0 * math.cos(math.radians(lat0))

# ---------- load ----------
bld = pd.read_csv(f"{OUT}/buildings.csv", encoding="utf-8-sig")
master = pd.read_csv(f"{OUT}/master_places.csv", encoding="utf-8-sig")
popest = pd.read_csv(f"{OUT}/population_estimates.csv", encoding="utf-8-sig")

bld["lat"] = pd.to_numeric(bld["عرض جغرافیایی"], errors="coerce")
bld["lon"] = pd.to_numeric(bld["طول جغرافیایی"], errors="coerce")
bld = bld.dropna(subset=["lat", "lon"]).reset_index(drop=True)
bld["area"] = pd.to_numeric(bld["مساحت (مترمربع)"], errors="coerce").fillna(0)
bld["floors"] = pd.to_numeric(bld["طبقات"], errors="coerce").fillna(1).clip(lower=1)
bld["unit80"] = (bld["area"] * bld["floors"] / 80.0).clip(lower=0.5)
bld["unit60"] = (bld["area"] * bld["floors"] / 60.0).clip(lower=0.5)
bld["unit100"] = (bld["area"] * bld["floors"] / 100.0).clip(lower=0.5)
bld["hh"] = pd.to_numeric(bld.get("تعداد خانوار"), errors="coerce").fillna(1).clip(lower=0.1)
bld["zone"] = bld["ناحیه"].fillna("").astype(str)
bld["mahalle"] = bld["محله"].fillna("").astype(str)

X = ((bld["lon"] - minx) * M_LON).to_numpy()
Y = ((bld["lat"] - miny) * M_LAT).to_numpy()
N = len(bld)

ZONES = list(popest["ناحیه"])
TARGET = dict(zip(popest["ناحیه"], popest["برآورد جمعیت"].astype(float)))

# ---------- facilities ----------
SUBCAT = master["زیردسته (فارسی)"].fillna("").astype(str)
CAT = master["دسته یکپارچه"].fillna("").astype(str)
FAC = {
    "پارک": master[SUBCAT == "پارک"],
    "مدرسه": master[CAT == "اموزش"],
    "مرکز درمانی": master[CAT == "درمان"],
}
BUFFER = {"پارک": 500, "مدرسه": 800, "مرکز درمانی": 1000}
# Canonical definition of "coverage" used everywhere in this project:
# share of district population (allocated to buildings by area*floors/80,
# calibrated to the official zone totals) that lives within R metres
# (straight-line) of the nearest facility point of the given service.
# Park facilities = 130 OSM leisure=park points.
COVERAGE_DEFINITION = (
    "پوشش = سهم جمعیت منطقه (پخش‌شده روی ساختمان‌ها با وزن مساحت×طبقات÷۸۰، "
    "کالیبره‌شده به جمعیت رسمی نواحی) که در فاصله خط مستقیم حداکثر R متر از "
    "نزدیک‌ترین نقطهٔ خدمت (برای پارک: ۱۳۰ نقطهٔ OSM از نوع leisure=park) قرار دارد."
)
fac_xy = {}
for k, df in FAC.items():
    fac_xy[k] = np.column_stack([
        (pd.to_numeric(df["طول جغرافیایی"], errors="coerce") - minx).to_numpy() * M_LON,
        (pd.to_numeric(df["عرض جغرافیایی"], errors="coerce") - miny).to_numpy() * M_LAT,
    ]).astype(float)
    bad = np.isnan(fac_xy[k]).any(axis=1)
    fac_xy[k] = fac_xy[k][~bad]

print("facilities:", {k: len(v) for k, v in fac_xy.items()}, "buildings:", N)


def nearest_dist(fxy):
    """minimum distance (m) from each building to any facility of this type"""
    if len(fxy) == 0:
        return np.full(N, 1e9)
    out = np.full(N, 1e9)
    step = 2000
    for i in range(0, N, step):
        d = np.hypot(X[i:i + step, None] - fxy[None, :, 0],
                     Y[i:i + step, None] - fxy[None, :, 1])
        out[i:i + step] = d.min(axis=1)
    return out


DIST = {k: nearest_dist(v) for k, v in fac_xy.items()}


def allocate(weight_col, only_osm=False, jitter_sigma=0.0, rng=None):
    """population per building, calibrated to the official zone totals"""
    w = bld[weight_col].to_numpy(dtype=float).copy()
    if only_osm:
        w = np.where(bld["منبع"].astype(str).str.upper().str.contains("OSM"), w, 0.0)
    if jitter_sigma > 0:
        w = w * rng.lognormal(0.0, jitter_sigma, size=N)
    pop = np.zeros(N)
    for z, target in TARGET.items():
        mask = (bld["zone"] == z).to_numpy()
        s = w[mask].sum()
        if s > 0:
            pop[mask] = w[mask] / s * target
    return pop


def coverage(pop, service, buffer=None):
    buf = buffer if buffer else BUFFER[service]
    inside = DIST[service] <= buf
    total = pop.sum()
    return float(pop[inside].sum()), (float(pop[inside].sum() / total * 100) if total else 0.0)


# ============================================================
# 1. Sensitivity: how much does coverage move when assumptions change
# ============================================================
SCEN = [
    ("پایه (مساحت×طبقات ÷ ۸۰)", dict(weight_col="unit80")),
    ("تراکم خانوار (واحد ۶۰ متری)", dict(weight_col="unit60")),
    ("واحد بزرگ (۱۰۰ متری)", dict(weight_col="unit100")),
    ("توزیع یکنواخت بین ساختمان‌ها", dict(weight_col="ones")),
    ("فقط ساختمان‌های OSM", dict(weight_col="unit80", only_osm=True)),
    ("خانوار مصنوعی", dict(weight_col="hh")),
]
bld["ones"] = 1.0

rows = []
for label, kw in SCEN:
    pop = allocate(**kw)
    for svc in FAC:
        for buf in [300, 500, 700, 800, 1000]:
            covered, pct = coverage(pop, svc, buf)
            rows.append({"سناریو": label, "خدمت": svc, "شعاع (متر)": buf,
                         "جمعیت پوشش‌داده": int(round(covered)),
                         "درصد پوشش": round(pct, 1)})
sens = pd.DataFrame(rows)
sens.to_csv(f"{OUT}/sensitivity_coverage.csv", index=False, encoding="utf-8-sig")

# Monte Carlo: 300 draws of +-30% noise on building weights
rng = np.random.default_rng(7)
mc = {svc: [] for svc in FAC}
for _ in range(300):
    pop = allocate("unit80", jitter_sigma=0.30, rng=rng)
    for svc in FAC:
        mc[svc].append(coverage(pop, svc)[1])
mc_rows = []
for svc, vals in mc.items():
    v = np.array(vals)
    mc_rows.append({"خدمت": svc, "شعاع (متر)": BUFFER[svc],
                    "کمینه": round(v.min(), 1), "صدک ۵": round(np.percentile(v, 5), 1),
                    "میانه": round(np.median(v), 1), "صدک ۹۵": round(np.percentile(v, 95), 1),
                    "بیشینه": round(v.max(), 1), "انحراف معیار": round(v.std(), 2)})
mc_df = pd.DataFrame(mc_rows)
mc_df.to_csv(f"{OUT}/sensitivity_mc.csv", index=False, encoding="utf-8-sig")

base_pop = allocate("unit80")
summary = {}
for svc in FAC:
    sel = sens[(sens["خدمت"] == svc) & (sens["شعاع (متر)"] == BUFFER[svc])]
    base_pct = round(coverage(base_pop, svc)[1], 1)
    summary[svc] = {
        "شعاع (متر)": BUFFER[svc],
        "پایه (درصد)": base_pct,
        "کمینه سناریوها (درصد)": float(sel["درصد پوشش"].min()),
        "بیشینه سناریوها (درصد)": float(sel["درصد پوشش"].max()),
        "بازه مونته‌کارلو (صدک ۵ تا ۹۵)": [
            float(mc_df.loc[mc_df["خدمت"] == svc, "صدک ۵"].iloc[0]),
            float(mc_df.loc[mc_df["خدمت"] == svc, "صدک ۹۵"].iloc[0])],
    }
summary["_definition"] = COVERAGE_DEFINITION
json.dump(summary, open(f"{OUT}/sensitivity_summary.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("sensitivity done", summary)

# ============================================================
# 2. Optimal siting: where one new facility adds the most coverage
# ============================================================
CELL = 200.0
cand_xy, cand_ll = [], []
ix_max = int((maxx - minx) * M_LON // CELL) + 1
iy_max = int((maxy - miny) * M_LAT // CELL) + 1
for iy in range(iy_max):
    for ix in range(ix_max):
        cx, cy = (ix + 0.5) * CELL, (iy + 0.5) * CELL
        lon, lat = minx + cx / M_LON, miny + cy / M_LAT
        if DISTRICT.contains(Point(lon, lat)):
            cand_xy.append((cx, cy))
            cand_ll.append((lon, lat))
cand_xy = np.array(cand_xy)

sit_rows = []
for svc in FAC:
    buf = BUFFER[svc]
    covered = DIST[svc] <= buf
    existing = fac_xy[svc]
    # keep candidates away from existing facilities so the new site is not redundant
    if len(existing):
        d_ex = np.hypot(cand_xy[:, None, 0] - existing[None, :, 0],
                        cand_xy[:, None, 1] - existing[None, :, 1]).min(axis=1)
    else:
        d_ex = np.full(len(cand_xy), 1e9)
    ok = d_ex >= buf * 0.5
    base_covered_pop = float(base_pop[covered].sum())
    for rank in range(1, 4):
        best, best_add = None, -1.0
        for ci in np.where(ok)[0]:
            d = np.hypot(X - cand_xy[ci, 0], Y - cand_xy[ci, 1])
            newly = float(base_pop[(d <= buf) & ~covered].sum())
            if newly > best_add:
                best_add, best = newly, ci
        if best is None or best_add <= 0:
            break
        d = np.hypot(X - cand_xy[best, 0], Y - cand_xy[best, 1])
        covered = covered | (d <= buf)
        ok[best] = False
        lon, lat = cand_ll[best]
        zone = bld.loc[np.argmin(np.hypot(X - cand_xy[best, 0], Y - cand_xy[best, 1])), "zone"]
        sit_rows.append({
            "خدمت": svc, "رتبه": rank,
            "عرض جغرافیایی": round(lat, 6), "طول جغرافیایی": round(lon, 6),
            "ناحیه پیشنهادی": zone,
            "جمعیت تازه پوشش‌داده": int(round(best_add)),
            "افزایش درصد پوشش": round(best_add / base_pop.sum() * 100, 1),
            "درصد پوشش پس از احداث": round(float(base_pop[covered].sum()) / base_pop.sum() * 100, 1),
        })
sit_df = pd.DataFrame(sit_rows)
sit_df.to_csv(f"{OUT}/optimal_siting.csv", index=False, encoding="utf-8-sig")
print("optimal siting:\n", sit_df.to_string())

# ============================================================
# 3. Barriers: highways / rail between people and services
# ============================================================
def to_xy(c):
    return ((c[0] - minx) * M_LON, (c[1] - miny) * M_LAT)


feats = [json.loads(l) for l in open("data/raw/features.jsonl", encoding="utf-8")]
BARRIER_HW = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link"}
barrier_lines = []
for r in feats:
    t = r["tags"]
    if r["geom_type"] != "LineString":
        continue
    hw = t.get("highway", "")
    rail = t.get("railway", "")
    if hw in BARRIER_HW or rail in ("rail", "light_rail", "subway"):
        coords = [to_xy(c) for c in r["coords"]]
        if len(coords) >= 2:
            barrier_lines.append(LineString(coords))
barrier_union = prep(unary_union(barrier_lines))
print("barrier lines:", len(barrier_lines))

# facility nearest point per building
nearest_pt = {}
for svc, fxy in fac_xy.items():
    d = np.hypot(X[:, None] - fxy[None, :, 0], Y[:, None] - fxy[None, :, 1])
    idx = d.argmin(axis=1)
    nearest_pt[svc] = fxy[idx]

cross = {svc: np.zeros(N, dtype=bool) for svc in FAC}
for svc in FAC:
    pts = nearest_pt[svc]
    for i in range(N):
        line = LineString([(X[i], Y[i]), (pts[i, 0], pts[i, 1])])
        if barrier_union.intersects(line):
            cross[svc][i] = True

bld["zone_or_mahalle"] = bld["zone"]
bar_rows = []
for name, mask in [(z, (bld["zone"] == z).to_numpy()) for z in ZONES]:
    row = {"ناحیه": name, "جمعیت": int(round(base_pop[mask].sum()))}
    for svc in FAC:
        share = base_pop[mask & cross[svc]].sum() / max(base_pop[mask].sum(), 1) * 100
        row[f"عبور از سد تا {svc} (درصد جمعیت)"] = round(share, 1)
    bar_rows.append(row)
bar_df = pd.DataFrame(bar_rows)
bar_df.to_csv(f"{OUT}/barriers_crossing.csv", index=False, encoding="utf-8-sig")
print("barriers:\n", bar_df.to_string())

# walk isolation: buildings far from any footway/pedestrian way
WALK_HW = {"footway", "pedestrian", "path", "steps", "living_street", "cycleway",
           "residential", "service", "unclassified", "track"}
walk_lines = []
for r in feats:
    if r["geom_type"] != "LineString":
        continue
    if r["tags"].get("highway") in WALK_HW:
        coords = [to_xy(c) for c in r["coords"]]
        if len(coords) >= 2:
            walk_lines.append(LineString(coords))
walk_union = unary_union(walk_lines)
from shapely.strtree import STRtree
tree = STRtree(walk_lines)
bpts = [Point(X[i], Y[i]) for i in range(N)]
isolation = []
for i, p in enumerate(bpts):
    near = tree.query(p.buffer(80))
    dmin = min((walk_lines[j].distance(p) for j in near), default=float("inf"))
    isolation.append(dmin)
bld["فاصله تا پیاده‌رو (متر)"] = [round(d, 1) if d < 1e8 else "" for d in isolation]
iso = np.array([d > 80 for d in isolation])
iso_rows = []
for z in ZONES:
    mask = (bld["zone"] == z).to_numpy()
    iso_rows.append({"ناحیه": z,
                     "ساختمان": int(mask.sum()),
                     "ساختمان دور از پیاده‌رو (>۸۰ متر)": int((mask & iso).sum()),
                     "سهم (درصد)": round((mask & iso).sum() / max(mask.sum(), 1) * 100, 1),
                     "جمعیت در جیب منزوی": int(round(base_pop[mask & iso].sum()))})
iso_df = pd.DataFrame(iso_rows)
iso_df.to_csv(f"{OUT}/walk_isolation.csv", index=False, encoding="utf-8-sig")
print("isolation:\n", iso_df.to_string())

# ============================================================
# 4. Composite priority index per ناحیه
# ============================================================
prio = []
for z in ZONES:
    mask = (bld["zone"] == z).to_numpy()
    popz = base_pop[mask].sum()
    row = {"ناحیه": z, "جمعیت": int(round(popz))}
    for svc in FAC:
        inside = (DIST[svc] <= BUFFER[svc]) & mask
        row[f"پوشش {svc} (درصد)"] = round(base_pop[inside].sum() / max(popz, 1) * 100, 1)
    svc_count = 0
    for cat in ("درمان", "اموزش", "ورزش و تفریح", "خرید روزمره"):
        svc_count += int((CAT == cat).sum() and ((master[CAT == cat]["ناحیه"] == z).sum()))
    row["خدمات به ازای ۱۰ هزار نفر"] = round(svc_count / max(popz, 1) * 10000, 1)
    row["میانگین فاصله تا خدمات (متر)"] = int(round(np.mean([DIST[s][mask].mean() for s in FAC])))
    prio.append(row)
p = pd.DataFrame(prio)

def norm(s, invert=False):
    v = (s - s.min()) / (s.max() - s.min() + 1e-9)
    return 1 - v if invert else v

p["امتیاز پوشش"] = (p[[f"پوشش {s} (درصد)" for s in FAC]].mean(axis=1))
p["شاخص اولویت (0-100)"] = (norm(p["امتیاز پوشش"]) * 40
                          + norm(p["خدمات به ازای ۱۰ هزار نفر"]) * 30
                          + norm(p["میانگین فاصله تا خدمات (متر)"], invert=True) * 30).round(1)
p["رتبه (1=بدترین)"] = p["شاخص اولویت (0-100)"].rank(ascending=True, method="min").astype(int)
p = p.sort_values("رتبه (1=بدترین)")
p.to_csv(f"{OUT}/priority_index.csv", index=False, encoding="utf-8-sig")
print("priority:\n", p.to_string())

# ============================================================
# 5. Excel + short report
# ============================================================
import openpyxl
from openpyxl.utils.dataframe import dataframe_to_rows
wb = openpyxl.load_workbook(f"{OUT}/district16_dataset.xlsx")
sheets = {
    "حساسیت پوشش": sens,
    "عدم قطعیت": mc_df,
    "مکان بهینه": sit_df,
    "سدهای عبور": bar_df,
    "انزوای پیاده": iso_df,
    "اولویت نواحی": p,
}
for name, df in sheets.items():
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(name)
    for row in dataframe_to_rows(df, index=False, header=True):
        ws.append(row)
wb.save(f"{OUT}/district16_dataset.xlsx")
print("excel sheets:", len(wb.sheetnames))

def md_table(df):
    cols = list(df.columns)
    out = ["| " + " | ".join(str(c) for c in cols) + " |",
           "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
    return "\n".join(out)

rep = ["# تحلیل عدم‌قطعیت، سناریوی مکانیابی و اولویت‌بندی — منطقه ۱۶ تهران", "",
       "همه اعداد از همان خط لوله OSM + Overture می‌آیند. مقادیر «سناریو» فرض‌اند، نه اندازه‌گیری.", "",
       "## ۱. بازه پوشش وقتی فرض‌ها تغییر می‌کنند", "",
       "فرض پایه: جمعیت هر ناحیه با وزن «مساحت × طبقات ÷ ۸۰» روی ساختمان‌ها پخش می‌شود.", "",
       md_table(pd.DataFrame([{"خدمت": k, "شعاع (متر)": v["شعاع (متر)"],
                               "پایه (درصد)": v["پایه (درصد)"],
                               "کمینه سناریو": v["کمینه سناریوها (درصد)"],
                               "بیشینه سناریو": v["بیشینه سناریوها (درصد)"],
                               "بازه مونته‌کارلو ۹۰٪": f'{v["بازه مونته‌کارلو (صدک ۵ تا ۹۵)"][0]}–{v["بازه مونته‌کارلو (صدک ۵ تا ۹۵)"][1]}'}
                                                             for k, v in summary.items() if isinstance(v, dict)])), "",
       "شش سناریو بررسی شد: پایه، واحد ۶۰ متری، واحد ۱۰۰ متری، توزیع یکنواخت، فقط ساختمان‌های OSM، خانوار مصنوعی.",
       "در مونته‌کارلو ۳۰۰ بار وزن هر ساختمان ±۳۰٪ نوسان گرفت.", "",
       "### تعریف واحد «پوشش» (یکسان برای همه تحلیل‌ها)", "",
       COVERAGE_DEFINITION, "",
       "همین تعریف در «شاخص اولویت» و «مکان بهینه» نیز به‌کار رفته است؛ قبلاً در متون مختلف "
       "عبارت «پوشش» بدون تعریف استفاده می‌شد که باعث اختلاف می‌شد.", "",
       "### یادداشت دربارهٔ عدد ۲۸٫۹٪", "",
       "در این مخزن هیچ محاسبه‌ای برای «پوشش پارک» عدد ۲۸٫۹٪ نمی‌دهد. تنها ۲۸٫۹ در داده‌ها "
       "مقدار «POI به ازای ۱۰ هزار نفر» برای ناحیه ۵ است، نه پوشش پارک. بنابراین ۸۴٫۹٪ (پوشش "
       "جمعیتی با تعریف بالا) و ۲۸٫۹ (POI سرانهٔ ناحیه ۵) دو معیار متفاوت‌اند و نباید با هم "
       "مقایسه شوند.", "",
       "### مقایسه با تعاریف سخت‌گیرانه‌تر (برای شفافیت)", "",
       md_table(pd.DataFrame([
           {"تعریف": "خط مستقیم تا نقطهٔ پارک (تعریف یکسان بالا)", "شعاع (متر)": 500, "پوشش (درصد)": 84.9},
           {"تعریف": "مسیر پیادهٔ واقعی (شبکهٔ معابر)", "شعاع (متر)": 500, "پوشش (درصد)": 43.8},
           {"تعریف": "فقط پارک‌های بزرگ (≥ ۳ هکتار)", "شعاع (متر)": 500, "پوشش (درصد)": 26.4},
           {"تعریف": "خط مستقیم تا نقطهٔ پارک بدون عبور از بزرگراه/ریل", "شعاع (متر)": 500, "پوشش (درصد)": 64.9},
       ])), "",
       "## ۲. کجا یک مرکز جدید بیشترین پوشش را اضافه می‌کند", "",
       md_table(sit_df), "",
       "شرط: نقطه پیشنهادی دست‌کم نصف شعاع از مراکز موجود همان خدمت فاصله دارد.", "",
       "## ۳. سدهای عبور (بزرگراه و ریل) و جیب‌های منزوی", "",
       md_table(bar_df), "",
       "«عبور از سد» یعنی خط مستقیم خانه تا نزدیک‌ترین خدمت، یک بزرگراه یا خط ریل را قطع می‌کند.", "",
       md_table(iso_df), "",
       "«جیب منزوی» یعنی ساختمان بیش از ۸۰ متر از هر معبر پیاده فاصله دارد.", "",
       "## ۴. جدول اولویت نواحی", "",
       md_table(p), "",
       "شاخص = ۴۰٪ پوشش میانگین + ۳۰٪ خدمات سرانه + ۳۰٪ نزدیکی. رتبه ۱ بدترین است.", "",
       "## محدودیت", "",
       "- وزن‌های سناریوها فرض‌اند؛ داده واقعی خانوار در دسترس نیست.",
       "- تحلیل سنی انجام نشد؛ جدول سنی سرشماری برای این منطقه در پروژه نیست.",
       "- خط مستقیم جای مسیر واقعی شبکه را می‌گیرد؛ سد فقط تقریبی است.",
       "- پارک به صورت نقطه (مرکز/نقطهٔ OSM) در نظر گرفته شده، نه کل پهنه؛ برای "
       "مقایسهٔ سخت‌گیرانه‌تر به بخش «مقایسه با تعاریف سخت‌گیرانه‌تر» مراجعه کنید.",
       "- فاصله تا نزدیک‌ترین مرکز همان خدمت سنجیده می‌شود، نه کیفیت یا ظرفیت آن.",
       ]
open(f"{OUT}/report_decision_fa.md", "w", encoding="utf-8").write("\n".join(rep))
print("ALL DONE")
