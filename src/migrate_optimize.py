
"""
Faza 4 — restrukturiranje šeme + indeksiranje.

Restrukturiranje (rađeno server-side, agregacionim pipeline-om sa $out,
umesto ponovnog čitanja CSV-a kroz Python):
  - polja koja upiti filtriraju/grupišu (work_mode, occupation,
    productivity_category, stress_level, sleep_hours, daily_screen_time,
    late_night_device_usage, ...) se podižu iz embedded pod-dokumenata na
    top-level — omogućava proste (ne dot-path) compound indekse i,
    najbitnije, COVERING indekse (upit se odgovori direktno iz indeksa,
    bez učitavanja celog BSON dokumenta).
  - dva polja se predračunavaju da upiti ne bi morali da ih računaju
    u letu:
      age_group     — isti raspon kao $bucket iz queries_v1 (Q3), ali kao
                       obično polje po kome se može indeksirati i $group-ovati
      is_high_risk  — 1/0, burnout_risk >= 70 (isti prag kao u queries_v1 Q5)

Indeksi su namenski napravljeni tačno po $match/$group obrascima iz 5
upita (queries_v2.py), uključujući i partial indeks za Q5 (upit uvek
filtrira po istom fiksnom pragu, pa indeks ne mora da sadrži ostatak
kolekcije).
"""

import time

from pymongo import ASCENDING, MongoClient

from config import COLLECTION_V1, COLLECTION_V2, DB_NAME, MONGO_URI

RESTRUCTURE_PIPELINE = [
    {
        "$addFields": {
            "age_group": {
                "$switch": {
                    "branches": [
                        {"case": {"$lt": ["$age", 26]}, "then": "18-25"},
                        {"case": {"$lt": ["$age", 34]}, "then": "26-33"},
                        {"case": {"$lt": ["$age", 42]}, "then": "34-41"},
                        {"case": {"$lt": ["$age", 50]}, "then": "42-49"},
                    ],
                    "default": "50-59",
                }
            },
            "is_high_risk": {
                "$cond": [{"$gte": ["$outcomes.burnout_risk", 70]}, 1, 0]
            },
        }
    },
    {
        "$project": {
            "age": 1,
            "age_group": 1,
            "occupation": 1,
            "work_mode": 1,
            "device_usage_type": 1,
            "daily_screen_time": "$digital_behavior.daily_screen_time",
            "social_media_hours": "$digital_behavior.social_media_hours",
            "doomscrolling_duration": "$digital_behavior.doomscrolling_duration",
            "app_switch_frequency": "$digital_behavior.app_switch_frequency",
            "notification_count": "$digital_behavior.notification_count",
            "smartphone_unlocks": "$digital_behavior.smartphone_unlocks",
            "late_night_device_usage": "$digital_behavior.late_night_device_usage",
            "focus_sessions": "$productivity.focus_sessions",
            "deep_work_hours": "$productivity.deep_work_hours",
            "distraction_frequency": "$productivity.distraction_frequency",
            "task_completion_rate": "$productivity.task_completion_rate",
            "concentration_score": "$productivity.concentration_score",
            "productivity_score": "$productivity.score",
            "productivity_category": "$productivity.category",
            "sleep_hours": "$wellbeing.sleep_hours",
            "sleep_quality": "$wellbeing.sleep_quality",
            "caffeine_intake": "$wellbeing.caffeine_intake",
            "physical_activity": "$wellbeing.physical_activity",
            "stress_level": "$wellbeing.stress_level",
            "workspace_quality": "$wellbeing.workspace_quality",
            "meeting_hours": "$wellbeing.meeting_hours",
            "internet_stability": "$wellbeing.internet_stability",
            "remote_work_days": "$wellbeing.remote_work_days",
            "motivation_level": "$outcomes.motivation_level",
            "mental_fatigue": "$outcomes.mental_fatigue",
            "emotional_exhaustion": "$outcomes.emotional_exhaustion",
            "work_satisfaction": "$outcomes.work_satisfaction",
            "mental_state": "$outcomes.mental_state",
            "burnout_risk": "$outcomes.burnout_risk",
            "is_high_risk": 1,
        }
    },
    {"$out": COLLECTION_V2},
]

# prag Q5 filtera — MORA da se poklapa sa $match u queries_v2.QUERY_5,
# jer planner koristi partial indeks samo ako upit "pokriva" isti uslov
Q5_PARTIAL_FILTER = {
    "sleep_hours": {"$lt": 6},
    "stress_level": {"$gt": 7},
    "daily_screen_time": {"$gt": 9},
}


def restructure(db):
    print(f"Restrukturiranje: {COLLECTION_V1} -> {COLLECTION_V2} (agregacija sa $out) ...")
    start = time.perf_counter()
    db[COLLECTION_V1].aggregate(RESTRUCTURE_PIPELINE)
    elapsed = time.perf_counter() - start
    count = db[COLLECTION_V2].count_documents({})
    print(f"  gotovo za {elapsed:.1f}s, {count:,} dokumenata u '{COLLECTION_V2}'")


def create_indexes(db):
    col = db[COLLECTION_V2]
    print("Kreiranje indeksa na optimizovanoj kolekciji ...")

    specs = [
        # Q1: group by work_mode, avg(productivity_score) — covering index
        ("idx_work_mode__score", [("work_mode", ASCENDING), ("productivity_score", ASCENDING)], {}),
        # Q2: group by (occupation, productivity_category), count — covering
        ("idx_occupation__category", [("occupation", ASCENDING), ("productivity_category", ASCENDING)], {}),
        # Q3: group by age_group, avg(burnout_risk) — covering
        ("idx_age_group__burnout", [("age_group", ASCENDING), ("burnout_risk", ASCENDING)], {}),
        # Q4: match late_night_device_usage, group by (stress_level, mental_fatigue), avg(emotional_exhaustion) — covering
        (
            "idx_latenight__stress__fatigue__exhaustion",
            [
                ("late_night_device_usage", ASCENDING),
                ("stress_level", ASCENDING),
                ("mental_fatigue", ASCENDING),
                ("emotional_exhaustion", ASCENDING),
            ],
            {},
        ),
        # Q5: partial indeks — sadrži SAMO dokumente koji zadovoljavaju fiksni
        # profil (sleep<6h, stress>7, screen_time>9h), pa je mnogogo manji
        # od pune kolekcije i pokriva ceo upit (occupation + is_high_risk)
        (
            "idx_q5_high_risk_profile",
            [("occupation", ASCENDING), ("is_high_risk", ASCENDING)],
            {"partialFilterExpression": Q5_PARTIAL_FILTER},
        ),
    ]

    for name, keys, options in specs:
        start = time.perf_counter()
        col.create_index(keys, name=name, **options)
        elapsed = time.perf_counter() - start
        print(f"  {name}: {keys} {options if options else ''} ({elapsed:.1f}s)")


def main():
    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]
    restructure(db)
    create_indexes(db)
    print("\nGotovo.")


if __name__ == "__main__":
    main()
