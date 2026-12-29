# Bank Ledger & Reconciliation Pipeline

An idempotent Python ETL and reconciliation pipeline built around `pandas`, SQLite, and Streamlit. It ingests messy, real-world accounting exports (General Ledgers and Bank Statements), standardizes data types, resolves text, header, and formatting inconsistencies, maps column aliases (including `bank_description` -> `Description`), handles `dayfirst=True` date parsing for `DD/MM/YYYY` bank statements, computes deterministic SHA-256 hashes, persists records into `ledger.db`, and provides both a Streamlit Community Cloud web interface (`app.py`) and a read-only reconciliation report (`matched`, `gl_only`, `bank_only`).

---

## Features & Pipeline Phases

1. **Interactive Web UI & Export (`app.py`):** Provides tabs for **Overview & Ledger**, **Upload & Import** (with `1010` Cash as the default bank account code, default currency input, and live header previews), and **Reconciliation & Export** (including configurable tolerance and `reconciled_matched.csv` download).
2. **Pathing & Ingestion:** Dynamically locates and loads raw CSV datasets using `pathlib` regardless of execution directory.
3. **Header & Alias Normalization:** Cleans headers via `clean_headers()` and maps bank/GL aliases (including `bank_description` -> `Description`) before hashing and persistence.
4. **Amount Standardization:** Strips currency symbols (`$`), commas, and accounting parentheses (e.g., `(100.00)`) into clean floating-point values.
5. **Date Parsing & Alignment:** Converts disparate date columns into ISO-formatted dates (`YYYY-MM-DD`), using `dayfirst=True` on bank CSVs so `DD/MM/YYYY` statements are not misread as earlier months.
6. **Text Normalization:** Strips hidden whitespace, normalizes payees, categories, and descriptions to uppercase, and fills missing categories with `"UNCATEGORIZED"`.
7. **Idempotent Persistence & Deduplication:** Auto-initializes `ledger.db` via `init_db.py` (`schema.sql` + `seed.sql` accounts `1010`–`5300`) and enforces `UNIQUE` hash columns (`entry_hash`, `txn_hash`) with `INSERT OR IGNORE` in `repository.py` so re-imports skip duplicates (`inserted: 0`).
8. **Read-Only Reconciliation & Reporting:** Matches transactions via `reconcile_ledger()` on exact `txn_date` and amount within `tolerance` (default `0.01`) using one-to-one consumption, isolating timing lags and unrecorded fees in `gl_only` and `bank_only` alongside import and category summaries.

---

## Database Schema & Chart of Accounts

* **`accounts`:** Stores chart-of-accounts entries (`id`, `code` `UNIQUE`, `name`, `currency`, `created_at`). Seeded idempotently via `seed.sql` with `1010` (Cash), `4000` (Revenue), `5100` (Office Supplies), `5200` (ATM / Cash Withdrawals), and `5300` (Utilities).
* **`gl_entries`:** Stores normalized general ledger lines (`account_id`, `txn_date`, `payee_name`, `category`, `debit_amount`, `credit_amount`, `net_amount`, `entry_hash` `UNIQUE`, `imported_at`) with foreign-key protection (`ON DELETE RESTRICT`) and indexes on `(account_id, txn_date)` and `category`.
* **`bank_transactions`:** Stores imported bank statement rows (`account_id`, `txn_date`, `description`, `amount`, `txn_hash` `UNIQUE`, `imported_at`) with `ON DELETE SET NULL` and an index on `(account_id, txn_date)`.
* **Sign Convention Note:** `bank_transactions.amount` uses negative values for outflows and positive values for inflows, while `reconcile_ledger()` compares magnitudes within `tolerance`—verify sign alignment before interpreting exported totals.

---
🔗 Live Web Application: https://bank-ledger-and-cleanup-script-gvs4bedlegg8ka9u2ow8jf.streamlit.app/
---
## Project Structure

```text
Bank Ledger and cleanup script/
├── .gitignore                   # Excludes ledger.db, WAL/SHM files, .venv/, and generated CSVs
├── app.py                       # Streamlit Community Cloud entrypoint (UI, import, export)
├── main.py                      # Local CLI batch-cleanup wrapper (run_cli_cleanup)
├── init_db.py                   # Safe auto-initialization helper (ensure_database)
├── repository.py                # SQLite connection, account helpers, idempotent inserts
├── normalizer.py                # Header alias mapping, cleaning, SHA-256 hashing
├── reconcile.py                 # Read-only GL vs. bank matching logic
├── schema.sql                   # Idempotent SQLite tables and indexes
├── seed.sql                     # Idempotent chart-of-accounts seed (1010-5300)
├── requirements.txt             # Runtime dependencies (streamlit, pandas==3.0.6)
├── README.md
├── ledger.db                    # Local SQLite database (gitignored; ephemeral on Cloud)
├── clean_general_ledger.csv     # Local generated output (gitignored)
├── clean_bank_statement.csv     # Local generated output (gitignored)
├── data script/
│   ├── pipeline.py              # CLI ETL & summary entry point (if present)
│   ├── dirty_general_ledger.csv
│   └── raw_bank_statement.csv
└── tests/
    ├── test_pipeline_idempotency.py
    └── test_reconcile.py
