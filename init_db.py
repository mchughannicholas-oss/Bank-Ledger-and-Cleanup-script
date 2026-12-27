import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
schema_path = BASE_DIR / "schema.sql"
seed_path = BASE_DIR / "seed.sql"

conn = sqlite3.connect(BASE_DIR / "ledger.db")
try:
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(schema_path.read_text(encoding="utf-8"))

    if seed_path.exists():
        seed_sql = seed_path.read_text(encoding="utf-8").strip()
        if seed_sql:
            conn.executescript(seed_sql)

    conn.commit()
finally:
    conn.close()

print("ledger.db initialized.")
