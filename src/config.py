from pathlib import Path

MONGO_URI = "mongodb://127.0.0.1:27017"
DB_NAME = "burnout"

# inicijalna (v1) šema — jedna kolekcija sa embedded pod-dokumentima, slajd 7
COLLECTION_V1 = "users"

# optimizovana (v2) šema — ravna struktura + predračunata polja + indeksi
COLLECTION_V2 = "users_opt"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = PROJECT_ROOT / "data" / "digital_burnout.csv"
CHUNK_SIZE = 50_000
