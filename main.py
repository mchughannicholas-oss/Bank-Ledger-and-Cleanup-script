from __future__ import annotations

from pathlib import Path
import pandas as pd

from init_db import DEFAULT_DB_PATH, ensure_database
from reconcile import reconcile_ledger


def run_cli_cleanup(base_dir: Path | None = None) -> None:
    script_dir = (base_dir or Path(__file__)).resolve().parent
    gl_path = script_dir / "data script" / "dirty_general_ledger.csv"
    bank_path = script_dir / "data script" / "raw_bank_statement.csv"

    general_ledger_df = pd.read_csv(gl_path)
    bank_statement_df = pd.read_csv(bank_path)

    general_ledger_df.columns = general_ledger_df.columns.str.strip()
    bank_statement_df.columns = bank_statement_df.columns.str.strip()

    for col, df_target in (
        ("Amount", bank_statement_df),
        ("Debit Amount", general_ledger_df),
        ("Credit Amount", general_ledger_df),
    ):
        cleaned = (
            df_target[col]
            .astype(str)
            .str.strip()
            .str.replace("$", "", regex=False)
            .str.replace(",", "", regex=False)
            .str.replace("(", "-", regex=False)
            .str.replace(")", "", regex=False)
        )
        df_target[col] = pd.to_numeric(cleaned, errors="coerce")

    general_ledger_df["Txn Date"] = pd.to_datetime(
        general_ledger_df["Txn Date"], errors="coerce", dayfirst=True
    )
    bank_statement_df["Transaction_Date"] = pd.to_datetime(
        bank_statement_df["Transaction_Date"], errors="coerce", dayfirst=True
    )

    general_ledger_df["Payee Name"] = (
        general_ledger_df["Payee Name"].str.strip().str.upper()
    )
    general_ledger_df["Category"] = (
        general_ledger_df["Category"].str.strip().str.upper()
    )
    bank_statement_df["Bank Description"] = (
        bank_statement_df["Bank Description"].str.strip().str.upper()
    )

    general_ledger_df = general_ledger_df.dropna(
        subset=["Txn Date", "Debit Amount", "Credit Amount"]
    ).drop_duplicates()
    bank_statement_df = bank_statement_df.dropna(
        subset=["Transaction_Date", "Amount"]
    ).drop_duplicates()

    general_ledger_df = general_ledger_df.sort_values("Txn Date").reset_index(
        drop=True
    )
    general_ledger_df["Net_Amount"] = (
        general_ledger_df["Credit Amount"].fillna(0)
        - general_ledger_df["Debit Amount"].fillna(0)
    )
    general_ledger_df["running_balance"] = general_ledger_df["Net_Amount"].cumsum()

    general_ledger_df["Txn Date"] = general_ledger_df["Txn Date"].dt.strftime(
        "%Y-%m-%d"
    )
    bank_statement_df["Transaction_Date"] = bank_statement_df[
        "Transaction_Date"
    ].dt.strftime("%Y-%m-%d")

    gl_output_path = script_dir / "clean_general_ledger.csv"
    bank_output_path = script_dir / "clean_bank_statement.csv"

    general_ledger_df.to_csv(gl_output_path, index=False)
    bank_statement_df.to_csv(bank_output_path, index=False)

    db_path = ensure_database(DEFAULT_DB_PATH)
    recon = reconcile_ledger(db_path)
    print(f"Saved: {gl_output_path}, {bank_output_path}")
    print(
        "Reconciled -> "
        f"matched={len(recon['matched'])}, "
        f"gl_only={len(recon['gl_only'])}, "
        f"bank_only={len(recon['bank_only'])}"
    )


if __name__ == "__main__":
    run_cli_cleanup()

