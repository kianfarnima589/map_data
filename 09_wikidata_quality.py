"""Wikidata enrichment for OSM objects that carry a wikidata tag, plus a
data-quality / missingness report."""
import json, urllib.parse, urllib.request, time
import pandas as pd

# 1. collect QIDs from OSM features
qid2osm = {}
for line in open("data/raw/features.jsonl", encoding="utf-8"):
    r = json.loads(line)
    q = r["tags"].get("wikidata")
    if q and q.startswith("Q"):
        qid2osm.setdefault(q, []).append(r["osm"])

qids = sorted(qid2osm)
print("unique QIDs:", len(qids))

# 2. query Wikidata in batches
rows = []
batch = 40
for i in range(0, len(qids), batch):
    chunk = qids[i:i+batch]
    vals = " ".join(f"wd:{q}" for q in chunk)
    query = f"""SELECT ?item ?itemLabel ?itemDescription ?image WHERE {{
      VALUES ?item {{ {vals} }}
      OPTIONAL {{ ?item wdt:P18 ?image. }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "fa,en". }}
    }}"""
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": query, "format": "json"})
    req = urllib.request.Request(url, headers={"User-Agent": "freebuff-data/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.load(r)
    for b in d["results"]["bindings"]:
        qid = b["item"]["value"].split("/")[-1]
        rows.append({
            "qid": qid,
            "برچسب ویکی‌داده": b.get("itemLabel", {}).get("value", ""),
            "شرح ویکی‌داده": b.get("itemDescription", {}).get("value", ""),
            "تصویر ویکی‌داده": b.get("image", {}).get("value", ""),
        })
    time.sleep(1)
wd = pd.DataFrame(rows)
wd.to_csv("output/wikidata_enrichment.csv", index=False, encoding="utf-8-sig")
print("wikidata rows:", len(wd))

# 3. map QID back to osm_id and join to master_places
osm2qid = {oid: q for q, oids in qid2osm.items() for oid in oids}
master = pd.read_csv("output/master_places.csv")
for c in ["شناسه ویکی‌داده", "شرح ویکی‌داده"]:
    if c in master.columns:
        master = master.drop(columns=[c])
master["شناسه ویکی‌داده"] = master["osm_id"].map(osm2qid).fillna("")
master = master.merge(wd[["qid", "شرح ویکی‌داده"]], how="left",
                      left_on="شناسه ویکی‌داده", right_on="qid")
master = master.drop(columns=["qid"])
master["شرح ویکی‌داده"] = master["شرح ویکی‌داده"].fillna("")
master.to_csv("output/master_places.csv", index=False, encoding="utf-8-sig")

# 4. data quality report
def missingness(df, name):
    out = {}
    for c in df.columns:
        s = df[c]
        miss = s.isna() | (s.astype(str).str.strip().isin(["", "nan", "None"]))
        out[c] = {"missing": int(miss.sum()), "total": len(df),
                  "missing_pct": round(miss.mean()*100, 1)}
    return {name: out}

pois = pd.read_csv("output/pois.csv")
bld = pd.read_csv("output/buildings.csv")
streets = pd.read_csv("output/streets.csv")
quality = {}
quality.update(missingness(master, "master_places"))
quality.update(missingness(bld, "buildings"))
quality.update(missingness(streets, "streets"))
quality["counts"] = {
    "master_places": len(master),
    "buildings": len(bld),
    "streets": len(streets),
    "transport": len(pd.read_csv("output/transport.csv")),
    "landuse": len(pd.read_csv("output/landuse.csv")),
    "wikidata_enriched": int((master["شناسه ویکی‌داده"] != "").sum()),
}
import json
json.dump(quality, open("output/data_quality.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("quality saved; wikidata enriched:", quality["counts"]["wikidata_enriched"])
