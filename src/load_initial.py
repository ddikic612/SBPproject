"""
Faza 1 — inicijalno punjenje MongoDB baze iz CSV-a.

Čita CSV u chunk-ovima (da ne puni RAM celim fajlom od 5M redova),
mapira svaki red u dokument po inicijalnoj logičkoj šemi (slajd 7
prezentacije): jedna kolekcija `users` sa poljima grupisanim u
pod-dokumente digital_behavior / productivity / wellbeing / outcomes.

Namerno se NE kreiraju sekundarni indeksi ovde — to je deo faze
optimizacije, da "before" merenja performansi budu iskrena (realan
COLLSCAN), a ne veštački dobra.
"""

import math
import time

import pandas as pd
from pymongo import MongoClient
from pymongo.errors import BulkWriteError

from config import CHUNK_SIZE, COLLECTION_V1, CSV_PATH, DB_NAME, MONGO_URI


def _f(v):
    """float ili None ako nedostaje (~2% NaN u nekim kolonama izvornog CSV-a)."""
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)


def _i(v):
    """int ili None ako nedostaje."""
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else int(v)


def _b(v):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else bool(v)


def row_to_document(row) -> dict:
    return {
        "_id": int(row.user_id),
        "age": _i(row.age),
        "occupation": row.occupation,
        "work_mode": row.work_mode,
        "device_usage_type": row.device_usage_type,
        "digital_behavior": {
            "daily_screen_time": _f(row.daily_screen_time),
            "social_media_hours": _f(row.social_media_hours),
            "doomscrolling_duration": _f(row.doomscrolling_duration),
            "app_switch_frequency": _i(row.app_switch_frequency),
            "notification_count": _i(row.notification_count),
            "smartphone_unlocks": _i(row.smartphone_unlocks),
            "late_night_device_usage": _b(row.late_night_device_usage),
        },
        "productivity": {
            "focus_sessions": _i(row.focus_sessions),
            "deep_work_hours": _f(row.deep_work_hours),
            "distraction_frequency": _i(row.distraction_frequency),
            "task_completion_rate": _f(row.task_completion_rate),
            "concentration_score": _f(row.concentration_score),
            "score": _f(row.productivity_score),
            "category": row.productivity_category,
        },
        "wellbeing": {
            "sleep_hours": _f(row.sleep_hours),
            "sleep_quality": _f(row.sleep_quality),
            "caffeine_intake": _i(row.caffeine_intake),
            "physical_activity": _f(row.physical_activity),
            "stress_level": _i(row.stress_level),
            "workspace_quality": _f(row.workspace_quality),
            "meeting_hours": _f(row.meeting_hours),
            "internet_stability": _i(row.internet_stability),
            "remote_work_days": _i(row.remote_work_days),
        },
        "outcomes": {
            "motivation_level": _f(row.motivation_level),
            "mental_fatigue": _i(row.mental_fatigue),
            "emotional_exhaustion": _i(row.emotional_exhaustion),
            "work_satisfaction": _i(row.work_satisfaction),
            "mental_state": row.mental_state,
            "burnout_risk": _f(row.burnout_risk),
        },
    }


def main():
    client = MongoClient(MONGO_URI)
    col = client[DB_NAME][COLLECTION_V1]

    existing = col.estimated_document_count()
    print(f"Kolekcija '{COLLECTION_V1}' trenutno ima {existing:,} dokumenata.")

    start = time.perf_counter()
    total_inserted = 0
    total_skipped_dupes = 0

    reader = pd.read_csv(CSV_PATH, chunksize=CHUNK_SIZE)
    for chunk_idx, chunk in enumerate(reader, start=1):
        docs = [row_to_document(row) for row in chunk.itertuples(index=False)]
        try:
            result = col.insert_many(docs, ordered=False)
            total_inserted += len(result.inserted_ids)
        except BulkWriteError as bwe:
            inserted = bwe.details.get("nInserted", 0)
            dupes = sum(
                1 for e in bwe.details.get("writeErrors", []) if e.get("code") == 11000
            )
            other_errors = [
                e for e in bwe.details.get("writeErrors", []) if e.get("code") != 11000
            ]
            if other_errors:
                raise
            total_inserted += inserted
            total_skipped_dupes += dupes

        if chunk_idx % 10 == 0:
            elapsed = time.perf_counter() - start
            print(
                f"  chunk {chunk_idx}: {total_inserted:,} upisano "
                f"({total_skipped_dupes:,} duplikata preskočeno), {elapsed:.1f}s"
            )

    elapsed = time.perf_counter() - start
    final_count = col.count_documents({})
    print(f"\nGotovo za {elapsed:.1f}s.")
    print(f"Upisano u ovom pokretanju: {total_inserted:,} (duplikata preskočeno: {total_skipped_dupes:,})")
    print(f"Ukupno dokumenata u kolekciji: {final_count:,}")


if __name__ == "__main__":
    main()
