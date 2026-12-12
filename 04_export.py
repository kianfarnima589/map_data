"""Build CSV / GeoJSON / Excel / report files from data/raw/features.jsonl."""
import json
import os
import re
from collections import Counter, defaultdict

import pandas as pd

OUTDIR = "output"
os.makedirs(OUTDIR, exist_ok=True)

FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

GROUP_FA = {
    "amenity": "امکانات و خدمات",
    "shop": "فروشگاه",
    "tourism": "گردشگری و اقامت",
    "leisure": "تفریح و ورزش",
    "office": "اداری و شرکتی",
    "healthcare": "بهداشت و درمان",
    "craft": "مشاغل و تعمیرات",
    "historic": "تاریخی",
    "man_made": "سازه و تاسیسات",
    "public_transport": "حمل‌ونقل عمومی",
    "railway": "راه‌آهن و مترو",
    "aeroway": "فرودگاهی",
    "emergency": "اضطراری",
    "military": "نظامی",
    "power": "برق",
    "building": "ساختمان",
    "landuse": "کاربری زمین",
    "natural": "طبیعی",
    "place": "محله و نقطه",
    "highway": "معبر",
    "barrier": "حصار و مانع",
    "waterway": "آبراه",
    "religion": "مذهبی",
}

CAT_FA = {
    "amenity": {
        "school": "مدرسه", "place_of_worship": "محل عبادت", "bank": "بانک",
        "restaurant": "رستوران", "pharmacy": "داروخانه", "toilets": "سرویس بهداشتی",
        "parking": "پارکینگ", "cafe": "کافه", "fast_food": "فست‌فود", "fuel": "پمپ بنزین",
        "hospital": "بیمارستان", "clinic": "درمانگاه", "doctors": "پزشک", "dentist": "دندانپزشک",
        "police": "کلانتری", "fire_station": "آتش‌نشانی", "post_office": "پست",
        "library": "کتابخانه", "community_centre": "فرهنگسرا", "marketplace": "بازار",
        "bus_station": "پایانه اتوبوس", "taxi": "تاکسی", "atm": "خودپرداز",
        "kindergarten": "مهدکودک", "university": "دانشگاه", "college": "دانشکده",
        "drinking_water": "آب آشامیدنی", "shelter": "پناهگاه", "bench": "نیمکت",
        "waste_basket": "سطل زباله", "vending_machine": "دستگاه فروش",
        "bicycle_parking": "پارک دوچرخه", "car_wash": "کارواش", "car_repair": "تعمیرگاه خودرو",
        "childcare": "مرکز نگهداری کودک", "social_facility": "مرکز اجتماعی",
        "arts_centre": "مرکز هنری", "theatre": "تئاتر", "cinema": "سینما",
        "food_court": "فودکورت", "courthouse": "دادگاه", "townhall": "شهرداری",
        "prison": "زندان", "grave_yard": "قبرستان", "public_bath": "حمام عمومی",
        "public_bookcase": "کتابخانه عمومی", "recycling": "بازیافت", "money_transfer": "صرافی",
        "training": "آموزشگاه", "studio": "استودیو", "conference_centre": "مرکز همایش",
        "events_venue": "محل رویداد", "funeral_hall": "سالن تشییع", "mortuary": "سردخانه",
        "parking_entrance": "ورودی پارکینگ", "parking_space": "فضای پارک", "smoking_area": "محل سیگار",
        "gambling": "قمار", "internet_cafe": "کافی‌نت", "nightclub": "باشگاه شبانه",
        "pub": "میخانه", "bar": "بار", "biergarten": "آبجوخوری", "stripclub": "کلاب",
        "hookah_lounge": "قهوه‌خانه", "water_point": "آب‌رسانی", "watering_place": "آبشخور",
    },
    "shop": {
        "supermarket": "سوپرمارکت", "convenience": "بقالی", "bakery": "نانوایی",
        "clothes": "پوشاک", "car_repair": "تعمیرگاه خودرو", "houseware": "ظروف و لوازم خانه",
        "butcher": "قصابی", "greengrocer": "میوه‌فروشی", "mobile_phone": "موبایل",
        "electronics": "لوازم برقی", "hardware": "ابزارآلات", "furniture": "مبل",
        "pharmacy": "داروخانه", "shoes": "کفش", "fabric": "پارچه", "jewelry": "طلا و جواهر",
        "car": "خودرو", "car_parts": "قطعات خودرو", "cosmetics": "آرایشی و بهداشتی",
        "tailor": "خیاطی", "doityourself": "ابزار و تعمیرات", "books": "کتاب",
        "stationery": "لوازم‌التحریر", "sports": "ورزشی", "toys": "اسباب‌بازی",
        "travel_agency": "آژانس مسافرتی", "optician": "عینک", "medical_supply": "تجهیزات پزشکی",
        "department_store": "فروشگاه بزرگ", "mall": "مرکز خرید", "market": "بازار",
        "florist": "گل‌فروشی", "confectionery": "قنادی", "pastry": "شیرینی",
        "deli": "اغذیه", "seafood": "ماهی", "beverages": "نوشیدنی", "alcohol": "مشروب",
        "tobacco": "تنباکو", "tea": "چای", "coffee": "قهوه", "gift": "هدیه",
        "pet": "حیوانات خانگی", "photo": "عکاسی", "copyshop": "کپی", "dry_cleaning": "خشکشویی",
        "laundry": "لباسشویی", "hairdresser": "آرایشگر", "beauty": "سالن زیبایی",
        "massage": "ماساژ", "travel": "سفر", "bicycle": "دوچرخه", "motorcycle": "موتورسیکلت",
        "tyres": "لاستیک", "paint": "رنگ", "garden_centre": "گلخانه", "agrarian": "کشاورزی",
        "storage_rental": "انبار", "rental": "اجاره", "vacant": "خالی", "yes": "فروشگاه",
    },
    "tourism": {
        "hotel": "هتل", "hostel": "هاستل", "guest_house": "مهمان‌پذیر",
        "museum": "موزه", "attraction": "جاذبه", "viewpoint": "چشم‌انداز",
        "artwork": "اثر هنری", "memorial": "یادبود", "information": "اطلاعات",
        "apartment": "آپارتمان مسافرتی", "motel": "متل", "picnic_site": "محوطه پیک‌نیک",
        "camp_site": "کمپ", "zoo": "باغ وحش", "theme_park": "شهربازی", "gallery": "گالری",
    },
    "leisure": {
        "park": "پارک", "pitch": "زمین ورزشی", "playground": "زمین بازی",
        "garden": "باغ", "sports_centre": "مجموعه ورزشی", "fitness_centre": "باشگاه بدنسازی",
        "stadium": "ورزشگاه", "swimming_pool": "استخر", "track": "پیست",
        "common": "فضای مشترک", "dog_park": "پارک سگ", "water_park": "پارک آبی",
        "nature_reserve": "منطقه حفاظت‌شده", "amusement_arcade": "گیم‌نت",
    },
    "office": {
        "company": "شرکت", "government": "اداره دولتی", "estate_agent": "مشاور املاک",
        "insurance": "بیمه", "lawyer": "وکالت", "accountant": "حسابداری",
        "telecommunication": "مخابرات", "educational_institution": "موسسه آموزشی",
        "financial": "مالی", "it": "فناوری اطلاعات", "newspaper": "روزنامه",
        "ngo": "سازمان مردم‌نهاد", "religion": "مذهبی", "research": "پژوهش",
        "travel_agent": "آژانس مسافرتی", "administrative": "اداری", "diplomatic": "دیپلماتیک",
        "tax_advisor": "مشاور مالیاتی", "employment_agency": "کاریابی", "engineer": "مهندسی",
        "architect": "معماری", "notary": "دفتر اسناد رسمی", "association": "انجمن",
    },
    "healthcare": {
        "pharmacy": "داروخانه", "clinic": "درمانگاه", "doctor": "پزشک",
        "dentist": "دندانپزشک", "hospital": "بیمارستان", "laboratory": "آزمایشگاه",
        "physiotherapist": "فیزیوتراپی", "optician": "بینایی‌سنجی", "vaccination": "واکسیناسیون",
        "blood_donation": "اهدای خون", "rehabilitation": "توانبخشی", "alternative": "درمان مکمل",
        "birthing_centre": "زایشگاه", "sample_collection": "نمونه‌گیری", "nurse": "پرستاری",
    },
    "craft": {
        "car_repair": "تعمیرگاه خودرو", "electronics_repair": "تعمیرات الکترونیک",
        "tailor": "خیاط", "carpenter": "نجار", "photographer": "عکاس",
        "shoemaker": "کفاش", "electrician": "برقکار", "plumber": "لوله‌کش",
        "hvac": "تاسیسات گرمایشی", "metal_construction": "سازه فلزی", "painter": "نقاش ساختمان",
        "caterer": "تشریفات", "bakery": "نانوایی", "jeweller": "زرگر", "upholsterer": "مبل‌ساز",
        "sign_maker": "تابلوساز", "window_construction": "پنجره‌ساز", "floorer": "کف‌ساز",
        "roofer": "بام‌ساز", "stonemason": "سنگ‌تراش", "blacksmith": "آهنگر",
    },
    "public_transport": {
        "platform": "سکوی ایستگاه", "stop_position": "موقعیت توقف", "station": "ایستگاه",
        "stop_area": "محدوده ایستگاه", "entrance": "ورودی ایستگاه",
    },
    "railway": {
        "station": "ایستگاه راه‌آهن", "subway_entrance": "ورودی مترو", "halt": "ایستگاه",
        "tram_stop": "ایستگاه تراموا", "level_crossing": "تقاطع ریلی",
        "buffer_stop": "بافر ریل", "crossing": "گذرگاه ریلی", "stop": "توقف",
        "platform": "سکو", "signal": "سیگنال", "switch": "سوزن ریل", "rail": "ریل",
        "subway": "مترو", "tram": "تراموا", "station_entrance": "ورودی ایستگاه",
    },
    "building": {
        "yes": "ساختمان", "apartments": "آپارتمان", "house": "خانه", "residential": "مسکونی",
        "commercial": "تجاری", "school": "مدرسه", "university": "دانشگاه",
        "hospital": "بیمارستان", "mosque": "مسجد", "industrial": "صناعتی",
        "retail": "خرده‌فروشی", "warehouse": "انبار", "garage": "پارکینگ",
        "office": "اداری", "hotel": "هتل", "roof": "سقف", "construction": "در حال ساخت",
        "public": "عمومی", "church": "کلیسا", "temple": "معبد", "kiosk": "کیوسک",
        "service": "خدماتی", "shed": "انبارک", "garages": "گاراژ", "terrace": "تراس",
        "sports_hall": "سالن ورزشی", "kindergarten": "مهدکودک", "civic": "شهری",
    },
    "highway": {
        "residential": "معبر مسکونی", "footway": "پیاده‌رو", "tertiary": "خیابان فرعی",
        "service": "معبر خدماتی", "secondary": "خیابان اصلی", "primary": "خیابان شریانی",
        "steps": "پله", "unclassified": "معبر محلی", "trunk": "بزرگراه",
        "trunk_link": "اتصال بزرگراه", "primary_link": "اتصال شریانی",
        "secondary_link": "اتصال اصلی", "tertiary_link": "اتصال فرعی",
        "living_street": "معبر آرام", "pedestrian": "پیاده‌راه", "path": "مسیر",
        "cycleway": "دوچرخه‌راه", "track": "خاکی", "motorway": "آزادراه",
        "motorway_link": "اتصال آزادراه", "bus_stop": "ایستگاه اتوبوس",
        "crossing": "گذرگاه عابر", "elevator": "آسانسور", "corridor": "راهرو",
        "construction": "در حال ساخت", "proposed": "پیشنهادی", "raceway": "پیست",
    },
    "landuse": {
        "residential": "مسکونی", "industrial": "صناعتی", "grass": "فضای سبز",
        "commercial": "تجاری", "retail": "خرده‌فروشی", "cemetery": "قبرستان",
        "religious": "مذهبی", "education": "آموزشی", "military": "نظامی",
        "railway": "راه‌آهن", "construction": "در حال ساخت", "institutional": "اداری",
        "recreation_ground": "تفریحی", "greenfield": "زمین خالی", "brownfield": "زمین بایر",
        "farmland": "کشاورزی", "orchard": "باغ", "allotments": "باغچه", "forest": "جنگل",
        "meadow": "چمنزار", "quarry": "معدن", "landfill": "محل دفن زباله",
        "village_green": "فضای سبز روستایی", "park": "پارک", "plant_nursery": "گلخانه",
        "garages": "گاراژ", "depot": "انبار", "port": "بندر", "harbour": "بندر",
    },
    "natural": {
        "wood": "درختزار", "water": "آب", "tree": "درخت", "scrub": "بوته‌زار",
        "grassland": "علفزار", "bare_rock": "صخره", "sand": "ماسه", "wetland": "تالاب",
        "spring": "چشمه", "tree_row": "ردیف درخت", "peak": "قله", "hill": "تپه",
    },
    "place": {
        "neighbourhood": "محله", "quarter": "محله", "city_block": "بلوک شهری",
        "suburb": "منطقه", "locality": "محدوده", "square": "میدان",
        "city_district": "منطقه شهری", "borough": "ناحیه", "town": "شهر",
    },
    "man_made": {
        "tower": "برج", "water_tower": "برج آب", "pipeline": "خط لوله",
        "storage_tank": "مخزن", "wastewater_plant": "تصفیه‌خانه", "works": "کارخانه",
        "chimney": "دودکش", "silo": "سیلو", "bridge": "پل", "surveillance": "دوربین مداربسته",
        "pier": "اسکله", "lighthouse": "فانوس دریایی", "water_well": "چاه آب",
    },
    "historic": {
        "memorial": "یادبود", "monument": "بنای یادبود", "archaeological_site": "محوطه باستانی",
        "ruins": "ویرانه", "castle": "قلعه", "tomb": "آرامگاه", "wayside_shrine": "زیارتگاه",
        "city_gate": "دروازه", "yes": "تاریخی",
    },
    "barrier": {
        "block": "بلوک بتنی", "wall": "دیوار", "fence": "نرده", "gate": "درب",
        "bollard": "بولارد", "kerb": "جدول", "hedge": "پرچین", "lift_gate": "راه‌بند",
    },
}

ROAD_CLASSES = {"motorway", "trunk", "primary", "secondary", "tertiary",
                "unclassified", "residential", "living_street", "service",
                "pedestrian", "footway", "steps", "path", "cycleway", "track",
                "motorway_link", "trunk_link", "primary_link", "secondary_link",
                "tertiary_link", "road", "busway"}

POI_KEYS = ["amenity", "shop", "tourism", "leisure", "office", "healthcare",
            "craft", "historic", "public_transport", "railway", "man_made",
            "aeroway", "emergency", "military", "power", "place", "religion"]

AREA_KEYS = ["landuse", "natural", "leisure"]

ADDRS = ["addr:street", "addr:housenumber", "addr:postcode", "addr:city", "addr:district"]


def pick(tags, keys):
    for k in keys:
        if tags.get(k):
            return k, tags[k]
    return None, None


def fa_label(key, val):
    return CAT_FA.get(key, {}).get(val, val)


def name_of(t):
    return t.get("name") or t.get("name:fa") or t.get("name:en") or ""


def common_fields(r):
    t = r["tags"]
    return {
        "osm_id": r["osm"],
        "نام": name_of(t),
        "نام انگلیسی": t.get("name:en", ""),
        "نام دیگر": t.get("alt_name") or t.get("old_name") or "",
        "آدرس": ", ".join(filter(None, [t.get("addr:street", ""), t.get("addr:housenumber", "")])),
        "کد پستی": t.get("addr:postcode", ""),
        "تلفن": t.get("phone") or t.get("contact:phone", ""),
        "وب‌سایت": t.get("website") or t.get("contact:website", ""),
        "ساعت کاری": t.get("opening_hours", ""),
        "برند": t.get("brand", ""),
        "اپراتور": t.get("operator", ""),
        "ویکی‌پدیا": t.get("wikipedia", ""),
        "عرض جغرافیایی": r["lat"],
        "طول جغرافیایی": r["lon"],
    }


features = [json.loads(l) for l in open("data/raw/features.jsonl", encoding="utf-8")]
print("loaded", len(features))

pois, roads, buildings, areas, transport, others, nbhd = [], [], [], [], [], [], []
cat_counter = Counter()
group_counter = Counter()
street_len = defaultdict(float)

for r in features:
    t = r["tags"]
    key, val = pick(t, POI_KEYS)
    hw = t.get("highway")
    is_building = "building" in t

    # roads (named or classified highway lines)
    if hw in ROAD_CLASSES and r["geom_type"] == "LineString":
        row = common_fields(r)
        row.update({"نوع معبر": hw, "نوع معبر (فارسی)": fa_label("highway", hw),
                    "طول (متر)": r.get("length_m", ""),
                    "سطح": t.get("surface", ""), "خطوط": t.get("lanes", ""),
                    "یک‌طرفه": t.get("oneway", ""), "سرعت مجاز": t.get("maxspeed", ""),
                    "پل": t.get("bridge", ""), "تونل": t.get("tunnel", "")})
        roads.append(row)
        if t.get("name"):
            street_len[t["name"]] += r.get("length_m", 0) or 0
        continue

    if t.get("route") in ("bus", "trolleybus", "share_taxi", "minibus", "subway",
                          "tram", "train", "light_rail"):
        row = common_fields(r)
        row.update({"نوع مسیر": t["route"], "شماره خط": t.get("ref", ""),
                    "مبدا": t.get("from", ""), "مقصد": t.get("to", ""),
                    "رنگ": t.get("colour", "")})
        transport.append(row)
        cat_counter["route=%s" % t["route"]] += 1
        group_counter["حمل\u200cونقل عمومی"] += 1
        continue

    if is_building:
        row = common_fields(r)
        row.update({"نوع ساختمان": t.get("building", "yes"),
                    "نوع ساختمان (فارسی)": fa_label("building", t.get("building", "yes")),
                    "طبقات": t.get("building:levels", ""),
                    "مساحت (مترمربع)": r.get("area_m2", ""),
                    "کاربری": t.get("building:use", "") or key or ""})
        buildings.append(row)
        continue

    # point features that carry only a highway tag (bus stops, crossings, lifts)
    if key is None and r["geom_type"] == "Point" and hw in ("bus_stop", "platform", "elevator",
                                                           "crossing", "traffic_signals", "street_lamp",
                                                           "turning_circle", "give_way", "stop"):
        row = common_fields(r)
        row.update({"دسته": "highway", "دسته (فارسی)": "حمل\u200cونقل عمومی",
                    "زیردسته": "highway=%s" % hw,
                    "زیردسته (فارسی)": fa_label("highway", hw)})
        transport.append(row)
        cat_counter["highway=%s" % hw] += 1
        group_counter["حمل\u200cونقل عمومی"] += 1
        continue

    if key == "place":
        row = common_fields(r)
        row.update({"نوع": "%s=%s" % (key, val), "نوع (فارسی)": fa_label(key, val)})
        nbhd.append(row)
        group_counter[GROUP_FA[key]] += 1
        continue

    if key:
        row = common_fields(r)
        cat = "%s=%s" % (key, val)
        row.update({"دسته": key, "دسته (فارسی)": GROUP_FA.get(key, key),
                    "زیردسته": cat, "زیردسته (فارسی)": fa_label(key, val)})
        if key in ("public_transport", "railway") or t.get("highway") in ("bus_stop", "platform") \
                or key == "amenity" and val in ("bus_station", "taxi", "fuel", "parking", "bicycle_parking"):
            transport.append(row)
        else:
            pois.append(row)
        cat_counter[cat] += 1
        group_counter[GROUP_FA.get(key, key)] += 1
        continue

    if any(k in t for k in AREA_KEYS) and r["geom_type"] == "Polygon":
        row = common_fields(r)
        ak, av = pick(t, AREA_KEYS)
        row.update({"کاربری": "%s=%s" % (ak, av), "کاربری (فارسی)": fa_label(ak, av),
                    "مساحت (مترمربع)": r.get("area_m2", "")})
        areas.append(row)
        continue

    NOISE = {"noexit", "oneway", "surface", "entrance", "created_by", "source",
             "boundary", "type", "route", "admin_level", "ref", "note"}
    informative = {k: v for k, v in t.items() if k not in NOISE and not k.startswith(("addr:", "name", "tiger:", "NGIB:"))}
    if informative:
        row = common_fields(r)
        row["برچسب\u200cهای اصلی"] = "; ".join("%s=%s" % (k, v) for k, v in list(informative.items())[:6])
        others.append(row)

print("pois", len(pois), "roads", len(roads), "buildings", len(buildings),
      "areas", len(areas), "transport", len(transport), "others", len(others))

# ================= deep enrichment: Overture + sub-districts =================
import os as _os
from shapely import wkb as swkb
from shapely import wkt as swkt
from shapely.geometry import Point as SPoint, shape
from shapely.prepared import prep as sprep

DISTRICT = swkt.loads(open("data/district16.wkt").read())

subs = []
if _os.path.exists("output/subdistricts.geojson"):
    for f in json.load(open("output/subdistricts.geojson", encoding="utf-8"))["features"]:
        g = shape(f["geometry"])
        kind = {"microhood": "ناحیه", "neighborhood": "محله"}.get(f["properties"]["subtype"])
        if kind:
            subs.append((f["properties"]["name"], kind, sprep(g), g.area))


def assign(x, y):
    p = SPoint(x, y)
    best = {"ناحیه": (None, 1e9), "محله": (None, 1e9)}
    for name, kind, pg, area in subs:
        if pg.contains(p) and area < best[kind][1]:
            best[kind] = (name, area)
    return best["ناحیه"][0] or "", best["محله"][0] or ""


for _row in pois + roads + buildings + areas + transport + nbhd:
    _row["منبع"] = "OSM"
    if _row.get("عرض جغرافیایی") is not None and _row.get("طول جغرافیایی") is not None:
        _n, _m = assign(_row["طول جغرافیایی"], _row["عرض جغرافیایی"])
        _row["ناحیه"], _row["محله"] = _n, _m

OV_COUNT = {"places_new": 0, "places_merged": 0, "buildings": 0, "buildings_skipped": 0}
if _os.path.exists("data/overture_places.parquet"):
    import duckdb
    ov = duckdb.connect().execute("SELECT * FROM 'data/overture_places.parquet'").fetchdf()
    _norm = lambda s: re.sub(r"[\s‌\-\_\.\(\)]+", "", str(s or "")).lower()
    osm_index = {}
    for row in pois:
        if row["نام"] and row["عرض جغرافیایی"] is not None:
            osm_index.setdefault(_norm(row["نام"]), []).append(row)
    for _, r in ov.iterrows():
        name = r["name"] if isinstance(r["name"], str) else ""
        dup = None
        for cand in osm_index.get(_norm(name), []) if name else []:
            dx = (cand["طول جغرافیایی"] - r["lon"]) * 90000
            dy = (cand["عرض جغرافیایی"] - r["lat"]) * 111000
            if (dx * dx + dy * dy) ** 0.5 < 120:
                dup = cand
                break
        if dup is not None:
            dup["منبع"] = "OSM+Overture"
            if not dup["تلفن"] and r["phone"]:
                dup["تلفن"] = r["phone"]
            if not dup["وب‌سایت"] and r["website"]:
                dup["وب‌سایت"] = r["website"]
            if not dup["آدرس"] and r["address"]:
                dup["آدرس"] = r["address"]
            OV_COUNT["places_merged"] += 1
            continue
        cat = r["detailed_category"] or r["category"] or ""
        n2, m2 = assign(r["lon"], r["lat"])
        pois.append({"osm_id": r["id"], "نام": name, "نام انگلیسی": "", "نام دیگر": "",
                     "آدرس": r["address"] or "", "کد پستی": "", "تلفن": r["phone"] or "",
                     "وب‌سایت": r["website"] or "", "ساعت کاری": "", "برند": r["brand"] or "",
                     "اپراتور": "", "ویکی‌پدیا": "", "عرض جغرافیایی": r["lat"],
                     "طول جغرافیایی": r["lon"], "دسته": "overture",
                     "دسته (فارسی)": "مکان (Overture)", "زیردسته": cat,
                     "زیردسته (فارسی)": cat, "منبع": "Overture",
                     "ناحیه": n2, "محله": m2})
        cat_counter[cat] += 1
        group_counter["مکان (Overture)"] += 1
        OV_COUNT["places_new"] += 1

BGEOM = []
if _os.path.exists("data/overture_buildings.parquet"):
    import duckdb
    bdf = duckdb.connect().execute("SELECT * FROM 'data/overture_buildings.parquet'").fetchdf()
    osm_b = [(row["عرض جغرافیایی"], row["طول جغرافیایی"]) for row in buildings]
    for _, r in bdf.iterrows():
        try:
            g = swkb.loads(bytes(r["geom_wkb"]))
        except Exception:
            continue
        if not DISTRICT.contains(g.representative_point()):
            continue
        if any(abs(bx - r["lon"]) < 3e-5 and abs(by - r["lat"]) < 3e-5 for bx, by in osm_b):
            OV_COUNT["buildings_skipped"] += 1
            continue
        n2, m2 = assign(r["lon"], r["lat"])
        nm = r["name"] if isinstance(r["name"], str) else ""
        buildings.append({"osm_id": r["id"], "نام": nm, "نام انگلیسی": "", "نام دیگر": "",
                          "آدرس": "", "کد پستی": "", "تلفن": "", "وب‌سایت": "",
                          "ساعت کاری": "", "برند": "", "اپراتور": "", "ویکی‌پدیا": "",
                          "عرض جغرافیایی": r["lat"], "طول جغرافیایی": r["lon"],
                          "نوع ساختمان": r["class"] or "yes", "نوع ساختمان (فارسی)": "",
                          "طبقات": r["num_floors"] if pd.notna(r["num_floors"]) else "",
                          "مساحت (مترمربع)": round(g.area * 111320 * 111320 * 0.81, 1),
                          "کاربری": r["subtype"] or "", "منبع": "Overture",
                          "ناحیه": n2, "محله": m2})
        OV_COUNT["buildings"] += 1
        BGEOM.append({"type": "Feature",
                      "properties": {"id": r["id"], "name": nm, "class": r["class"] or "",
                                     "floors": float(r["num_floors"]) if pd.notna(r["num_floors"]) else None},
                      "geometry": g.__geo_interface__})
    json.dump({"type": "FeatureCollection", "features": BGEOM},
              open(os.path.join(OUTDIR, "buildings.geojson"), "w", encoding="utf-8"),
              ensure_ascii=False)
print("overture:", OV_COUNT, "| pois:", len(pois), "buildings:", len(buildings))
print("assigned:", sum(1 for r in pois if r.get("ناحیه")), "/", len(pois))


def dump(rows, name):
    df = pd.DataFrame(rows)
    path = os.path.join(OUTDIR, name + ".csv")
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return df


df_poi = dump(pois, "pois")
df_road = dump(roads, "streets")
df_bld = dump(buildings, "buildings")
df_area = dump(areas, "landuse")
df_tr = dump(transport, "transport")
df_nb = pd.DataFrame(nbhd)
if len(df_nb):
    df_nb = df_nb.drop_duplicates(subset=["نام", "عرض جغرافیایی", "طول جغرافیایی"])
    df_nb = df_nb.sort_values("نام")
    df_nb.to_csv(os.path.join(OUTDIR, "neighbourhoods.csv"), index=False, encoding="utf-8-sig")

raw_rows = [{"osm_id": r["osm"],
             "نام": name_of(r["tags"]),
             "نام انگلیسی": r["tags"].get("name:en", ""),
             "دسته": next((f"{k}={r['tags'][k]}" for k in
                          ("amenity", "shop", "tourism", "leisure", "office", "healthcare",
                           "craft", "historic", "public_transport", "railway", "man_made",
                           "building", "highway", "landuse", "natural", "place") if k in r["tags"]), ""),
             "عرض جغرافیایی": r["lat"], "طول جغرافیایی": r["lon"],
             "همه برچسب\u200cها": "; ".join("%s=%s" % kv for kv in r["tags"].items())}
            for r in features]
pd.DataFrame(raw_rows).to_csv(os.path.join(OUTDIR, "all_objects.csv"), index=False, encoding="utf-8-sig")

# ---- GeoJSON of all mapped objects with a name or a category ----
gj = {"type": "FeatureCollection",
      "features": [{"type": "Feature",
                    "properties": {"osm": r["osm"], "name": name_of(r["tags"]),
                                   "name:en": r["tags"].get("name:en", ""),
                                   "category": next((f"{k}={r['tags'][k]}" for k in
                                                     ("amenity", "shop", "tourism", "leisure", "office",
                                                      "healthcare", "building", "highway", "landuse",
                                                      "natural", "public_transport", "railway", "place")
                                                     if k in r["tags"]), "")},
                    "geometry": {"type": r["geom_type"], "coordinates": r["coords"]}}
                   for r in features]}
json.dump(gj, open(os.path.join(OUTDIR, "district16_all.geojson"), "w", encoding="utf-8"),
          ensure_ascii=False)

# ---- Excel workbook ----
summary = [
    ("منطقه", "منطقه ۱۶ شهرداری تهران"),
    ("مرجع مرز", "OpenStreetMap relation/6729110 (admin_level=9)"),
    ("مساحت تقریبی محدوده (کیلومترمربع)", "۱۶٫۴۷"),
    ("تعداد کل اشیای دارای داده", f"{len(features):,}"),
    ("کل رکوردهای یکپارچه (همه شیت‌ها)",
     f"{len(pois) + len(roads) + len(buildings) + len(areas) + len(transport) + len(nbhd):,}"),
    ("تعداد نقاط خدماتی و تجاری (POI)", f"{len(pois):,}"),
    ("تعداد خیابان و معبر", f"{len(roads):,}"),
    ("تعداد ساختمان", f"{len(buildings):,}"),
    ("تعداد پهنه کاربری زمین", f"{len(areas):,}"),
    ("تعداد داده حمل‌ونقل عمومی", f"{len(transport):,}"),
    ("تعداد اشیای دیگر", f"{len(others):,}"),
    ("ساختمان از OSM", f"{sum(1 for b in buildings if b['منبع'] == 'OSM'):,}"),
    ("ساختمان از Overture (ردیف جدید)", f"{OV_COUNT['buildings']:,}"),
    ("مکان جدید از Overture (بدون تکرار)", f"{OV_COUNT['places_new']:,}"),
    ("مکان Overture که با OSM ادغام شد", f"{OV_COUNT['places_merged']:,}"),
    ("منبع داده", "OpenStreetMap (ODbL) + Overture Maps (CDLA-Permissive 2.0)"),
]
for g, c in group_counter.most_common():
    summary.append((f"دسته «{g}»", f"{c:,}"))
for cat, c in cat_counter.most_common(30):
    summary.append((f"زیردسته {cat}", f"{c:,}"))

top_streets = sorted(street_len.items(), key=lambda x: -x[1])[:25]
with pd.ExcelWriter(os.path.join(OUTDIR, "district16_dataset.xlsx"), engine="openpyxl") as xw:
    pd.DataFrame(summary, columns=["شاخص", "مقدار"]).to_excel(xw, sheet_name="خلاصه", index=False)
    df_poi.to_excel(xw, sheet_name="POI", index=False)
    df_road.to_excel(xw, sheet_name="خیابان‌ها", index=False)
    df_bld.to_excel(xw, sheet_name="ساختمان‌ها", index=False)
    df_area.to_excel(xw, sheet_name="کاربری زمین", index=False)
    df_tr.to_excel(xw, sheet_name="حمل‌ونقل", index=False)
    df_nb.to_excel(xw, sheet_name="محله‌ها", index=False)
    pd.read_csv(os.path.join(OUTDIR, "subdistricts.csv")).to_excel(xw, sheet_name="نواحی و محله‌ها", index=False)
    pd.DataFrame(top_streets, columns=["خیابان", "طول (متر)"]).to_excel(xw, sheet_name="طول خیابان‌ها", index=False)
    pd.DataFrame([
        ("نقاط و داده‌های خدماتی", "OpenStreetMap", "OSM", "ODbL"),
        ("مکان‌ها (نام، تلفن، وبسایت)", "Overture Maps (Places)", "Meta/Foursquare/Microsoft و دیگران", "CDLA-Permissive 2.0"),
        ("نقشه ساختمان‌ها", "Overture Maps (Buildings)", "Google/Microsoft footprints", "CDLA-Permissive 2.0"),
        ("مرز نواحی و محله‌ها", "Overture Maps (Divisions)", "مبتنی بر داده‌های شهرداری/OSM", "CDLA-Permissive 2.0"),
        ("مرز منطقه ۱۶", "OpenStreetMap", "relation/6729110", "ODbL"),
    ], columns=["لایه", "منبع", "ارائه‌دهنده اصلی", "مجوز"]).to_excel(xw, sheet_name="منابع داده", index=False)

# ---- statistics json ----
stats = {
    "district": "منطقه ۱۶ شهرداری تهران",
    "boundary": "OSM relation/6729110",
    "area_km2": 16.47,
    "objects": len(features),
    "pois": len(pois), "streets": len(roads), "buildings": len(buildings),
    "landuse_areas": len(areas), "transport": len(transport), "others": len(others),
    "neighbourhoods": len(nbhd),
    "subdistricts": 6,
    "overture": OV_COUNT,
    "buildings_osm": sum(1 for b in buildings if b["منبع"] == "OSM"),
    "pois_osm": sum(1 for p in pois if p["منبع"] != "Overture"),
    "pois_overture_only": sum(1 for p in pois if p["منبع"] == "Overture"),
    "named_streets": len(street_len),
    "street_length_total_m": round(sum(street_len.values())),
    "top_categories": cat_counter.most_common(40),
    "groups": group_counter.most_common(),
    "top_streets": top_streets[:40],
}
json.dump(stats, open(os.path.join(OUTDIR, "summary_stats.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print(json.dumps(stats, ensure_ascii=False, indent=1)[:1500])
