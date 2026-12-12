"""Create the interactive Leaflet map and the Persian report."""
import json
import os
from collections import Counter

import pandas as pd

OUT = "output"
stats = json.load(open(f"{OUT}/summary_stats.json", encoding="utf-8"))
feats = [json.loads(l) for l in open("data/raw/features.jsonl", encoding="utf-8")]

GROUP_OF = {
    "amenity": "امکانات و خدمات", "shop": "فروشگاه", "tourism": "گردشگری",
    "leisure": "تفریح", "office": "اداری", "healthcare": "درمان", "craft": "مشاغل",
    "historic": "تاریخی", "public_transport": "حمل‌ونقل", "railway": "حمل‌ونقل",
    "man_made": "تاسیسات", "building": "ساختمان", "highway": "معبر",
    "landuse": "کاربری", "natural": "طبیعی", "place": "محله",
}

COLORS = {
    "امکانات و خدمات": "#e6194b", "فروشگاه": "#3cb44b", "تفریح": "#42d4f4",
    "درمان": "#f58231", "اداری": "#911eb4", "حمل‌ونقل": "#000075",
    "ساختمان": "#9a9a9a", "معبر": "#808000", "کاربری": "#aaffc3",
    "طبیعی": "#469990", "محله": "#f032e6", "تاسیسات": "#808080",
}

pts = []
for r in feats:
    if r["geom_type"] != "Point":
        continue
    g = next((GROUP_OF[k] for k in GROUP_OF if k in r["tags"]), None)
    if not g or not r["tags"].get("name") and g in ("معبر", "کاربری"):
        continue
    pts.append({"n": r["tags"].get("name") or r["tags"].get("name:en") or "",
                "c": r["tags"].get("amenity") or r["tags"].get("shop") or
                     r["tags"].get("tourism") or r["tags"].get("leisure") or
                     r["tags"].get("office") or r["tags"].get("healthcare") or
                     r["tags"].get("railway") or r["tags"].get("public_transport") or "",
                "g": g, "x": r["lon"], "y": r["lat"], "o": r["osm"]})

boundary = json.load(open("data/district16.geojson", encoding="utf-8"))
heatmap = json.load(open(f"{OUT}/heatmap_cells.geojson", encoding="utf-8"))

equity = pd.read_csv(f"{OUT}/access_equity.csv", encoding="utf-8-sig")

eq_rows = "\n".join(
    f"<tr><td>{r['ناحیه']}</td><td>{r['شاخص عدالت (0-100)']}</td><td>{r['اولویت (1=بدترین)']}</td><td>{r['خدمات به ازای ۱۰ هزار نفر']}</td></tr>"
    for _, r in equity.iterrows())

html = """<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<title>نقشه داده‌های منطقه ۱۶ تهران</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>
 body{margin:0;font-family:Tahoma,Arial,sans-serif}
 #map{height:100vh}
 .panel{position:absolute;top:10px;left:10px;z-index:1000;background:#fff;padding:10px 14px;
        border-radius:8px;box-shadow:0 2px 10px rgba(0,0,0,.25);font-size:13px;direction:rtl}
 .panel h1{margin:0 0 6px;font-size:15px}
 .legend span{display:inline-block;width:10px;height:10px;border-radius:50%;margin:0 4px}
 .legend div{margin:2px 0}
</style>
</head>
<body>
<div class="panel">
  <h1>منطقه ۱۶ شهرداری تهران — __TOTAL__ شیء</h1>
  <div class="legend" id="legend"></div>
  <div style="margin-top:6px;color:#666">منبع: OpenStreetMap (ODbL)</div>
  <div style="margin-top:8px;font-size:12px"><b>اولویت عدالت (ناحیه):</b><br><table style="font-size:11px"><tr><th>ناحیه</th><th>شاخص</th><th>اولویت</th></tr>__EQROWS__</table></div>
</div>
<div id="map"></div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const data = __DATA__;
const boundary = __BOUNDARY__;
const subdistricts = __SUBS__;
const heatmap = __HEATMAP__;
const colors = __COLORS__;
const map = L.map('map').setView([35.639, 51.409], 14);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
  {maxZoom: 19, attribution: '&copy; OpenStreetMap contributors'}).addTo(map);
L.geoJSON(subdistricts, {style:{color:'#555',weight:1,fillOpacity:0.12}})
  .bindPopup(l => l.feature.properties.name).addTo(map);
L.geoJSON(boundary, {style:{color:'#c00',weight:3,fill:false,dashArray:'6 4'}}).addTo(map);
const heatLayer = L.geoJSON(heatmap, {
  style: f => {
    const v = f.properties['تعداد امکانات'] || 0;
    const maxv = __MAXHEAT__;
    const t = maxv > 0 ? v / maxv : 0;
    const r = Math.round(255 * t);
    const g = Math.round(255 * (1 - t) * 0.6);
    const b = Math.round(120 * (1 - t));
    return {color:'#333', weight:0.5, fillColor:`rgb(${r},${g},${b})`, fillOpacity: 0.35 + 0.45*t};
  }
}).bindPopup(l => `<b>سلول</b><br>امکانات: ${l.feature.properties['تعداد امکانات']}<br>گروه غالب: ${l.feature.properties['گروه غالب'] || '-'}<br>ناحیه: ${l.feature.properties['ناحیه']}`);
heatLayer.addTo(map);
const legend = document.getElementById('legend');
for (const [g,c] of Object.entries(colors)) {
  if (!data.some(p => p.g === g)) continue;
  const n = data.filter(p => p.g === g).length;
  legend.innerHTML += `<div><span style="background:${c}"></span>${g} (${n})</div>`;
}
const layers = L.layerGroup().addTo(map);
data.forEach(p => {
  const m = L.circleMarker([p.y, p.x], {radius:4, weight:1, color:'#fff',
        fillColor: colors[p.g] || '#666', fillOpacity:.9});
  m.bindPopup(`<b>${p.n || p.c || p.o}</b><br>${p.c}<br><small>${p.o}</small>`);
  m.addTo(layers);
});
const bounds = L.geoJSON(boundary).getBounds();
map.fitBounds(bounds);
</script>
</body></html>"""

html = (html.replace("__TOTAL__", f"{len(feats):,}")
            .replace("__DATA__", json.dumps(pts, ensure_ascii=False))
            .replace("__SUBS__", open(f"{OUT}/subdistricts.geojson", encoding="utf-8").read())
            .replace("__BOUNDARY__", json.dumps(boundary, ensure_ascii=False))
            .replace("__COLORS__", json.dumps(COLORS, ensure_ascii=False))
            .replace("__EQROWS__", eq_rows)
            .replace("__HEATMAP__", json.dumps(heatmap, ensure_ascii=False))
            .replace("__MAXHEAT__", str(max(f["properties"].get("تعداد امکانات", 0) for f in heatmap["features"])))
            )
open(f"{OUT}/map.html", "w", encoding="utf-8").write(html)

# ---------------- static map ----------------
from PIL import Image, ImageDraw
from shapely import wkt

dist = wkt.loads(open("data/district16.wkt").read())
minx, miny, maxx, maxy = dist.bounds
W = 1000
H = int(W * (maxy - miny) / (maxx - minx))


def T(x, y):
    return ((x - minx) / (maxx - minx) * W, (1 - (y - miny) / (maxy - miny)) * H)


im = Image.new("RGB", (W, H), "white")
dr = ImageDraw.Draw(im)
dr.polygon([T(x, y) for x, y in dist.exterior.coords], fill=(240, 244, 250), outline=(200, 0, 0))
try:
    from shapely.geometry import shape as _shape
    subs = json.load(open(f"{OUT}/subdistricts.geojson", encoding="utf-8"))["features"]
    palette = [(214, 236, 214), (214, 226, 244), (250, 235, 208), (235, 216, 240),
               (215, 240, 240), (246, 214, 214)]
    k = 0
    for f in subs:
        if f["properties"]["subtype"] != "microhood":
            continue
        g = _shape(f["geometry"])
        polys = [g] if g.geom_type == "Polygon" else list(getattr(g, "geoms", []))
        for poly in polys:
            dr.polygon([T(x, y) for x, y in poly.exterior.coords],
                       fill=palette[k % len(palette)], outline=(120, 120, 120))
        k += 1
    dr.polygon([T(x, y) for x, y in dist.exterior.coords], outline=(200, 0, 0))
except Exception as e:
    print("subdistrict draw skipped:", e)
for p in pts:
    x, y = T(p["x"], p["y"])
    dr.ellipse([x - 1.5, y - 1.5, x + 1.5, y + 1.5], fill=(21, 96, 208))
im.save(f"{OUT}/map_static.png")

# ---------------- report ----------------
poi = pd.read_csv(f"{OUT}/pois.csv")
roads = pd.read_csv(f"{OUT}/streets.csv")
bld = pd.read_csv(f"{OUT}/buildings.csv")
land = pd.read_csv(f"{OUT}/landuse.csv")
tr = pd.read_csv(f"{OUT}/transport.csv")
nb = pd.read_csv(f"{OUT}/neighbourhoods.csv")
subs = pd.read_csv(f"{OUT}/subdistricts.csv")
ov = stats.get("overture", {})
sub_rows = "\n".join(
    f"| {r['نام']} | {r['نوع']} | {r['مساحت داخل منطقه (کیلومترمربع)']} |"
    for _, r in subs[subs["نوع"].isin(["ناحیه", "محله"])].iterrows())

top_cat = stats["top_categories"][:15]
top_street = stats["top_streets"][:15]
groups = stats["groups"]

rows_cat = "\n".join(f"| {c} | {n} |" for c, n in top_cat)
rows_st = "\n".join(f"| {s} | {round(m):,} |" for s, m in top_street)
rows_grp = "\n".join(f"| {g} | {n} |" for g, n in groups)
nb_list = "، ".join(f"**{r['نام']}**" for _, r in nb.sort_values("نام").head(40).iterrows() if isinstance(r["نام"], str))

report = f"""# داده‌های منطقه ۱۶ شهرداری تهران — استخراج کامل از OpenStreetMap و Overture Maps

**تاریخ استخراج:** ۱۱ دسامبر ۲۰۲۶
**مرجع مرز:** OpenStreetMap relation/6729110 (admin_level=9، «منطقه ۱۶ شهر تهران»، Wikidata Q5664810)
**مساحت محدوده:** حدود ۱۶٫۴۷ کیلومترمربع
**محدوده جغرافیایی:** طول ۵۱٫۳۸۲ تا ۵۱٫۴۳۶ شرقی، عرض ۳۵٫۶۱۴ تا ۳۵٫۶۶۰ شمالی

## نکته مهم درباره «گوگل مپ»

داده‌های گوگل مپ با خزش (scraping) قابل استخراج نیست: شرایط استفاده گوگل این کار را ممنوع می‌کند و
دسترسی برنامه‌ای تنها از راه Google Places API با کلید و صورتحساب ممکن است. این پژوهش به همین دلیل
از **OpenStreetMap** استفاده می‌کند؛ پایگاه داده باز و آزاد که بخش بزرگی از همان اطلاعات (نام، نشانی،
تلفن، دسته، مختصات) را دارد و اجازه ذخیره و بازنشر می‌دهد. اگر کلید Google Places API بدهید، می‌توان
همین خط لوله را روی گوگل اجرا کرد و دو منبع را کنار هم گذاشت.

## منابع داده

| لایه | منبع | مجوز |
|---|---|---|
| نقاط خدماتی، معابر، کاربری زمین، حمل‌ونقل | OpenStreetMap | ODbL |
| مکان‌ها (نام، تلفن، وب‌سایت) | Overture Maps — Places | CDLA-Permissive 2.0 |
| نقشه ساختمان‌ها | Overture Maps — Buildings (فوت‌پرینت گوگل و مایکروسافت) | CDLA-Permissive 2.0 |
| مرز نواحی و محله‌ها | Overture Maps — Divisions | CDLA-Permissive 2.0 |
| مرز منطقه ۱۶ | OpenStreetMap relation/6729110 | ODbL |

## خلاصه اعداد

| شاخص | تعداد |
|---|---|
| کل اشیای دارای داده (OSM) | {stats['objects']:,} |
| نقاط خدماتی و تجاری (POI) | {stats['pois']:,} |
| معابر و خیابان‌ها (قطعه‌خط) | {stats['streets']:,} |
| ساختمان | {stats['buildings']:,} |
| ساختمان از OSM | {stats.get('buildings_osm', 0):,} |
| ساختمان از Overture (اضافه‌شده) | {ov.get('buildings', 0):,} |
| مکان جدید از Overture | {ov.get('places_new', 0):,} |
| کل رکوردهای یکپارچه (همه لایه‌ها) | {stats['pois'] + stats['streets'] + stats['buildings'] + stats['landuse_areas'] + stats['transport'] + stats['neighbourhoods']:,} |
| پهنه کاربری زمین | {stats['landuse_areas']:,} |
| داده حمل‌ونقل عمومی | {stats['transport']:,} |
| محله و نقطه شهری | {stats['neighbourhoods']:,} |
| سایر اشیای دارای برچسب | {stats['others']:,} |
| خیابان‌های نام‌دار یکتا | {stats['named_streets']:,} |
| طول کل معابر نام‌دار | {stats['street_length_total_m']:,} متر |
| ناحیه شهرداری | {stats['subdistricts']} |

## دسته‌بندی موضوعی

{rows_grp}

## پرتکرارترین زیردسته‌ها

| زیردسته | تعداد |
|---|---|
{rows_cat}

## بلندترین خیابان‌ها (بر اساس مجموع طول قطعات)

| خیابان | طول (متر) |
|---|---|
{rows_st}

## نواحی و محله‌ها

| نام | نوع | مساحت داخل منطقه (کیلومترمربع) |
|---|---|---|
{sub_rows}

## محله‌ها و نقاط شهری ثبت‌شده (نقاط نام‌دار OSM)

{nb_list}

## نقشه

![نقشه منطقه ۱۶ با نقاط داده](map_static.png)

مرز قرمز، نقاط آبی. نقشه تعاملی با کاشی‌های خیابان در `output/map.html` است (برای نمایش به اینترنت نیاز دارد).
همین تصویر با `output/map_static.png` ذخیره شده است.

## فایل‌های خروجی

| فایل | محتوا |
|---|---|
| `output/district16_dataset.xlsx` | کارپوشه اکسل با شیت‌های خلاصه، POI، خیابان‌ها، ساختمان‌ها، کاربری زمین، حمل‌ونقل، محله‌ها |
| `output/pois.csv` | {stats['pois']:,} نقطه خدماتی/تجاری با نام، دسته فارسی، نشانی، تلفن، وب‌سایت، ساعت کاری، مختصات |
| `output/streets.csv` | {stats['streets']:,} قطعه معبر با نوع، طول، سطح، خطوط، یک‌طرفه، سرعت مجاز |
| `output/buildings.csv` | {stats['buildings']:,} ساختمان با نوع، طبقات، مساحت |
| `output/landuse.csv` | {stats['landuse_areas']:,} پهنه کاربری (پارک، مسکونی، صناعتی و…) با مساحت |
| `output/transport.csv` | {stats['transport']:,} رکورد حمل‌ونقل عمومی (ایستگاه، سکو، پارکینگ، پمپ بنزین) |
| `output/neighbourhoods.csv` | {stats['neighbourhoods']:,} محله و نقطه شهری |
| `output/subdistricts.csv` / `.geojson` | ۶ ناحیه و ۹ محله با هندسه و مساحت |
| `output/buildings.geojson` | هندسه {ov.get('buildings', 0):,} ساختمان Overture |
| `output/all_objects.csv` | همه {stats['objects']:,} شیء با تمام برچسب‌های خام |
| `output/district16_all.geojson` | هندسه کامل همه اشیا برای GIS |
| `output/map.html` | نقشه تعاملی با مرز منطقه و نقاط |
| `output/map_static.png` | تصویر نقشه مرز و نقاط |
| `output/summary_stats.json` | آمار ماشین‌خوان |

## روش کار

1. دریافت استخراج شهر تهران از BBBike (فایل PBF، ۱۳٫۹ مگابایت).
2. یافتن رابطه مرز منطقه ۱۶ در OSM و ساخت چندضلعی با `shapely`.
3. اسکن کامل فایل با `osmium` و نگه‌داشتن هر گره، راه و رابطه‌ای که هندسه‌اش با چندضلعی منطقه تلاقی دارد.
4. دریافت داده Overture Maps (نسخه ۲۰۲۶-۱۰-۲۱) با DuckDB از S3: مکان‌ها، فوت‌پرینت ساختمان‌ها و مرز نواحی.
5. حذف تکرارها (نام یکسان در شعاع ۱۲۰ متر برای مکان‌ها، مرکز یکسان برای ساختمان‌ها) و اتصال هر شیء به ناحیه و محله.
6. نرمال‌سازی برچسب‌ها، ترجمه دسته‌ها به فارسی و ساخت CSV، GeoJSON، اکسل و نقشه.

## محدودیت‌ها و کیفیت داده

- پوشش OSM در تهران کامل نیست؛ به‌ویژه ساختمان‌ها (فقط {stats.get('buildings_osm', 0):,} مورد در OSM). با افزودن فوت‌پرینت‌های Overture شمار ساختمان‌ها به {stats['buildings']:,} رسید.
- Overture Maps در ایران پوشش کم دارد: فقط {ov.get('places_new', 0) + ov.get('places_merged', 0):,} مکان در این محدوده یافت شد و ۱ مورد با OSM ادغام شد. برای پوشش کامل کسب‌وکارها هنوز به Google Places API نیاز است.
- بخشی از POIها نام ندارند ({stats['pois'] - int(poi['نام'].notna().sum()):,} مورد) و تنها با برچسب دسته مشخص شده‌اند.
- تلفن برای {int(poi['تلفن'].notna().sum()):,} مورد، وب‌سایت برای {int(poi['وب‌سایت'].notna().sum()):,} مورد و نشانی برای {int(poi['آدرس'].notna().sum()):,} مورد از {stats['pois']:,} POI موجود است.
- مرز رابطه OSM ممکن است با مرز رسمی شهرداری چند متر اختلاف داشته باشد؛ اشیای نزدیک مرز ممکن است جا افتاده یا اضافه باشند.
- داده OSM تحت مجوز ODbL است؛ ذکر «© OpenStreetMap contributors» الزامی است. داده Overture تحت CDLA-Permissive 2.0 است.

## بازتولید

```bash
python3 -m venv .venv && .venv/bin/pip install osmium shapely pandas openpyxl
.venv/bin/python 01_find_district.py   # شناسایی رابطه مرز
.venv/bin/python 02_boundary.py        # ساخت چندضلعی
.venv/bin/python 03_extract.py         # استخراج کامل
.venv/bin/python 04_export.py          # CSV / اکسل / GeoJSON
.venv/bin/python 05_report.py          # نقشه و گزارش
```
"""
open(f"{OUT}/report_fa.md", "w", encoding="utf-8").write(report)
print("wrote map.html and report_fa.md; points:", len(pts))
