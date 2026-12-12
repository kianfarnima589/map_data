"""Build the district 16 polygon from relation 6729110 and save as WKT + GeoJSON."""
import json
import osmium
from shapely.geometry import LineString, mapping, Point
from shapely.ops import polygonize, unary_union

PBF = "data/tehran.osm.pbf"
REL_ID = 6729110

member_ways = {}
roles = {}


class RH(osmium.SimpleHandler):
    def relation(self, r):
        if r.id != REL_ID:
            return
        for m in r.members:
            if m.type == "w":
                member_ways[m.ref] = m.role


RH().apply_file(PBF, locations=False)
print("member ways:", len(member_ways))


class WH(osmium.SimpleHandler):
    def way(self, w):
        if w.id in member_ways:
            member_ways[w.id] = [(n.lon, n.lat) for n in w.nodes if n.location.valid()]


WH().apply_file(PBF, locations=True)
ways = {k: v for k, v in member_ways.items() if isinstance(v, list)}
print("resolved ways:", len(ways), "coords:", sum(len(v) for v in ways.values()))

lines = [LineString(v) for v in ways.values() if len(v) >= 2]
polys = list(polygonize(unary_union(lines)))
print("polygons:", len(polys))
if not polys:
    raise SystemExit("Failed to close boundary rings")
geom = unary_union(polys)
geom = geom.buffer(0)
print("area km2:", round(geom.area * 111.32 * 111.32 * 0.81, 2), "bounds:", geom.bounds)

open("data/district16.wkt", "w").write(geom.wkt)
json.dump({"type": "Feature", "properties": {"name": "منطقه ۱۶ شهر تهران",
                                             "name_en": "District 16", "osm": "relation/%d" % REL_ID,
                                             "admin_level": "9", "wikidata": "Q5664810"},
           "geometry": mapping(geom)},
          open("data/district16.geojson", "w"), ensure_ascii=False, indent=1)
