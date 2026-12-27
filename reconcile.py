from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


def reconcile_ledger(
    db_path: Path | str,
    tolerance: float = 0.01,
) -> dict[str, list[dict[str, Any]]]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        gl_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, account_id, txn_date, payee_name, category,
                       debit_amount, credit_amount, net_amount
                FROM gl_entries
                ORDER BY txn_date, id
                """
            )
        ]
        bank_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, account_id, txn_date, description, amount
                FROM bank_transactions
                ORDER BY txn_date, id
                """
            )
        ]
    finally:
        conn.close()

    used_bank_ids: set[int] = set()
    matched: list[dict[str, Any]] = []
    gl_only: list[dict[str, Any]] = []

    for gl in gl_rows:
        gl_mag = abs(float(gl["net_amount"]))
        match_idx: int | None = None

        for idx, bank in enumerate(bank_rows):
            if bank["id"] in used_bank_ids:
                continue
            if bank["txn_date"] != gl["txn_date"]:
                continue
            if abs(abs(float(bank["amount"])) - gl_mag) <= tolerance:
                match_idx = idx
                break

        if match_idx is not None:
            bank = bank_rows[match_idx]
            used_bank_ids.add(bank["id"])
            matched.append({"gl": gl, "bank": bank})
        else:
            gl_only.append(gl)

    bank_only = [bank for bank in bank_rows if bank["id"] not in used_bank_ids]
    return {
        "matched": matched,
        "gl_only": gl_only,
        "bank_only": bank_only,
    }
