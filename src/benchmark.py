"""
Faza 3 — merenje performansi upita i uočavanje uskih grla.

Za svaki upit:
  - wall-clock vreme izvršavanja (nekoliko ponavljanja, uzima se min i medijana)
  - explain("executionStats") statistika: koji tip skena (COLLSCAN/IXSCAN),
    koliko dokumenata/ključeva je pregledano naspram vraćenih

Rezultat se čuva kao JSON u results/, da bi kasnije mogao da se poredi
sa rezultatima nakon optimizacije (Faza 6).
"""

import json
import statistics
import time
from pathlib import Path

from pymongo import MongoClient

from config import DB_NAME, MONGO_URI, PROJECT_ROOT

RESULTS_DIR = PROJECT_ROOT / "results"
REPEATS = 3


def _walk_explain(obj, stages, agg):
    """Rekurzivno obilazi explain() izlaz (ugnježdena struktura se razlikuje
    zavisno od toga da li se pipeline optimizuje u jedan $cursor stage ili
    ostaje raščlanjen) i skuplja stage imena + max totalDocsExamined/
    totalKeysExamined pronađene bilo gde u stablu."""
    if isinstance(obj, dict):
        if isinstance(obj.get("stage"), str):
            stages.append(obj["stage"])
        if "totalDocsExamined" in obj:
            agg["docsExamined"] = max(agg["docsExamined"], obj["totalDocsExamined"])
        if "totalKeysExamined" in obj:
            agg["keysExamined"] = max(agg["keysExamined"], obj["totalKeysExamined"])
        if "nReturned" in obj:
            agg["returned"] = max(agg["returned"], obj["nReturned"])
        for v in obj.values():
            _walk_explain(v, stages, agg)
    elif isinstance(obj, list):
        for item in obj:
            _walk_explain(item, stages, agg)


def explain_query(db, collection_name, pipeline, hint=None):
    explain_body = {"aggregate": collection_name, "pipeline": pipeline, "cursor": {}}
    if hint:
        explain_body["hint"] = hint
    raw = db.command(
        {"explain": explain_body, "verbosity": "executionStats"}
    )
    stages = []
    agg = {"docsExamined": 0, "keysExamined": 0, "returned": 0}
    _walk_explain(raw, stages, agg)
    return {
        "stages": sorted(set(stages)),
        "uses_collscan": "COLLSCAN" in stages,
        "uses_ixscan": "IXSCAN" in stages,
        "totalDocsExamined": agg["docsExamined"],
        "totalKeysExamined": agg["keysExamined"],
        "nReturned": agg["returned"],
    }


def time_query(collection, pipeline, repeats=REPEATS, hint=None):
    times = []
    kwargs = {"hint": hint} if hint else {}
    for _ in range(repeats):
        start = time.perf_counter()
        # consume ceo kursor - lenji cursor bi inače merio samo prvi batch
        list(collection.aggregate(pipeline, **kwargs))
        times.append(time.perf_counter() - start)
    return {
        "runs_seconds": [round(t, 4) for t in times],
        "min_seconds": round(min(times), 4),
        "median_seconds": round(statistics.median(times), 4),
    }


def run_benchmark(queries: dict, db_name: str, collection_name: str, label: str, hints: dict = None):
    client = MongoClient(MONGO_URI)
    db = client[db_name]
    col = db[collection_name]
    hints = hints or {}

    results = {}
    for name, pipeline in queries.items():
        hint = hints.get(name)
        print(f"[{label}] benchmarking {name} {f'(hint={hint})' if hint else ''} ...")
        explain_stats = explain_query(db, collection_name, pipeline, hint=hint)
        timing_stats = time_query(col, pipeline, hint=hint)
        results[name] = {"explain": explain_stats, "timing": timing_stats}
        print(
            f"    stages={explain_stats['stages']} "
            f"docsExamined={explain_stats['totalDocsExamined']:,} "
            f"nReturned={explain_stats['nReturned']:,} "
            f"median={timing_stats['median_seconds']}s"
        )

    RESULTS_DIR.mkdir(exist_ok=True)
    out_path = RESULTS_DIR / f"results_{label}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nRezultati sačuvani u {out_path}")
    return results


if __name__ == "__main__":
    from config import COLLECTION_V1
    from queries_v1 import QUERIES as QUERIES_V1

    run_benchmark(QUERIES_V1, DB_NAME, COLLECTION_V1, label="before")

    from config import COLLECTION_V2
    from queries_v2 import HINTS as HINTS_V2
    from queries_v2 import QUERIES as QUERIES_V2

    run_benchmark(QUERIES_V2, DB_NAME, COLLECTION_V2, label="after", hints=HINTS_V2)
