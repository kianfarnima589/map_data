"""Find the OSM boundary relation for Tehran district 16 (منطقه ۱۶)."""
import osmium

PBF = "data/tehran.osm.pbf"


def digits(s):
    return s.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))


class H(osmium.SimpleHandler):
    def relation(self, r):
        t = r.tags
        if t.get("boundary") != "administrative":
            return
        name = t.get("name") or ""
        en = t.get("name:en") or ""
        n = digits(name) + " " + en
        if "16" not in n:
            return
        print(r.id, "| lvl", t.get("admin_level"), "|", repr(name), "|", repr(en),
              "| members", len(r.members), "|", dict(t))


H().apply_file(PBF, locations=False)
