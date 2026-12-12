"""Pull Overture Maps data (places, building footprints, divisions) for district 16."""
import sys

import duckdb

REL = "2026-10-21.0"
B = f"s3://overturemaps-us-west-2/release/{REL}"
wkt = open("data/district16.wkt").read()
part = sys.argv[1]

con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial;")
con.execute("SET memory_limit='1500MB'; SET threads=2; SET preserve_insertion_order=false;")
con.execute("CREATE TABLE district AS SELECT ST_GeomFromText(?) AS g", [wkt])

if part == "places":
    con.execute(f"""
    COPY (
      SELECT id, names.primary AS name, basic_category AS category,
             taxonomy.primary AS detailed_category, confidence,
             phones[1] AS phone, websites[1] AS website,
             addresses[1].freeform AS address, brand.names.primary AS brand,
             operating_status, ST_X(geometry) AS lon, ST_Y(geometry) AS lat
      FROM read_parquet('{B}/theme=places/type=place/*', hive_partitioning=1)
      WHERE ST_Within(geometry, (SELECT g FROM district))
    ) TO 'data/overture_places.parquet' (FORMAT PARQUET)
    """)
    print("places:", con.execute("SELECT count(*) FROM 'data/overture_places.parquet'").fetchone()[0])

elif part == "buildings":
    con.execute(f"""
    COPY (
      SELECT id, names.primary AS name, class, subtype, height, num_floors,
             ST_X(ST_Centroid(geometry)) AS lon, ST_Y(ST_Centroid(geometry)) AS lat,
             ST_AsWKB(geometry) AS geom_wkb
      FROM read_parquet('{B}/theme=buildings/type=building/*', hive_partitioning=1)
      WHERE ST_Within(geometry, (SELECT g FROM district))
    ) TO 'data/overture_buildings.parquet' (FORMAT PARQUET)
    """)
    print("buildings:", con.execute("SELECT count(*) FROM 'data/overture_buildings.parquet'").fetchone()[0])

elif part == "divisions":
    div = con.execute(f"""
      SELECT id, names.primary AS name, subtype, class,
             ST_AsText(geometry) AS wkt
      FROM read_parquet('{B}/theme=divisions/type=division_area/*', hive_partitioning=1)
      WHERE ST_Intersects(geometry, (SELECT g FROM district))
        AND subtype IN ('microhood','neighborhood','macrohood','localadmin')
    """).fetchall()
    import json
    json.dump([{"id": r[0], "name": r[1], "subtype": r[2], "class": r[3], "wkt": r[4]}
               for r in div], open("data/overture_divisions.json", "w"), ensure_ascii=False)
    print("divisions:", len(div), [(r[1], r[2]) for r in div][:40])
