# داده‌های منطقه ۱۶ شهرداری تهران

استخراج کامل داده‌های مکانی منطقه ۱۶ تهران از OpenStreetMap و Overture Maps و ذخیره آن در چند قالب.

- **محدوده:** منطقه ۱۶ شهرداری تهران؛ مرز از `OSM relation/6729110` (admin_level=9)
- **مساحت:** حدود ۱۶٫۴۷ کیلومترمربع
- **حجم داده:** ۸٬۲۲۴ شیء OSM، ۱۰٬۴۰۱ ساختمان (شامل ۹٬۷۲۹ فوت‌پرینت Overture)، ۱٬۰۸۹ نقطه خدماتی؛ در کل ۱۷٬۱۷۵ رکورد
- **تقسیمات:** ۶ ناحیه شهرداری و ۹ محله؛ هر رکورد به ناحیه و محله خود وصل شده است
- **خروجی‌ها:** پوشه `output/`
- **گزارش کامل:** [output/report_fa.md](output/report_fa.md)
- **نقشه تعاملی:** `output/map.html`

## فایل‌ها

| فایل | محتوا |
|---|---|
| `output/district16_dataset.xlsx` | کارپوشه اکسل: خلاصه، POI، خیابان‌ها، ساختمان‌ها، کاربری زمین، حمل‌ونقل، محله‌ها |
| `output/pois.csv` | نقاط خدماتی و تجاری (OSM + Overture) |
| `output/streets.csv` | معابر و خیابان‌ها |
| `output/buildings.csv` | ساختمان‌ها (OSM + فوت‌پرینت Overture) |
| `output/buildings.geojson` | هندسه ساختمان‌های Overture |
| `output/subdistricts.csv` | ۶ ناحیه و ۹ محله با مساحت |
| `output/landuse.csv` | پهنه‌های کاربری زمین |
| `output/transport.csv` | ایستگاه‌ها، سکوها، مسیرهای اتوبوس و مترو، پارکینگ، پمپ بنزین |
| `output/neighbourhoods.csv` | محله‌ها و نقاط شهری |
| `output/all_objects.csv` | همه اشیا با تمام برچسب‌های خام |
| `output/district16_all.geojson` | هندسه کامل برای GIS |
| `output/map.html` | نقشه تعاملی با مرز نواحی |
| `output/map_static.png` | تصویر نقشه |
| `output/summary_stats.json` | آمار ماشین‌خوان |

## اجرای دوباره

```bash
python3 -m venv .venv && .venv/bin/pip install osmium shapely pandas openpyxl
curl -L -o data/tehran.osm.pbf https://download.bbbike.org/osm/bbbike/Tehran/Tehran.osm.pbf
.venv/bin/python 01_find_district.py
.venv/bin/python 02_boundary.py
.venv/bin/python 03_extract.py         # استخراج OSM
.venv/bin/python 06_overture.py places     # مکان‌های Overture
.venv/bin/python 06_overture.py buildings  # فوت‌پرینت ساختمان‌ها
.venv/bin/python 06_overture.py divisions  # مرز نواحی
.venv/bin/python 06b_subdistricts.py       # نواحی و محله‌ها
.venv/bin/python 04_export.py
.venv/bin/python 05_report.py
```

## منبع و مجوز

داده‌های OSM تحت مجوز ODbL هستند؛ ذکر «© OpenStreetMap contributors» لازم است.
داده‌های Overture Maps تحت مجوز CDLA-Permissive 2.0 هستند.
Overture در ایران پوشش کم دارد؛ بیشترین ارزش آن نقشه ساختمان‌ها و مرز نواحی است.
داده گوگل مپ با خزش قابل استخراج نیست (ممنوعیت شرایط استفاده گوگل)؛ برای آن باید Google Places API با کلید استفاده شود.

## غنیسازی عمیق (07_enrich_deep.py)
- اعتبارسنجی مرز OSM با Overture (IoU 99.99%).
- master_places.csv: تاکسونومی یکپارچه، تماس استاندارد، ساعت کاری، اتصال به ساختمان، سطح اطمینان.
- metro_stations.csv / metro_lines.csv (GTFS مترو تهران)، accessibility.csv، population_estimates.csv.
- road_quality.json.

## تحلیل تصمیم (13_decision.py)
- `output/sensitivity_coverage.csv`: پوشش پارک، مدرسه و درمان در ۶ سناریوی فرض جمعیت و ۵ شعاع.
- `output/sensitivity_mc.csv` و `sensitivity_summary.json`: بازه نتیجه در ۳۰۰ نمونه مونته‌کارلو.
- `output/optimal_siting.csv`: سه نقطه برتر برای ساخت پارک، مدرسه یا مرکز درمانی جدید.
- `output/barriers_crossing.csv`: سهم جمعیتی که مسیرش تا هر خدمت از بزرگراه یا ریل می‌گذرد.
- `output/walk_isolation.csv`: ساختمان‌های بیش از ۸۰ متر دور از معبر پیاده.
- `output/priority_index.csv`: شاخص مرکب اولویت برای ۶ ناحیه.
- `output/report_decision_fa.md`: گزارش کوتاه این چهار تحلیل.
