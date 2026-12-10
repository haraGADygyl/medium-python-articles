"""Show how each database answers 'customer 777's 20 newest parcels' (the `recent` test).

Usage: python explain.py pg|mongo
"""

import sys

from common import mongo_parcels, pg_connect

CUSTOMER = 777


def main() -> None:
    if sys.argv[1] == "pg":
        with pg_connect() as conn:
            plan = conn.execute(f"""
                EXPLAIN (ANALYZE, BUFFERS, COSTS OFF)
                SELECT doc FROM parcel
                WHERE (doc->>'customer')::int = {CUSTOMER}
                ORDER BY doc->>'created_at' DESC LIMIT 20""").fetchall()

        print("\n".join(line for (line,) in plan))
        return

    explained = mongo_parcels(raw=False).find({"customer": CUSTOMER}) \
        .sort("created_at", -1).limit(20).explain()
    stats = explained["executionStats"]
    stage = explained["queryPlanner"]["winningPlan"]
    names = []

    while stage:
        names.append(stage.get("stage") + (f" {stage['indexName']}" if "indexName" in stage else ""))
        stage = stage.get("inputStage")

    print(" <- ".join(names))
    print(f"nReturned {stats['nReturned']}  keysExamined {stats['totalKeysExamined']}  "
          f"docsExamined {stats['totalDocsExamined']}  ms {stats['executionTimeMillis']}")


if __name__ == "__main__":
    main()
