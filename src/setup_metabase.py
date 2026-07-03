"""
Faza 7 — vizualizacija rezultata upita u Metabase-u.

Automatizuje ono što bi se inače radilo klikanjem kroz UI:
  - login preko Metabase REST API-ja
  - 5 "pitanja" (cards), svako native MongoDB agregacioni pipeline nad
    users_opt (optimizovana šema), po jedno za svaku od 5 poslovnih
    analiza iz queries_v2.py — ali sa $project na kraju koji spljošti
    _id u imenovana polja, da bi Metabase mogao lepo da iscrta kolone
  - dashboard koji okuplja svih 5 vizualizacija

Kredencijali se čitaju iz env promenljivih (ne čuvaju se u kodu):
  METABASE_EMAIL, METABASE_PASSWORD
"""

import json
import os

import requests

METABASE_URL = "http://127.0.0.1:3000"
DATABASE_NAME = "Digital Burnout (MongoDB)"
COLLECTION_NAME = "users_opt"


def login():
    email = os.environ["METABASE_EMAIL"]
    password = os.environ["METABASE_PASSWORD"]
    resp = requests.post(f"{METABASE_URL}/api/session", json={"username": email, "password": password})
    resp.raise_for_status()
    return resp.json()["id"]


def get_database_id(session):
    resp = requests.get(f"{METABASE_URL}/api/database", headers={"X-Metabase-Session": session})
    resp.raise_for_status()
    for db in resp.json()["data"]:
        if db["name"] == DATABASE_NAME:
            return db["id"]
    raise RuntimeError(f"Baza '{DATABASE_NAME}' nije pronađena u Metabase-u")


def make_native_query(database_id, pipeline):
    return {
        "database": database_id,
        "type": "native",
        "native": {
            "collection": COLLECTION_NAME,
            "query": json.dumps(pipeline),
        },
    }


CARDS = [
    {
        "name": "Q1 — Prosečna produktivnost po tipu rada",
        "description": "Menadžer tima: prosečan productivity_score po work_mode (Remote/Hybrid/Office).",
        "display": "bar",
        "pipeline": [
            {"$group": {"_id": "$work_mode", "avg_productivity_score": {"$avg": "$productivity_score"}, "broj_korisnika": {"$sum": 1}}},
            {"$project": {"_id": 0, "work_mode": "$_id", "avg_productivity_score": {"$round": ["$avg_productivity_score", 2]}, "broj_korisnika": 1}},
            {"$sort": {"avg_productivity_score": -1}},
        ],
        "viz_settings": {
            "graph.dimensions": ["work_mode"],
            "graph.metrics": ["avg_productivity_score"],
        },
    },
    {
        "name": "Q2 — Kategorija produktivnosti po zanimanju",
        "description": "Analitičar: broj korisnika po (occupation, productivity_category).",
        "display": "bar",
        "pipeline": [
            {"$group": {"_id": {"occupation": "$occupation", "category": "$productivity_category"}, "broj_korisnika": {"$sum": 1}}},
            {"$project": {"_id": 0, "occupation": "$_id.occupation", "category": "$_id.category", "broj_korisnika": 1}},
            {"$sort": {"occupation": 1, "category": 1}},
        ],
        "viz_settings": {
            "graph.dimensions": ["occupation", "category"],
            "graph.metrics": ["broj_korisnika"],
            "stackable.stack_type": "stacked",
        },
    },
    {
        "name": "Q3 — Prosečan burnout rizik po starosnoj grupi",
        "description": "Lekar: prosečan burnout_risk po age_group.",
        "display": "bar",
        "pipeline": [
            {"$group": {"_id": "$age_group", "avg_burnout_risk": {"$avg": "$burnout_risk"}, "broj_korisnika": {"$sum": 1}}},
            {"$project": {"_id": 0, "age_group": "$_id", "avg_burnout_risk": {"$round": ["$avg_burnout_risk", 2]}, "broj_korisnika": 1}},
            {"$sort": {"age_group": 1}},
        ],
        "viz_settings": {
            "graph.dimensions": ["age_group"],
            "graph.metrics": ["avg_burnout_risk"],
        },
    },
    {
        "name": "Q4 — Stres x mentalni umor -> emocionalno sagorevanje (kasno noću)",
        "description": "Psiholog: prosečna emotional_exhaustion po (stress_level, mental_fatigue), samo late_night_device_usage.",
        "display": "table",
        "pipeline": [
            {"$match": {"late_night_device_usage": True}},
            {"$group": {"_id": {"stress_level": "$stress_level", "mental_fatigue": "$mental_fatigue"}, "avg_emotional_exhaustion": {"$avg": "$emotional_exhaustion"}, "broj_korisnika": {"$sum": 1}}},
            {"$project": {"_id": 0, "stress_level": "$_id.stress_level", "mental_fatigue": "$_id.mental_fatigue", "avg_emotional_exhaustion": {"$round": ["$avg_emotional_exhaustion", 2]}, "broj_korisnika": 1}},
            {"$sort": {"stress_level": 1, "mental_fatigue": 1}},
        ],
        "viz_settings": {},
    },
    {
        "name": "Q5 — Udeo visokog rizika kod profila (malo sna / stres / ekran)",
        "description": "HR menadžer: udeo burnout_risk>=70 kod profila sleep<6h & stress>7 & screen_time>9h, po zanimanju.",
        "display": "bar",
        "pipeline": [
            {"$match": {"sleep_hours": {"$lt": 6}, "stress_level": {"$gt": 7}, "daily_screen_time": {"$gt": 9}}},
            {"$group": {"_id": "$occupation", "broj_u_profilu": {"$sum": 1}, "broj_visokog_rizika": {"$sum": "$is_high_risk"}}},
            {"$project": {"_id": 0, "occupation": "$_id", "broj_u_profilu": 1, "broj_visokog_rizika": 1, "udeo_visokog_rizika": {"$round": [{"$divide": ["$broj_visokog_rizika", "$broj_u_profilu"]}, 3]}}},
            {"$sort": {"udeo_visokog_rizika": -1}},
        ],
        "viz_settings": {
            "graph.dimensions": ["occupation"],
            "graph.metrics": ["udeo_visokog_rizika"],
        },
    },
]


def create_card(session, database_id, card_spec):
    payload = {
        "name": card_spec["name"],
        "description": card_spec["description"],
        "display": card_spec["display"],
        "visualization_settings": card_spec["viz_settings"],
        "dataset_query": make_native_query(database_id, card_spec["pipeline"]),
        "collection_id": None,
    }
    resp = requests.post(
        f"{METABASE_URL}/api/card", json=payload, headers={"X-Metabase-Session": session}
    )
    resp.raise_for_status()
    return resp.json()["id"]


def create_dashboard(session, card_ids):
    resp = requests.post(
        f"{METABASE_URL}/api/dashboard",
        json={"name": "Digital Burnout — Analiza (5 pitanja)"},
        headers={"X-Metabase-Session": session},
    )
    resp.raise_for_status()
    dashboard_id = resp.json()["id"]

    dashcards = []
    for i, card_id in enumerate(card_ids):
        row = (i // 2) * 5
        col = (i % 2) * 12
        dashcards.append(
            {
                "id": -(i + 1),
                "card_id": card_id,
                "row": row,
                "col": col,
                "size_x": 12,
                "size_y": 5,
            }
        )

    resp = requests.put(
        f"{METABASE_URL}/api/dashboard/{dashboard_id}",
        json={"dashcards": dashcards},
        headers={"X-Metabase-Session": session},
    )
    resp.raise_for_status()
    return dashboard_id


def main():
    session = login()
    database_id = get_database_id(session)
    print(f"Baza '{DATABASE_NAME}' -> id {database_id}")

    card_ids = []
    for spec in CARDS:
        card_id = create_card(session, database_id, spec)
        card_ids.append(card_id)
        print(f"  kreirano pitanje: {spec['name']} -> card id {card_id}")

    dashboard_id = create_dashboard(session, card_ids)
    print(f"\nDashboard kreiran: {METABASE_URL}/dashboard/{dashboard_id}")


if __name__ == "__main__":
    main()
