from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
import sqlite3

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "ledger.db"

_INITIALIZED_DBS: set[Path] = set()
_INITIALIZING_DBS: set[Path] = set()


def _resolve_db_path(db_path: Path | str | None = None) -> Path:
    if db_path is None:
        return DEFAULT_DB_PATH
    return Path(db_path).expanduser().resolve()


@contextmanager
def get_connection(db_path: Path | str | None = None):
    resolved_path = _resolve_db_path(db_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    if (
        resolved_path not in _INITIALIZED_DBS
        and resolved_path not in _INITIALIZING_DBS
    ):
        from init_db import ensure_database

        _INITIALIZING_DBS.add(resolved_path)
        try:
            ensure_database(resolved_path)
            _INITIALIZED_DBS.add(resolved_path)
        finally:
            _INITIALIZING_DBS.discard(resolved_path)

    conn = sqlite3.connect(resolved_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_account_id_by_code(
    code: str | int,
    db_path: Path | str | None = None,
) -> int | None:
    normalized_code = str(code).strip()
    if not normalized_code:
        return None

    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id FROM accounts WHERE code = ?",
            (normalized_code,),
        ).fetchone()
        return int(row["id"]) if row is not None else None


def ensure_account(
    code: str | int,
    name: str,
    currency: str = "USD",
    db_path: Path | str | None = None,
) -> int:
    normalized_code = str(code).strip()
    if not normalized_code:
        raise ValueError("Account code cannot be empty.")

    normalized_name = name.strip() or normalized_code
    normalized_currency = (currency or "USD").strip().upper()

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO accounts (code, name, currency)
            VALUES (?, ?, ?)
            """,
            (normalized_code, normalized_name, normalized_currency),
        )
        row = conn.execute(
            "SELECT id FROM accounts WHERE code = ?",
            (normalized_code,),
        ).fetchone()
        if row is None:
            raise RuntimeError(
                f"Failed to resolve account id for code {normalized_code!r}."
            )
        return int(row["id"])


def insert_gl_entries(
    entries: Sequence[Mapping[str, object]],
    db_path: Path | str | None = None,
) -> dict[str, int]:
    if not entries:
        return {"inserted": 0, "skipped": 0}

    payload: list[dict[str, object]] = []
    for entry in entries:
        account_id = entry.get("account_id")
        if account_id is None:
            raise ValueError("GL entry is missing account_id.")

        entry_hash = str(entry.get("entry_hash", "")).strip()
        if not entry_hash:
            raise ValueError("GL entry is missing entry_hash.")

        debit = float(entry.get("debit_amount", 0.0))
        credit = float(entry.get("credit_amount", 0.0))
        if debit < 0.0 or credit < 0.0:
            raise ValueError(
                "GL debit_amount and credit_amount must be non-negative."
            )

        net = (
            float(entry["net_amount"])
            if entry.get("net_amount") is not None
            else credit - debit
        )

        payload.append(
            {
                "account_id": int(account_id),
                "txn_date": str(entry["txn_date"]).strip(),
                "payee_name": str(entry.get("payee_name", "")).strip(),
                "category": str(entry.get("category") or "UNCATEGORIZED").strip(),
                "debit_amount": debit,
                "credit_amount": credit,
                "net_amount": net,
                "entry_hash": entry_hash,
            }
        )

    sql = """
        INSERT OR IGNORE INTO gl_entries (
            account_id,
            txn_date,
            payee_name,
            category,
            debit_amount,
            credit_amount,
            net_amount,
            entry_hash
        )
        VALUES (
            :account_id,
            :txn_date,
            :payee_name,
            :category,
            :debit_amount,
            :credit_amount,
            :net_amount,
            :entry_hash
        )
    """

    with get_connection(db_path) as conn:
        before = conn.total_changes
        conn.executemany(sql, payload)
        inserted = conn.total_changes - before

    return {"inserted": inserted, "skipped": len(payload) - inserted}


def insert_bank_transactions(
    transactions: Sequence[Mapping[str, object]],
    db_path: Path | str | None = None,
) -> dict[str, int]:
    if not transactions:
        return {"inserted": 0, "skipped": 0}

    payload: list[dict[str, object]] = []
    for txn in transactions:
        txn_hash = str(txn.get("txn_hash", "")).strip()
        if not txn_hash:
            raise ValueError("Bank transaction is missing txn_hash.")

        raw_account_id = txn.get("account_id")
        account_id = int(raw_account_id) if raw_account_id is not None else None

        amount_value = (
            txn["amount"]
            if txn.get("amount") is not None
            else txn.get("net_amount", 0.0)
        )

        payload.append(
            {
                "account_id": account_id,
                "txn_date": str(txn["txn_date"]).strip(),
                "description": str(txn["description"]).strip(),
                "amount": float(amount_value),
                "txn_hash": txn_hash,
            }
        )

    sql = """
        INSERT OR IGNORE INTO bank_transactions (
            account_id,
            txn_date,
            description,
            amount,
            txn_hash
        )
        VALUES (
            :account_id,
            :txn_date,
            :description,
            :amount,
            :txn_hash
        )
    """

    with get_connection(db_path) as conn:
        before = conn.total_changes
        conn.executemany(sql, payload)
        inserted = conn.total_changes - before

    return {"inserted": inserted, "skipped": len(payload) - inserted}


def fetch_gl_entries(
    account_code: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    db_path: Path | str | None = None,
) -> list[dict[str, object]]:
    query = """
        SELECT
            g.id,
            a.code AS account_code,
            a.name AS account_name,
            g.txn_date,
            g.payee_name,
            g.category,
            g.debit_amount,
            g.credit_amount,
            g.net_amount,
            g.entry_hash,
            g.imported_at
        FROM gl_entries AS g
        JOIN accounts AS a ON a.id = g.account_id
    """
    conditions: list[str] = []
    params: list[object] = []

    if account_code is not None and str(account_code).strip():
        conditions.append("a.code = ?")
        params.append(str(account_code).strip())
    if start_date is not None:
        conditions.append("g.txn_date >= ?")
        params.append(start_date)
    if end_date is not None:
        conditions.append("g.txn_date <= ?")
        params.append(end_date)

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " ORDER BY g.txn_date ASC, g.id ASC"

    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def fetch_bank_transactions(
    start_date: str | None = None,
    end_date: str | None = None,
    db_path: Path | str | None = None,
) -> list[dict[str, object]]:
    query = """
        SELECT
            b.id,
            a.code AS account_code,
            b.txn_date,
            b.description,
            b.amount,
            b.txn_hash,
            b.imported_at
        FROM bank_transactions AS b
        LEFT JOIN accounts AS a ON a.id = b.account_id
    """
    conditions: list[str] = []
    params: list[object] = []

    if start_date is not None:
        conditions.append("b.txn_date >= ?")
        params.append(start_date)
    if end_date is not None:
        conditions.append("b.txn_date <= ?")
        params.append(end_date)

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " ORDER BY b.txn_date ASC, b.id ASC"

    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def fetch_category_summary(
    db_path: Path | str | None = None,
) -> list[dict[str, object]]:
    query = """
        SELECT
            category,
            COUNT(*) AS entry_count,
            COALESCE(SUM(debit_amount), 0.0) AS total_debit,
            COALESCE(SUM(credit_amount), 0.0) AS total_credit,
            COALESCE(SUM(net_amount), 0.0) AS total_net
        FROM gl_entries
        GROUP BY category
        ORDER BY category ASC
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(query).fetchall()
    return [dict(row) for row in rows]