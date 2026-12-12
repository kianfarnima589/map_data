"""Follow-up analytics: synthetic household population + night-time accessibility."""
import json, math, os, random
import numpy as np
import pandas as pd
from collections import Counter, defaultdict

OUT = "output"

# ---------- load ----------
master = pd.read_csv(f"{OUT}/master_places.csv", encoding="utf-8-sig")
bld = pd.read_csv(f"{OUT}/buildings.csv", encoding="utf-8-sig")
pop = pd.read_csv(f"{OUT}/population_estimates.csv", encoding="utf-8-sig")
subs_geo = json.load(open(f"{OUT}/subdistricts.geojson", encoding="utf-8"))
nh_poly = {}
for f in subs_geo["features"]:
    if f["properties"]["subtype"] == "microhood":
        from shapely.geometry import shape
        nh_poly[f["properties"]["name"]] = shape(f["geometry"])

def assign_nahiye(lon, lat):
    from shapely.geometry import Point
    p = Point(lon, lat)
    for name, g in nh_poly.items():
        if g.contains(p):
            return name
    best, bd = None, 1e9
    for name, g in nh_poly.items():
        d = g.distance(p)
        if d < bd:
            bd, best = d, name
    return best

pop_by_nah = dict(zip(pop["ناحیه"], pop["برآورد جمعیت"]))

# ============================================================
# A. Synthetic household population
# ============================================================
for _c in ["واحد مسکونی تخمینی", "جمعیت مصنوعی خانوار", "تعداد خانوار"]:
    if _c in bld.columns:
        bld = bld.drop(columns=[_c])
bld["مساحت (مترمربع)"] = pd.to_numeric(bld["مساحت (مترمربع)"], errors="coerce").fillna(0)
bld["طبقات"] = pd.to_numeric(bld["طبقات"], errors="coerce").fillna(1).clip(lower=1)
bld["واحد مسکونی تخمینی"] = (bld["مساحت (مترمربع)"] * bld["طبقات"] / 80.0).clip(lower=0.5)

# household size distribution (mean ~4.7)
size_choices = np.array([1, 2, 3, 4, 5, 6, 7, 8])
size_weights = np.array([0.05, 0.10, 0.15, 0.20, 0.20, 0.15, 0.10, 0.05])
size_weights = size_weights / size_weights.sum()

rng = np.random.default_rng(42)
households = []  # list of dicts
hh_counter = 0
for idx, row in bld.iterrows():
    nah = row["ناحیه"]
    if pd.isna(nah) or str(nah).strip() == "":
        nah = assign_nahiye(row["طول جغرافیایی"], row["عرض جغرافیایی"])
        bld.loc[idx, "ناحیه"] = nah
    units = float(row["واحد مسکونی تخمینی"])
    n_hh = max(1, int(round(units))) if units > 0 else 0
    # node buildings with zero area still get 0.5 -> 1 household
    if n_hh < 1:
        n_hh = 1
    for _ in range(n_hh):
        hh_counter += 1
        size = int(rng.choice(size_choices, p=size_weights))
        households.append({
            "household_id": f"HH-{hh_counter:06d}",
            "building_osm_id": row["osm_id"],
            "ناحیه": nah,
            "محله": row.get("محله", ""),
            "عرض جغرافیایی": row["عرض جغرافیایی"],
            "طول جغرافیایی": row["طول جغرافیایی"],
            "تعداد اعضا": size,
        })

hh_df = pd.DataFrame(households)

# calibrate per ناحیه to target population (vectorized)
sizes = hh_df["تعداد اعضا"].to_numpy().copy()
nah_arr = hh_df["ناحیه"].to_numpy()
for nah, target in pop_by_nah.items():
    idxs = np.where(nah_arr == nah)[0]
    if len(idxs) == 0:
        continue
    current = int(sizes[idxs].sum())
    deficit = int(target) - current
    if deficit > 0:
        chosen = rng.choice(idxs, size=deficit, replace=True)
        np.add.at(sizes, chosen, 1)
    elif deficit < 0:
        # remove from households with size>1, in chunks
        rem = -deficit
        safety = 0
        while rem > 0 and safety < 1000:
            safety += 1
            cand = idxs[sizes[idxs] > 1]
            if len(cand) == 0:
                break
            take = min(rem, len(cand))
            chosen = rng.choice(cand, size=take, replace=False)
            np.add.at(sizes, chosen, -1)
            rem -= take
hh_df["تعداد اعضا"] = sizes

hh_df.to_csv(f"{OUT}/synthetic_households.csv", index=False, encoding="utf-8-sig")

# aggregate back to buildings
synth_pop = hh_df.groupby("building_osm_id")["تعداد اعضا"].sum()
synth_hhcount = hh_df.groupby("building_osm_id").size()
bld["جمعیت مصنوعی خانوار"] = bld["osm_id"].map(synth_pop).fillna(0).round(1)
bld["تعداد خانوار"] = bld["osm_id"].map(synth_hhcount).fillna(0).astype(int)

# update buildings.csv
bld.to_csv(f"{OUT}/buildings.csv", index=False, encoding="utf-8-sig")

# building_population.csv with synthetic columns
bp = pd.read_csv(f"{OUT}/building_population.csv", encoding="utf-8-sig")
for _c in ["جمعیت مصنوعی خانوار", "تعداد خانوار", "واحد مسکونی تخمینی"]:
    if _c in bp.columns:
        bp = bp.drop(columns=[_c])
# merge synthetic onto bp by osm_id
bp = bp.merge(bld[["osm_id", "جمعیت مصنوعی خانوار", "تعداد خانوار"]], on="osm_id", how="left")
bp["جمعیت مصنوعی خانوار"] = bp["جمعیت مصنوعی خانوار"].fillna(0).round(1)
bp["تعداد خانوار"] = bp["تعداد خانوار"].fillna(0).astype(int)
bp.to_csv(f"{OUT}/building_population.csv", index=False, encoding="utf-8-sig")
print("synthetic households:", len(hh_df), "total pop:", int(hh_df["تعداد اعضا"].sum()))

# ============================================================
# B. Night-time accessibility
# ============================================================
NORM_CAT = {"بهداشت و درمان": "درمان", "تفریح و ورزش": "ورزش و تفریح"}
master["دسته یکپارچه"] = master["دسته یکپارچه"].replace(NORM_CAT)

def parse_hours(row):
    s = row.get("ساعت شروع"); e = row.get("ساعت پایان")
    if not (isinstance(s, str) and s.strip() and isinstance(e, str) and e.strip()):
        return None
    try:
        h1 = int(s.split(":")[0]); h2 = int(e.split(":")[0])
    except Exception:
        try:
            def fa2en(x):
                return x.replace("۰","0").replace("۱","1").replace("۲","2").replace("۳","3").replace("۴","4").replace("۵","5").replace("۶","6").replace("۷","7").replace("۸","8").replace("۹","9")
            h1 = int(fa2en(s).split(":")[0]); h2 = int(fa2en(e).split(":")[0])
        except Exception:
            return None
    hours = set()
    if h2 <= h1:
        h2 += 24
    for h in range(h1, min(h2, h1 + 24)):
        hours.add(h % 24)
    return hours if hours else None

master["hours_set"] = master.apply(parse_hours, axis=1)

def known_night(hours):
    if hours is None:
        return False
    return bool(hours & {20, 21, 22, 23})

def heuristic_night(row):
    cat = str(row.get("دسته یکپارچه", ""))
    hours_txt = str(row.get("ساعت کاری", ""))
    if "24" in hours_txt or "شبانه" in hours_txt:
        return True
    if cat in {"حمل‌ونقل", "اضطراری", "خدمات خودرو", "گردشگری و اقامت"}:
        return True
    if cat in {"درمان", "بهداشت و درمان"}:
        return True
    if cat in {"خوراک و نوشیدنی"}:
        return True
    return False

master["باز شبانه (مشخص)"] = master["hours_set"].apply(known_night)
# heuristic-only places are estimates (not confirmed by opening hours)
master["تخمینی (شبانه)"] = master.apply(
    lambda r: (not bool(r["باز شبانه (مشخص)"])) and heuristic_night(r), axis=1)
master["باز شبانه (تخمینی)"] = master["باز شبانه (مشخص)"] | master["تخمینی (شبانه)"]

# ensure group column
if "گروه خدمت" not in master.columns:
    SERVICE_GROUPS = {"درمان": ["درمان"], "اموزش": ["اموزش"], "ورزش": ["ورزش و تفریح"],
                      "خرید روزمره": ["خرید روزمره"], "حمل‌ونقل": ["حمل‌ونقل"]}
    def group_of(c):
        for g, ks in SERVICE_GROUPS.items():
            if c in ks:
                return g
        return None
    master["گروه خدمت"] = master["دسته یکپارچه"].map(group_of)

# night service points rely on KNOWN opening hours only
night_pts = []
for r in master.to_dict("records"):
    if r.get("باز شبانه (مشخص)"):
        night_pts.append((r["طول جغرافیایی"], r["عرض جغرافیایی"], r["ناحیه"], r.get("گروه خدمت")))

centroids = {}
for name, g in nh_poly.items():
    c = g.representative_point()
    centroids[name] = (c.x, c.y)

night_rows = []
for name in sorted(nh_poly.keys()):
    cx, cy = centroids[name]
    pts = [p for p in night_pts if p[2] == name]
    known_count = len(pts)
    est_count = int(sum(1 for r in master.to_dict("records")
                      if r["ناحیه"] == name and r.get("تخمینی (شبانه)")))
    if pts:
        dmin = min(math.hypot((p[0]-cx)*90000, (p[1]-cy)*111000) for p in pts)
    else:
        dmin = 9999
    group_counts = {}
    for g in ["درمان", "اموزش", "ورزش", "خرید روزمره", "حمل‌ونقل"]:
        group_counts[g] = sum(1 for p in pts if p[3] == g)
    row = {"ناحیه": name, "خدمات شبانه (مشخص)": known_count,
           "خدمات شبانه (تخمینی)": est_count,
           "نزدیک‌ترین خدمت شبانه (متر)": round(dmin) if dmin < 9999 else ""}
    row.update({f"شبانه {g}": group_counts[g] for g in group_counts})
    night_rows.append(row)

night_df = pd.DataFrame(night_rows)
night_df.to_csv(f"{OUT}/night_accessibility.csv", index=False, encoding="utf-8-sig")

# night hourly counts: known opening hours only (no estimated overstatement)
hourly_night = []
for name in sorted(nh_poly.keys()):
    sub = master[master["ناحیه"] == name]
    for hour in [20, 21, 22, 23]:
        open_known = sum(1 for r in sub.to_dict("records")
                        if r["hours_set"] is not None and hour in r["hours_set"])
        hourly_night.append({"ناحیه": name, "ساعت": hour,
                             "باز (مشخص)": open_known})
night_hourly_df = pd.DataFrame(hourly_night)
night_hourly_df.to_csv(f"{OUT}/night_hourly.csv", index=False, encoding="utf-8-sig")

# night equity score relies on known opening hours
pop_map = dict(zip(pop["ناحیه"], pop["برآورد جمعیت"]))
ne = night_df.copy()
ne["جمعیت"] = ne["ناحیه"].map(pop_map)
ne["خدمات به ازای ۱۰ هزار نفر (شبانه)"] = (ne["خدمات شبانه (مشخص)"] / ne["جمعیت"].clip(lower=1) * 10000).round(1)
pc = ne["خدمات به ازای ۱۰ هزار نفر (شبانه)"]
pc_norm = (pc - pc.min()) / (pc.max() - pc.min() + 1e-9)
dist = ne["نزدیک‌ترین خدمت شبانه (متر)"].replace("", 9999).astype(float)
dist_norm = (dist - dist.min()) / (dist.max() - dist.min() + 1e-9)
ne["شاخص عدالت شبانه (0-100)"] = (pc_norm * 50 + (1 - dist_norm) * 50).round(1)
ne["اولویت شبانه (1=بدترین)"] = ne["شاخص عدالت شبانه (0-100)"].rank(ascending=True, method="min").astype(int)
ne = ne.sort_values("اولویت شبانه (1=بدترین)")
ne.to_csv(f"{OUT}/night_equity.csv", index=False, encoding="utf-8-sig")

# write master (drop helper columns)
master_out = master.drop(columns=["hours_set", "گروه خدمت"], errors="ignore")
master_out.to_csv(f"{OUT}/master_places.csv", index=False, encoding="utf-8-sig")

# ============================================================
# Update Excel
# ============================================================
import openpyxl
from openpyxl.utils.dataframe import dataframe_to_rows
wb = openpyxl.load_workbook(f"{OUT}/district16_dataset.xlsx")
new_sheets = {
    "خانوار خلاصه": pd.DataFrame([{"ناحیه": n,
                                    "جمعیت": int(pop_by_nah[n]),
                                    "خانوار": int((hh_df[hh_df["ناحیه"]==n]).shape[0]),
                                    "میانگین اعضا": round(hh_df[hh_df["ناحیه"]==n]["تعداد اعضا"].mean(), 2)} for n in pop_by_nah]),
    "دسترسی شبانه": night_df,
    "عدالت شبانه": ne,
    "شبانه ساعتی": night_hourly_df,
}
for name, df in new_sheets.items():
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(name)
    for row in dataframe_to_rows(df, index=False, header=True):
        ws.append(row)
wb.save(f"{OUT}/district16_dataset.xlsx")
print("night known:", int(master["باز شبانه (مشخص)"].sum()),
      "heuristic estimates:", int(master["تخمینی (شبانه)"].sum()))
print("ALL DONE")
