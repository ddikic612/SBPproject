"""
Faza 5 — prerada upita da rade nad optimizovanom (v2) šemom.

Ovo je RUČNA prerada (nema automatske transformacije od strane MongoDB-a):
iste poslovne pipeline-ove iz queries_v1.py ovde prepisujemo tako da:
  - gađaju top-level polja umesto ugnježdenih putanja (npr. "$stress_level"
    umesto "$wellbeing.stress_level") — poklapa se sa indeksima iz
    migrate_optimize.py, pa upit može da bude "covered" (odgovoren
    direktno iz indeksa, bez čitanja BSON dokumenata)
  - Q3 koristi $group po predračunatom `age_group` polju umesto $bucket
    (bucket granice su identične onima iz queries_v1, pa je rezultat
    business-wise ekvivalentan)
  - Q5 $match uslov MORA biti identičan Q5_PARTIAL_FILTER iz
    migrate_optimize.py da bi MongoDB planer prepoznao da sme da koristi
    partial indeks; $sum ide direktno na predračunato `is_high_risk`
    polje umesto $cond u letu
"""

QUERY_1_PRODUCTIVITY_BY_WORK_MODE = [
    {
        "$group": {
            "_id": "$work_mode",
            "avg_productivity_score": {"$avg": "$productivity_score"},
            "broj_korisnika": {"$sum": 1},
        }
    },
    {"$sort": {"avg_productivity_score": -1}},
]


QUERY_2_CATEGORY_BY_OCCUPATION = [
    {
        "$group": {
            "_id": {
                "occupation": "$occupation",
                "category": "$productivity_category",
            },
            "broj_korisnika": {"$sum": 1},
        }
    },
    {
        "$group": {
            "_id": "$_id.occupation",
            "kategorije": {
                "$push": {
                    "category": "$_id.category",
                    "broj_korisnika": "$broj_korisnika",
                }
            },
            "ukupno": {"$sum": "$broj_korisnika"},
        }
    },
    {"$sort": {"_id": 1}},
]


QUERY_3_BURNOUT_BY_AGE_GROUP = [
    {
        "$group": {
            "_id": "$age_group",
            "avg_burnout_risk": {"$avg": "$burnout_risk"},
            "broj_korisnika": {"$sum": 1},
        }
    },
    {"$sort": {"_id": 1}},
]


QUERY_4_STRESS_FATIGUE_EXHAUSTION_LATE_NIGHT = [
    {"$match": {"late_night_device_usage": True}},
    {
        "$group": {
            "_id": {
                "stress_level": "$stress_level",
                "mental_fatigue": "$mental_fatigue",
            },
            "avg_emotional_exhaustion": {"$avg": "$emotional_exhaustion"},
            "broj_korisnika": {"$sum": 1},
        }
    },
    {"$sort": {"_id.stress_level": 1, "_id.mental_fatigue": 1}},
]


# MORA biti identično migrate_optimize.Q5_PARTIAL_FILTER da bi planner
# mogao da iskoristi partial indeks idx_q5_high_risk_profile
QUERY_5_HIGH_RISK_PROFILE_SHARE_BY_OCCUPATION = [
    {
        "$match": {
            "sleep_hours": {"$lt": 6},
            "stress_level": {"$gt": 7},
            "daily_screen_time": {"$gt": 9},
        }
    },
    {
        "$group": {
            "_id": "$occupation",
            "broj_u_profilu": {"$sum": 1},
            "broj_visokog_rizika": {"$sum": "$is_high_risk"},
        }
    },
    {
        "$project": {
            "broj_u_profilu": 1,
            "broj_visokog_rizika": 1,
            "udeo_visokog_rizika": {
                "$round": [
                    {"$divide": ["$broj_visokog_rizika", "$broj_u_profilu"]},
                    3,
                ]
            },
        }
    },
    {"$sort": {"udeo_visokog_rizika": -1}},
]


QUERIES = {
    "q1_productivity_by_work_mode": QUERY_1_PRODUCTIVITY_BY_WORK_MODE,
    "q2_category_by_occupation": QUERY_2_CATEGORY_BY_OCCUPATION,
    "q3_burnout_by_age_group": QUERY_3_BURNOUT_BY_AGE_GROUP,
    "q4_stress_fatigue_exhaustion_late_night": QUERY_4_STRESS_FATIGUE_EXHAUSTION_LATE_NIGHT,
    "q5_high_risk_profile_share_by_occupation": QUERY_5_HIGH_RISK_PROFILE_SHARE_BY_OCCUPATION,
}

# Empirijski nalaz (Faza 6): MongoDB-ov agregacioni planer NE bira sam
# covering/partial indeks za ove upite — $group bez dovoljno selektivnog
# $match-a nema "signal" po kom bi IXSCAN ocenio kao jeftiniji od COLLSCAN
# (za Q1-Q3 nema $match uopšte; za Q5 $match postoji, ali planner ni tu
# ne prepoznaje da odgovara partial indeksu bez eksplicitnog hint-a).
# Bez ovog hint-a indeksi bi ostali "mrtvi" uprkos tome što postoje.
HINTS = {
    "q1_productivity_by_work_mode": "idx_work_mode__score",
    "q2_category_by_occupation": "idx_occupation__category",
    "q3_burnout_by_age_group": "idx_age_group__burnout",
    "q4_stress_fatigue_exhaustion_late_night": "idx_latenight__stress__fatigue__exhaustion",
    "q5_high_risk_profile_share_by_occupation": "idx_q5_high_risk_profile",
}


if __name__ == "__main__":
    from pymongo import MongoClient

    from config import COLLECTION_V2, DB_NAME, MONGO_URI

    col = MongoClient(MONGO_URI)[DB_NAME][COLLECTION_V2]
    for name, pipeline in QUERIES.items():
        print(f"\n=== {name} ===")
        for doc in col.aggregate(pipeline):
            print(doc)
