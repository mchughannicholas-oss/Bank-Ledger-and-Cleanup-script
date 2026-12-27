# Bank Ledger & Data Cleanup Pipeline

An idempotent Python ETL and reconciliation pipeline built around `pandas` and SQLite. This tool ingests messy, real-world accounting exports (General Ledgers and Bank Statements), standardizes data types, resolves text, header, and formatting inconsistencies, maps bank aliases (including `bank_description` -> `Description`), handles `dayfirst=True` date parsing for `DD/MM/YYYY` bank statements, computes deterministic SHA-256 hashes, persists entries into `ledger.db`, and produces a read-only reconciliation report (`matched`, `gl_only`, `bank_only`).

---

## Features & Pipeline Phases

1. **Pathing & Ingestion:** Dynamically locates and loads raw CSV datasets using `pathlib` regardless of execution directory.
2. **Header & Alias Normalization:** Normalizes headers via `clean_headers()` and maps bank aliases (including `bank_description` -> `Description`) before hashing and persistence.
3. **Amount Standardization:** Strips currency symbols (`$`), commas, and handles accounting negative formats (e.g., parentheses `(100.00)`) to convert text into clean floating-point numbers.
4. **Date Parsing & Alignment:** Converts disparate date columns into ISO-formatted dates (`YYYY-MM-DD`), with `dayfirst=True` on bank CSVs so `DD/MM/YYYY` statements are not scrambled into earlier months.
5. **Text Normalization:** Strips hidden whitespace and normalizes categorical descriptions and payees to uppercase. Fills missing categories with `"UNCATEGORIZED"`.
6. **Idempotent Persistence & Deduplication:** Computes SHA-256 row hashes and inserts GL entries and bank transactions into `ledger.db` (`schema.sql`, `seed.sql`, `init_db.py`, `repository.py`), skipping already-hashed records on re-import.
7. **Read-Only Reconciliation & Reporting:** Matches transactions via `reconcile_ledger()` on exact `txn_date` and amount within `tolerance` (default `0.01`) using one-to-one consumption, keeping timing lags and unrecorded fees separated in `gl_only` and `bank_only` alongside import and category summaries.

---

## Project Structure

```text
Bank Ledger and cleanup script/
├── schema.sql
├── seed.sql
├── init_db.py
├── normalizer.py
├── repository.py
├── reconcile.py
├── main.py                      # Legacy execution entry point (if retained)
├── requirements.txt             # Project dependencies
├── README.md
├── ledger.db                    # Generated SQLite ledger (if present locally)
├── data script/
│   ├── pipeline.py              # CLI ETL & summary entry point
│   ├── dirty_general_ledger.csv
│   ├── raw_bank_statement.csv
│   ├── clean_general_ledger.csv  (Legacy generated output)
│   └── clean_bank_statement.csv  (Legacy generated output)
└── tests/
    ├── test_pipeline_idempotency.py
    └── test_reconcile.py