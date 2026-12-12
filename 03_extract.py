"""Extract every tagged OSM object inside Tehran district 16.

Output: data/raw/features.jsonl  (one JSON per object, full tags + geometry)
"""
import json
import os
from collections import Counter

import osmium
from shapely import wkt
from shapely.geometry import LineString, Point, Polygon
from shapely.prepared import prep

PBF = "data/tehran.osm.pbf"
OUT = "data/raw/features.jsonl"
os.makedirs("data/raw", exist_ok=True)

district = wkt.loads(open("data/district16.wkt").read())
prepared = prep(district)
MINX, MINY, MAXX, MAXY = district.bounds

# node id -> (lon, lat) for every node in the file (needed to assemble ways)
coords = {}
print("pass 1: caching node coordinates ...")


class NH(osmium.SimpleHandler):
    def node(self, n):
        loc = n.location
        if loc.valid():
            coords[n.id] = (round(loc.lon, 7), round(loc.lat, 7))


NH().apply_file(PBF, locations=False)
print("nodes cached:", len(coords))

stats = Counter()
out = open(OUT, "w", encoding="utf-8")


def wr(kind, oid, tags, geom, center, extra=None):
    rec = {"osm": "%s/%d" % (kind, oid), "tags": tags,
           "geom_type": geom["type"], "coords": geom["coordinates"],
           "lon": round(center[0], 7), "lat": round(center[1], 7)}
    if extra:
        rec.update(extra)
    out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    stats[kind] += 1


def in_bbox(x, y):
    return MINX <= x <= MAXX and MINY <= y <= MAXY


class H(osmium.SimpleHandler):
    def node(self, n):
        if not n.tags:
            return
        c = coords.get(n.id)
        if not c or not in_bbox(*c):
            return
        p = Point(c)
        if not prepared.contains(p):
            return
        wr("node", n.id, {k: v for k, v in n.tags},
           {"type": "Point", "coordinates": list(c)}, c)

    def way(self, w):
        if not w.tags:
            return
        pts = [coords[n.ref] for n in w.nodes if n.ref in coords]
        if len(pts) < 2:
            return
        if not any(in_bbox(*p) for p in pts):
            return
        closed = pts[0] == pts[-1] and len(pts) >= 4
        geom = Polygon(pts) if closed else LineString(pts)
        if not geom.is_valid:
            geom = geom.buffer(0)
        if geom.is_empty or not prepared.intersects(geom):
            return
        c = geom.representative_point()
        extra = {}
        if closed:
            extra["area_m2"] = round(geom.area * 111320 * 111320 * 0.81, 1)
        else:
            extra["length_m"] = round(geom.length * 111320 * 0.81, 1)
        wr("way", w.id, {k: v for k, v in w.tags},
           {"type": "Polygon" if closed else "LineString",
            "coordinates": pts if len(pts) <= 1500 else pts[:1500]},
           (c.x, c.y), extra)

    def relation(self, r):
        if not r.tags:
            return
        pts = []
        for m in r.members:
            if m.type == "n":
                c = coords.get(m.ref)
                if c:
                    pts.append(c)
        if not pts:
            return
        c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        if not in_bbox(*c):
            return
        p = Point(c)
        if not prepared.contains(p):
            return
        wr("relation", r.id, {k: v for k, v in r.tags},
           {"type": "Point", "coordinates": list(c)}, c)


print("pass 2: extracting objects ...")
H().apply_file(PBF, locations=False)
out.close()
print(dict(stats), "total:", sum(stats.values()))
json.dump(dict(stats), open("data/raw/extract_stats.json", "w"))
