"""How the newest places release differs from the one before it: by source, by confidence, and by how
many places have the same name within 60 m of another (a sign of one place listed twice)."""

import sys
import urllib.request
import re

import duckdb

BOX = (-0.52, 51.28, 0.34, 51.70)
LIST = "https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/?list-type=2&delimiter=%2F&prefix=release%2F"
names = sorted(re.findall(r"<Prefix>release/([\d.-]+)/</Prefix>", urllib.request.urlopen(LIST, timeout=60).read().decode()))
print("releases held:", names)
con = duckdb.connect()
con.sql("SET enable_progress_bar=false; INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
w, s, e, n = BOX
KINDS = {  # the categories that the pipeline counts
    "grocery": "category IN ('supermarket','grocery_store','convenience_store','greengrocer') OR category LIKE '%\\_grocery\\_store' ESCAPE '\\'",
    "cafes": "category IN ('cafe','coffee_shop','tea_room','bubble_tea_shop')",
    "nightlife": "category IN ('bar','pub','nightclub','dance_club','cocktail_bar','wine_bar')",
    "restaurants": "category = 'restaurant' OR category LIKE '%\\_restaurant' ESCAPE '\\'",
    "all": "true",
}
for i, name in enumerate(names[-2:]):
    con.sql(f"""CREATE TABLE p{i} AS SELECT id, bbox.xmin lng, bbox.ymin lat, lower(names.primary) AS name,
        taxonomy.primary AS category, confidence, sources[1].dataset AS dataset, coalesce(operating_status,'none') st
        FROM read_parquet('s3://overturemaps-us-west-2/release/{name}/theme=places/type=place/*', hive_partitioning=1)
        WHERE bbox.xmin BETWEEN {w} AND {e} AND bbox.ymin BETWEEN {s} AND {n}""")
    print("\n==", name)
    con.sql(f"SELECT st, count(*) n FROM p{i} GROUP BY 1 ORDER BY 2 DESC").show()
    con.sql(f"DELETE FROM p{i} WHERE st='permanently_closed'")
    con.sql(f"SELECT dataset, count(*) n, round(avg(confidence),3) conf, sum((confidence<0.5)::int) low FROM p{i} GROUP BY 1 ORDER BY 2 DESC").show()
    for kind, where in KINDS.items():
        total, low = con.sql(f"SELECT count(*), sum((confidence<0.5)::int) FROM p{i} WHERE {where}").fetchall()[0]
        twins = con.sql(f"""WITH q AS (SELECT id, name, lng, lat FROM p{i} WHERE ({where}) AND name IS NOT NULL)
            SELECT count(DISTINCT a.id) FROM q a JOIN q b ON a.name=b.name AND a.id>b.id
            AND abs(a.lat-b.lat)<0.00054 AND abs(a.lng-b.lng)<0.00087""").fetchall()[0][0]
        print(f"{kind:12} places {total:8}  confidence under 0.5 {low:7}  same name within 60 m {twins:6} ({twins/total:.1%})")
        rows = con.sql(f"SELECT dataset, count(*) n FROM p{i} WHERE {where} GROUP BY 1 ORDER BY 2 DESC").fetchall()
        print("             by source:", ", ".join(f"{d} {c}" for d, c in rows))
    for kind in ("grocery", "cafes", "nightlife"):
        for source in ("BrightQuery", "meta"):
            some = con.sql(f"SELECT name, category, round(confidence,2) FROM (SELECT * FROM p{i} WHERE ({KINDS[kind]}) AND dataset='{source}' ORDER BY hash(id) LIMIT 12)").fetchall()
            print(f"  a dozen {source} {kind}:", some)
    if i:
        print("in this one and not the one before, by source and mean confidence:")
        con.sql(f"SELECT dataset, count(*) n, round(avg(confidence),2) conf FROM p{i} WHERE id NOT IN (SELECT id FROM p{i-1}) GROUP BY 1 ORDER BY 2 DESC").show()
        print("gone since the one before:", con.sql(f"SELECT count(*) FROM p{i-1} WHERE id NOT IN (SELECT id FROM p{i})").fetchall()[0][0])
sys.stdout.flush()
