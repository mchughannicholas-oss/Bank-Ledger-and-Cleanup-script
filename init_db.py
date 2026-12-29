from pathlib import Path
import sqlite3

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "ledger.db"


def ensure_database(db_path: Path | str = DEFAULT_DB_PATH) -> Path:
    resolved_path = Path(db_path).expanduser().resolve()
    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    schema_path = BASE_DIR / "schema.sql"
    seed_path = BASE_DIR / "seed.sql"

    conn = sqlite3.connect(resolved_path)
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

    return resolved_path


if __name__ == "__main__":
    created = ensure_database(DEFAULT_DB_PATH)
    print(f"{created} initialized.")
