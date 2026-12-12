"""Deepen the dataset: boundary validation, POI-building join, taxonomy,
contact normalisation, opening hours, confidence, metro GTFS, road quality,
accessibility and population estimates."""
import json
import math
import re
from collections import Counter, defaultdict

import pandas as pd
from shapely import wkt
from shapely.geometry import Point, Polygon, shape
from shapely.strtree import STRtree

OUT = "output"
DISTRICT = wkt.loads(open("data/district16.wkt").read())
subs = json.load(open(f"{OUT}/subdistricts.geojson", encoding="utf-8"))["features"]

pois = pd.read_csv(f"{OUT}/pois.csv")
bld = pd.read_csv(f"{OUT}/buildings.csv")
roads = pd.read_csv(f"{OUT}/streets.csv")
tr = pd.read_csv(f"{OUT}/transport.csv")

# ---------------------------------------------------------------- 1. boundary
divs = json.load(open("data/overture_divisions.json", encoding="utf-8"))
ov_dist = next((wkt.loads(d["wkt"]) for d in divs
                if d["name"] == "منطقه ۱۶ شهر تهران" and d["subtype"] == "macrohood"), None)
boundary = {"osm_area_km2": round(DISTRICT.area * 111.32 * 111.32 * 0.81, 3),
            "official_area_km2": 16.51, "official_population_2016": 268406,
            "official_nahiya": 6, "official_mahalle": 9}
if ov_dist is not None:
    inter = DISTRICT.intersection(ov_dist).area
    union = DISTRICT.union(ov_dist).area
    boundary.update({
        "overture_area_km2": round(ov_dist.area * 111.32 * 111.32 * 0.81, 3),
        "agreement_iou": round(inter / union * 100, 2),
        "symmetric_difference_km2": round((union - inter) * 111.32 * 111.32 * 0.81, 3),
        "max_deviation_m": round(ov_dist.boundary.hausdorff_distance(DISTRICT.boundary) * 111320, 0),
    })
    # objects that fall on different sides
    pts = [Point(x, y) for x, y in zip(pois["طول جغرافیایی"], pois["عرض جغرافیایی"])]
    inside_ov = [ov_dist.contains(p) for p in pts]
    inside_os = [DISTRICT.contains(p) for p in pts]
    boundary["pois_only_in_osm"] = sum(1 for a, b in zip(inside_os, inside_ov) if a and not b)
    boundary["pois_only_in_overture"] = sum(1 for a, b in zip(inside_os, inside_ov) if b and not a)
json.dump(boundary, open(f"{OUT}/boundary_validation.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

# ---------------------------------------------------------- 2. buildings index
bpolys, bmeta = [], []
for r in bld.itertuples():
    pass
osm_b = {}
for line in open("data/raw/features.jsonl", encoding="utf-8"):
    r = json.loads(line)
    if "building" not in r["tags"] or r["geom_type"] != "Polygon":
        continue
    try:
        osm_b[r["osm"]] = Polygon(r["coords"])
    except Exception:
        pass
for r in bld.itertuples():
    if r.منبع == "OSM":
        g = osm_b.get(r.osm_id)
        if g is not None:
            bpolys.append(g)
            bmeta.append((r.osm_id, None, None, None))
try:
    gj = json.load(open(f"{OUT}/buildings.geojson", encoding="utf-8"))["features"]
except Exception:
    gj = []
for f in gj:
    try:
        bpolys.append(shape(f["geometry"]))
        bmeta.append((f["properties"]["id"], None, None, None))
    except Exception:
        pass
print("building polygons:", len(bpolys))
tree = STRtree(bpolys)

# building attributes lookup by id (area, floors) from CSV
bld_by_id = {}
for r in bld.to_dict("records"):
    bld_by_id[str(r["osm_id"])] = (r["مساحت (مترمربع)"], r["طبقات"])


def nearest_building(lon, lat):
    p = Point(lon, lat)
    idx = tree.nearest(p)
    g = bpolys[idx]
    d = g.distance(p) * 111320
    if d > 40:
        return None
    bid = bmeta[idx][0]
    inside = g.contains(p) or g.buffer(0).contains(p)
    area_csv, floors = bld_by_id.get(str(bid), (None, None))
    area = area_csv if pd.notna(area_csv) else round(g.area * 111320 * 111320 * 0.81)
    return bid, round(d, 1), area, inside, floors


# ------------------------------------------------- 3. taxonomy (unified tree)
TAX = {
    "اموزش": ["school", "university", "college", "kindergarten", "training", "educational_institution", "library", "driving_school", "language_school", "music_school"],
    "درمان": ["hospital", "clinic", "pharmacy", "doctors", "dentist", "laboratory", "physiotherapist", "optician", "healthcare", "medical_supply", "veterinary", "nursing_home"],
    "خرید روزمره": ["supermarket", "convenience", "bakery", "butcher", "greengrocer", "marketplace", "grocery", "deli", "confectionery", "pastry", "florist", "coffee", "tea", "beverages"],
    "خرید تخصصی": ["clothes", "shoes", "jewelry", "electronics", "mobile_phone", "furniture", "houseware", "books", "stationery", "sports", "toys", "hardware", "fabric", "cosmetics", "gift", "optical", "music", "photo", "art", "department_store", "mall", "shopping_mall"],
    "خدمات خودرو": ["car_repair", "car", "car_parts", "tyres", "car_wash", "fuel", "gas_station", "parking", "bicycle", "motorcycle"],
    "خوراک و نوشیدنی": ["restaurant", "fast_food", "cafe", "food_court", "ice_cream", "juice_bar", "smoothie_juice_bar", "bar", "pub", "hookah_lounge"],
    "اداری و مالی": ["bank", "atm", "insurance", "financial", "money_transfer", "accountant", "lawyer", "notary", "government", "townhall", "post_office", "office", "company", "estate_agent", "employment_agency", "tax_advisor"],
    "مذهبی": ["place_of_worship", "mosque", "church", "synagogue", "temple", "religion", "cemetery", "grave_yard", "funeral_hall"],
    "ورزش و تفریح": ["park", "pitch", "playground", "sports_centre", "fitness_centre", "stadium", "swimming_pool", "garden", "amusement_arcade", "theme_park", "gym", "sports"],
    "گردشگری و اقامت": ["hotel", "hostel", "guest_house", "apartment", "motel", "museum", "attraction", "viewpoint", "artwork", "memorial", "gallery", "zoo"],
    "حمل‌ونقل": ["bus_stop", "bus_station", "taxi", "station", "subway_entrance", "platform", "stop_position", "parking", "railway"],
    "خدمات عمومی": ["toilets", "police", "fire_station", "drinking_water", "shelter", "bench", "waste_basket", "recycling", "community_centre", "social_facility", "public_bath", "childcare", "vending_machine", "laundry", "dry_cleaning", "hairdresser", "beauty", "massage", "travel_agency", "internet_cafe"],
}
TAX_CODE = {}
for group, items in TAX.items():
    for it in items:
        TAX_CODE[it] = group


def unify(raw, group_fa):
    if not isinstance(raw, str):
        return group_fa or "سایر"
    v = raw.split("=")[-1].strip().lower()
    if v in TAX_CODE:
        return TAX_CODE[v]
    if group_fa in ("فروشگاه",):
        return "خرید تخصصی"
    return group_fa or "سایر"


# ------------------------------------------------------ 4. contact and hours
FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def norm_phone(p):
    if not isinstance(p, str) or not p.strip():
        return "", "ندارد"
    s = p.translate(FA_DIGITS)
    s = re.sub(r"[^\d+]", "", s)
    s = s.replace("+98", "0")
    if s.startswith("0098"):
        s = "0" + s[4:]
    if s.startswith("98") and len(s) == 12:
        s = "0" + s[2:]
    if re.fullmatch(r"09\d{9}", s):
        return "+98" + s[1:], "موبایل معتبر"
    if re.fullmatch(r"021\d{8}", s):
        return "+9821" + s[3:], "ثابت تهران"
    if re.fullmatch(r"0\d{2,3}\d{7,8}", s):
        return "+98" + s[1:], "ثابت"
    return s, "نامعتبر"


def norm_site(u):
    if not isinstance(u, str) or not u.strip():
        return "", ""
    u = u.strip().split()[0]
    if not u.startswith(("http://", "https://")):
        u = "https://" + u
    m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", u)
    return u, (m.group(1) if m else "")


def norm_hours(h):
    if not isinstance(h, str) or not h.strip():
        return "", "", ""
    h = h.strip()
    if h in ("24/7", "24/7 open"):
        return "24/7", "00:00", "24:00"
    days = re.findall(r"\b(Mo|Tu|We|Th|Fr|Sa|Su)\b", h)
    times = re.findall(r"(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})", h)
    return ",".join(days), (times[0][0] if times else ""), (times[0][1] if times else "")


rows = []
for d in pois.to_dict("records"):
    nb = nearest_building(d["طول جغرافیایی"], d["عرض جغرافیایی"])
    phone, pstat = norm_phone(d["تلفن"])
    site, insta = norm_site(d["وب‌سایت"])
    days, o1, o2 = norm_hours(d["ساعت کاری"])
    grp = unify(d["زیردسته"], d["دسته (فارسی)"])
    score = 40
    if d["منبع"] == "Overture":
        score = 55
    if d["نام"]:
        score += 20
    if phone:
        score += 15
    if site:
        score += 10
    if d["آدرس"]:
        score += 5
    if nb:
        score += 5
    if d["منبع"] == "OSM+Overture":
        score += 10
    rows.append({**d,
                 "دسته یکپارچه": grp,
                 "تلفن استاندارد": phone, "وضعیت تلفن": pstat,
                 "وب‌سایت استاندارد": site, "اینستاگرام": insta,
                 "روزهای کاری": days, "ساعت شروع": o1, "ساعت پایان": o2,
                 "شناسه ساختمان": nb[0] if nb else "",
                 "فاصله تا ساختمان (متر)": nb[1] if nb else "",
                 "مساحت ساختمان (مترمربع)": nb[2] if nb else "",
                 "طبقات ساختمان": nb[4] if nb else "",
                 "داخل ساختمان": "بله" if nb and nb[3] else ("نزدیک" if nb else ""),
                 "تاریخ مشاهده": "۲۰۲۶-۱۲-۱۱",
                 "سطح اطمینان": min(score, 100)})
master = pd.DataFrame(rows)
master.to_csv(f"{OUT}/master_places.csv", index=False, encoding="utf-8-sig")
print("master places:", len(master))

json.dump({
    "total": len(master),
    "named": int(master["نام"].notna().sum()),
    "phone_valid": int((master["وضعیت تلفن"].isin(["موبایل معتبر", "ثابت تهران", "ثابت"])).sum()),
    "website": int((master["وب‌سایت استاندارد"] != "").sum()),
    "instagram": int((master["اینستاگرام"] != "").sum()),
    "inside_building": int((master["داخل ساختمان"] == "بله").sum()),
    "near_building": int((master["داخل ساختمان"] == "نزدیک").sum()),
    "no_building": int((master["داخل ساختمان"] == "").sum()),
    "hours_known": int((master["روزهای کاری"] != "").sum()),
    "confidence_mean": round(float(master["سطح اطمینان"].mean()), 1),
    "taxonomy": master["دسته یکپارچه"].value_counts().to_dict(),
    "boundary": boundary,
}, open(f"{OUT}/deep_places.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ------------------------------------------------------------ 5. metro GTFS
stops = pd.read_csv("data/gtfs/stops.txt", encoding="utf-8-sig")
stops.columns = [c.strip() for c in stops.columns]
stops["in_district"] = [DISTRICT.contains(Point(x, y)) for x, y in zip(stops.stop_lon, stops.stop_lat)]
trips = pd.read_csv("data/gtfs/trips.txt", encoding="utf-8-sig")
trips.columns = [c.strip() for c in trips.columns]
routes = pd.read_csv("data/gtfs/routes.txt", encoding="utf-8-sig")
routes.columns = [c.strip() for c in routes.columns]
st = pd.read_csv("data/gtfs/stop_times.txt", encoding="utf-8-sig")
st.columns = [c.strip() for c in st.columns]
inside = set(stops[stops.in_district].stop_id)
st_i = st[st.stop_id.isin(inside)]
route_of_trip = dict(zip(trips.trip_id, trips.route_id))
st_i = st_i.assign(route=st_i.trip_id.map(route_of_trip).astype(str))
agg = st_i.groupby("route").agg(trips=("trip_id", "nunique"),
                                first=("departure_time", "min"),
                                last=("departure_time", "max")).reset_index()
agg["route"] = agg["route"].map(lambda x: x.split(".")[0]).astype(str)
route_map = dict(zip(routes.route_id.astype(str), routes.route_short_name.astype(str)))
agg["خط"] = agg["route"].map(route_map).fillna(agg["route"])
agg["سرویس روزانه (تقریبی)"] = agg["trips"]
metro = stops[stops.in_district].merge(
    st_i.groupby("stop_id").trip_id.nunique().rename("تعداد سفر روزانه"),
    left_on="stop_id", right_index=True, how="left")
metro["district"] = "منطقه ۱۶"
metro = metro.rename(columns={"stop_name": "نام ایستگاه", "stop_lat": "عرض جغرافیایی",
                              "stop_lon": "طول جغرافیایی"})[
    ["stop_id", "نام ایستگاه", "عرض جغرافیایی", "طول جغرافیایی", "تعداد سفر روزانه"]]
metro.to_csv(f"{OUT}/metro_stations.csv", index=False, encoding="utf-8-sig")
agg.to_csv(f"{OUT}/metro_lines.csv", index=False, encoding="utf-8-sig")

# ------------------------------------------------------- 6. road quality
rq = {}
for col, name in [("سرعت مجاز", "maxspeed"), ("خطوط", "lanes"), ("سطح", "surface"),
                  ("یک‌طرفه", "oneway")]:
    known = roads[col].notna() & (roads[col].astype(str) != "") & (roads[col].astype(str) != "nan")
    rq[name] = f"{known.sum()}/{len(roads)} ({known.mean()*100:.0f}%)"
rq["total_segments"] = len(roads)
main = roads[roads["نوع معبر"].isin(["motorway", "trunk", "primary", "secondary", "tertiary"])]
rq["main_roads"] = len(main)
rq["named_share"] = f"{roads['نام'].notna().sum()}/{len(roads)} ({roads['نام'].notna().mean()*100:.0f}%)"
json.dump(rq, open(f"{OUT}/road_quality.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# accessibility from each ناحیه centroid
groups = {g: master[master["دسته یکپارچه"] == g] for g in ("درمان", "اموزش", "ورزش و تفریح")}
acc = []
for f in subs:
    if f["properties"]["subtype"] != "microhood":
        continue
    g = shape(f["geometry"])
    c = g.representative_point()
    row = {"ناحیه": f["properties"]["name"]}
    for grp, df in groups.items():
        if len(df):
            d = ((df["طول جغرافیایی"] - c.x) * 90000) ** 2 + ((df["عرض جغرافیایی"] - c.y) * 111000) ** 2
            row[f"نزدیک‌ترین {grp} (متر)"] = round(math.sqrt(d.min()))
            row[f"تعداد {grp} در ناحیه"] = int(len(df[df["ناحیه"] == row["ناحیه"]]))
    acc.append(row)
pd.DataFrame(acc).to_csv(f"{OUT}/accessibility.csv", index=False, encoding="utf-8-sig")

# --------------------------------------------------------- 7. population
POP = boundary["official_population_2016"]
barea = bld.groupby("ناحیه")["مساحت (مترمربع)"].sum()
barea = barea.drop(labels=[i for i in barea.index if pd.isna(i)], errors="ignore")
pop_rows = []
for nahiye, area in barea.items():
    pop_rows.append({"ناحیه": nahiye, "مساحت ساختمانی (مترمربع)": round(float(area)),
                     "برآورد جمعیت": round(POP * float(area) / float(barea.sum()))})
pop = pd.DataFrame(pop_rows).sort_values("برآورد جمعیت", ascending=False)
pop["سهم جمعیت"] = (pop["برآورد جمعیت"] / POP * 100).round(1)
pop["POI به ازای ۱۰ هزار نفر"] = [
    round(len(master[master["ناحیه"] == n]) / max(p, 1) * 10000, 1)
    for n, p in zip(pop["ناحیه"], pop["برآورد جمعیت"])]
pop.to_csv(f"{OUT}/population_estimates.csv", index=False, encoding="utf-8-sig")

json.dump({"population_total": POP, "source": "سرشماری ۱۳۹۵ (۲۶۸٬۴۰۶ نفر)",
           "area_official_km2": 16.51, "method": "توزیع جمعیت منطقه به نسبت مساحت ساختمانی هر ناحیه",
           "road_quality": rq},
          open(f"{OUT}/deep_area.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("done")
