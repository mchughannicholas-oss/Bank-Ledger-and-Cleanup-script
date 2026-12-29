from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

from init_db import ensure_database
from normalizer import (
    BANK_COLUMN_ALIASES,
    GL_COLUMN_ALIASES,
    clean_headers,
    normalize_bank_dataframe,
    normalize_gl_dataframe,
)
from reconcile import reconcile_ledger
from repository import (
    DEFAULT_DB_PATH,
    ensure_account,
    fetch_bank_transactions,
    fetch_category_summary,
    fetch_gl_entries,
    get_connection,
    insert_bank_transactions,
    insert_gl_entries,
)

st.set_page_config(page_title="Bank Ledger & Reconciliation", layout="wide")
st.title("Bank Ledger & Reconciliation")
st.caption(
    "Note: On Streamlit Community Cloud, SQLite storage is ephemeral across reboots. "
    "Export your cleaned ledger or reconciliation report as CSV before leaving."
)

db_path = ensure_database(DEFAULT_DB_PATH)

with get_connection(db_path) as conn:
    accounts = [
        dict(row)
        for row in conn.execute(
            "SELECT id, code, name, currency FROM accounts ORDER BY code"
        )
    ]
account_id_by_code = {str(a["code"]).strip(): int(a["id"]) for a in accounts}

tab_overview, tab_upload, tab_reconcile = st.tabs(
    ["Overview & Ledger", "Upload & Import", "Reconciliation & Export"]
)

with tab_overview:
    gl_rows = fetch_gl_entries(db_path=db_path)
    bank_rows = fetch_bank_transactions(db_path=db_path)
    summary_rows = fetch_category_summary(db_path=db_path)

    c1, c2, c3 = st.columns(3)
    c1.metric("GL Entries", len(gl_rows))
    c2.metric("Bank Transactions", len(bank_rows))
    c3.metric("Categories", len(summary_rows))

    st.subheader("Category Summary")
    st.dataframe(pd.DataFrame(summary_rows), use_container_width=True)

    st.subheader("General Ledger")
    st.dataframe(pd.DataFrame(gl_rows), use_container_width=True)

    st.subheader("Bank Transactions")
    st.dataframe(pd.DataFrame(bank_rows), use_container_width=True)

with tab_upload:
    currency = st.text_input("Default Currency", value="USD").strip().upper() or "USD"

    col_gl, col_bank = st.columns(2)

    with col_gl:
        st.subheader("1. Upload GL CSV")
        gl_file = st.file_uploader("Choose a GL CSV", type="csv", key="gl_uploader")
        if gl_file is not None:
            raw_gl = pd.read_csv(gl_file)
            cleaned_gl = clean_headers(raw_gl, GL_COLUMN_ALIASES)
            st.dataframe(cleaned_gl.head(20), use_container_width=True)

            if st.button("Import GL Entries", type="primary"):
                try:
                    records = normalize_gl_dataframe(
                        cleaned_gl,
                        account_id_by_code=account_id_by_code,
                        default_currency=currency,
                    )
                    missing_accounts = [r for r in records if r["account_id"] is None]
                    if missing_accounts:
                        st.error(
                            "Some GL rows reference account codes not in `accounts`. "
                            "Add those accounts to `seed.sql` or `accounts` first."
                        )
                    else:
                        result = insert_gl_entries(records, db_path=db_path)
                        st.success(
                            f"GL import complete — inserted: {result['inserted']}, "
                            f"skipped duplicates: {result['skipped']}"
                        )
                except (ValueError, sqlite3.Error) as exc:
                    st.error(f"GL import failed: {exc}")

    with col_bank:
        st.subheader("2. Upload Bank Statement CSV")
        bank_file = st.file_uploader(
            "Choose a Bank CSV", type="csv", key="bank_uploader"
        )
        account_code = st.text_input("Bank Account Code", value="1010").strip()
        account_name = st.text_input("Bank Account Name", value="Cash").strip()

        if bank_file is not None:
            raw_bank = pd.read_csv(bank_file)
            cleaned_bank = clean_headers(raw_bank, BANK_COLUMN_ALIASES)
            st.dataframe(cleaned_bank.head(20), use_container_width=True)

            if st.button("Import Bank Transactions", type="primary"):
                try:
                    acct_id = (
                        ensure_account(
                            account_code, account_name, currency, db_path=db_path
                        )
                        if account_code
                        else None
                    )
                    records = normalize_bank_dataframe(
                        cleaned_bank,
                        account_id=acct_id,
                        default_currency=currency,
                    )
                    result = insert_bank_transactions(records, db_path=db_path)
                    st.success(
                        f"Bank import complete — inserted: {result['inserted']}, "
                        f"skipped duplicates: {result['skipped']}"
                    )
                except (ValueError, sqlite3.Error) as exc:
                    st.error(f"Bank import failed: {exc}")

with tab_reconcile:
    tolerance = st.number_input(
        "Amount Match Tolerance", min_value=0.0, value=0.01, step=0.01
    )
    recon = reconcile_ledger(db_path=db_path, tolerance=tolerance)

    m1, m2, m3 = st.columns(3)
    m1.metric("Matched", len(recon["matched"]))
    m2.metric("GL Only", len(recon["gl_only"]))
    m3.metric("Bank Only", len(recon["bank_only"]))

    matched_flat = [
        {
            "txn_date": item["gl"]["txn_date"],
            "payee_name": item["gl"]["payee_name"],
            "bank_description": item["bank"]["description"],
            "gl_net_amount": item["gl"]["net_amount"],
            "bank_amount": item["bank"]["amount"],
        }
        for item in recon["matched"]
    ]

    st.subheader("Matched")
    matched_df = pd.DataFrame(matched_flat)
    st.dataframe(matched_df, use_container_width=True)

    st.subheader("GL Only")
    gl_only_df = pd.DataFrame(recon["gl_only"])
    st.dataframe(gl_only_df, use_container_width=True)

    st.subheader("Bank Only")
    bank_only_df = pd.DataFrame(recon["bank_only"])
    st.dataframe(bank_only_df, use_container_width=True)

    if not matched_df.empty:
        st.download_button(
            "Download Matched CSV",
            data=matched_df.to_csv(index=False).encode("utf-8"),
            file_name="reconciled_matched.csv",
            mime="text/csv",
        )