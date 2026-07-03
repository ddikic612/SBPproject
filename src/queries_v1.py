"""
Faza 2 — 5 agregacionih upita nad inicijalnom (v1) šemom, slajd 10:

1. Menadžer tima:   prosečan productivity_score po work_mode
2. Analitičar:      broj korisnika po (occupation, productivity_category)
3. Lekar:           prosečan burnout_risk po starosnim grupama
4. Psiholog:        stress_level + mental_fatigue -> emotional_exhaustion,
                     samo za korisnike koji koriste uređaj kasno noću
5. HR menadžer:      profil (sleep<6h, stress>7, screen_time>9h) -> udeo
                     visokog rizika od burnout-a, po zanimanju
"""

QUERY_1_PRODUCTIVITY_BY_WORK_MODE = [
    {
        "$group": {
            "_id": "$work_mode",
            "avg_productivity_score": {"$avg": "$productivity.score"},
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
                "category": "$productivity.category",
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
        "$bucket": {
            "groupBy": "$age",
            "boundaries": [18, 26, 34, 42, 50, 60],
            "default": "ostalo",
            "output": {
                "avg_burnout_risk": {"$avg": "$outcomes.burnout_risk"},
                "broj_korisnika": {"$sum": 1},
            },
        }
    },
]


QUERY_4_STRESS_FATIGUE_EXHAUSTION_LATE_NIGHT = [
    {"$match": {"digital_behavior.late_night_device_usage": True}},
    {
        "$group": {
            "_id": {
                "stress_level": "$wellbeing.stress_level",
                "mental_fatigue": "$outcomes.mental_fatigue",
            },
            "avg_emotional_exhaustion": {"$avg": "$outcomes.emotional_exhaustion"},
            "broj_korisnika": {"$sum": 1},
        }
    },
    {"$sort": {"_id.stress_level": 1, "_id.mental_fatigue": 1}},
]


QUERY_5_HIGH_RISK_PROFILE_SHARE_BY_OCCUPATION = [
    {
        "$match": {
            "wellbeing.sleep_hours": {"$lt": 6},
            "wellbeing.stress_level": {"$gt": 7},
            "digital_behavior.daily_screen_time": {"$gt": 9},
        }
    },
    {
        "$group": {
            "_id": "$occupation",
            "broj_u_profilu": {"$sum": 1},
            # "visok rizik" = burnout_risk >= 70 (skala 0-100, prag odabran
            # tako da izdvaja gornjih ~18% korisnika — analogno pragu 75 koji
            # dataset koristi za productivity_category == "High")
            "broj_visokog_rizika": {
                "$sum": {
                    "$cond": [{"$gte": ["$outcomes.burnout_risk", 70]}, 1, 0]
                }
            },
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


if __name__ == "__main__":
    from pymongo import MongoClient

    from config import COLLECTION_V1, DB_NAME, MONGO_URI

    col = MongoClient(MONGO_URI)[DB_NAME][COLLECTION_V1]
    for name, pipeline in QUERIES.items():
        print(f"\n=== {name} ===")
        for doc in col.aggregate(pipeline):
            print(doc)
