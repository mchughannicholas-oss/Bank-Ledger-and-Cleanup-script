from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from typing import Mapping

import pandas as pd

GL_COLUMN_ALIASES: dict[str, str] = {
    "txn_date": "Txn_Date",
    "transaction_date": "Txn_Date",
    "date": "Txn_Date",
    "posting_date": "Txn_Date",
    "account_code": "Account_Code",
    "account": "Account_Code",
    "payee_name": "Payee_Name",
    "payee": "Payee_Name",
    "merchant": "Payee_Name",
    "category": "Category",
    "debit_amount": "Debit_Amount",
    "debit": "Debit_Amount",
    "credit_amount": "Credit_Amount",
    "credit": "Credit_Amount",
    "net_amount": "Net_Amount",
    "amount": "Net_Amount",
    "running_balance": "Running_Balance",
    "balance": "Running_Balance",
}

BANK_COLUMN_ALIASES: dict[str, str] = {
    "txn_date": "Txn_Date",
    "transaction_date": "Txn_Date",
    "date": "Txn_Date",
    "posting_date": "Txn_Date",
    "description": "Description",
    "bank_description": "Description",
    "memo": "Description",
    "narrative": "Description",
    "details": "Description",
    "debit_amount": "Debit_Amount",
    "debit": "Debit_Amount",
    "withdrawal": "Debit_Amount",
    "credit_amount": "Credit_Amount",
    "credit": "Credit_Amount",
    "deposit": "Credit_Amount",
    "net_amount": "Net_Amount",
    "amount": "Net_Amount",
    "running_balance": "Running_Balance",
    "balance": "Running_Balance",
}

_NULL_CATEGORY_VALUES = {"", "nan", "none", "null", "n/a", "na"}

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%m/%d/%Y",
    "%m-%d-%Y",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%b %d, %Y",
    "%B %d, %Y",
)


def _collapse_whitespace(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    return " ".join(str(value).strip().split())


def _normalize_account_code(value: object) -> str:
    text = _collapse_whitespace(value)
    if not text:
        return ""
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def _normalize_category(value: object) -> str:
    cleaned = _collapse_whitespace(value)
    if cleaned.lower() in _NULL_CATEGORY_VALUES:
        return "UNCATEGORIZED"
    return cleaned.upper()


def _parse_amount(value: object, default: float = 0.0) -> float:
    if value is None or pd.isna(value):
        return default

    text = str(value).strip()
    if not text or text.lower() in _NULL_CATEGORY_VALUES:
        return default

    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1].strip()

    text = re.sub(r"[^0-9.\-+]", "", text)
    if not text or text in {"-", "+", "."}:
        return default

    parsed = float(text)
    if negative and parsed > 0:
        parsed = -parsed
    return parsed


def parse_date_iso(value: object, source: str = "ledger", dayfirst: bool = False) -> str:
    text = _collapse_whitespace(value)
    if not text or text.lower() in _NULL_CATEGORY_VALUES:
        raise ValueError(f"Missing date in {source} row.")

    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    ordered_formats = (
        ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%m/%d/%Y", "%m-%d-%Y")
        if dayfirst
        else ("%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y", "%d/%m/%Y", "%d-%m-%Y")
    )
    for fmt in ordered_formats:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    parsed = pd.to_datetime(text, errors="coerce", dayfirst=dayfirst)
    if pd.isna(parsed):
        raise ValueError(f"Unparseable date '{text}' in {source} row.")
    return parsed.strftime("%Y-%m-%d")


def _sha256_payload(parts: list[object]) -> str:
    serialized = json.dumps(parts, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def clean_headers(
    df: pd.DataFrame,
    aliases: Mapping[str, str] | None = None,
) -> pd.DataFrame:
    alias_map = {k.strip().lower(): v for k, v in (aliases or {}).items()}
    renamed: dict[str, str] = {}
    seen: set[str] = set()

    for col in df.columns:
        key = re.sub(r"[^a-z0-9]+", "_", str(col).strip().lower()).strip("_")
        target = alias_map.get(key, key)
        if target in seen:
            continue
        seen.add(target)
        renamed[col] = target

    return df.rename(columns=renamed).copy()


def normalize_gl_dataframe(
    df: pd.DataFrame,
    account_id_by_code: Mapping[str, int],
    default_currency: str = "USD",
) -> list[dict[str, object]]:
    if df.empty:
        return []

    currency = (default_currency or "USD").strip().upper()
    records: list[dict[str, object]] = []

    for _, row in df.iterrows():
        txn_date = parse_date_iso(row.get("Txn_Date"), source="gl")

        code = _normalize_account_code(row.get("Account_Code"))
        account_id = account_id_by_code.get(code)

        payee = _collapse_whitespace(row.get("Payee_Name"))
        category = _normalize_category(row.get("Category"))

        debit = round(abs(_parse_amount(row.get("Debit_Amount"), default=0.0)), 2)
        credit = round(abs(_parse_amount(row.get("Credit_Amount"), default=0.0)), 2)

        raw_net = row.get("Net_Amount")
        if raw_net is None or pd.isna(raw_net) or str(raw_net).strip() == "":
            net_amount = round(credit - debit, 2)
        else:
            net_amount = round(_parse_amount(raw_net, default=0.0), 2)

        raw_bal = row.get("Running_Balance")
        running_balance = (
            None
            if raw_bal is None or pd.isna(raw_bal) or str(raw_bal).strip() == ""
            else round(_parse_amount(raw_bal, default=0.0), 2)
        )

        entry_hash = _sha256_payload([
            txn_date,
            code,
            payee.upper(),
            category,
            f"{debit:.2f}",
            f"{credit:.2f}",
            f"{net_amount:.2f}",
            currency,
        ])

        records.append({
            "account_id": account_id,
            "txn_date": txn_date,
            "payee_name": payee,
            "category": category,
            "debit_amount": debit,
            "credit_amount": credit,
            "net_amount": net_amount,
            "running_balance": running_balance,
            "currency": currency,
            "entry_hash": entry_hash,
        })

    return records


def normalize_bank_dataframe(
    df: pd.DataFrame,
    account_id: int | None,
    default_currency: str = "USD",
) -> list[dict[str, object]]:
    if df.empty:
        return []

    currency = (default_currency or "USD").strip().upper()
    records: list[dict[str, object]] = []

    for _, row in df.iterrows():
        txn_date = parse_date_iso(row.get("Txn_Date"), source="bank", dayfirst=True)
        description = _collapse_whitespace(row.get("Description"))

        debit = round(abs(_parse_amount(row.get("Debit_Amount"), default=0.0)), 2)
        credit = round(abs(_parse_amount(row.get("Credit_Amount"), default=0.0)), 2)

        raw_net = row.get("Net_Amount")
        if raw_net is None or pd.isna(raw_net) or str(raw_net).strip() == "":
            net_amount = round(credit - debit, 2)
        else:
            net_amount = round(_parse_amount(raw_net, default=0.0), 2)

        raw_bal = row.get("Running_Balance")
        running_balance = (
            None
            if raw_bal is None or pd.isna(raw_bal) or str(raw_bal).strip() == ""
            else round(_parse_amount(raw_bal, default=0.0), 2)
        )

        txn_hash = _sha256_payload([
            account_id,
            txn_date,
            description.upper(),
            f"{debit:.2f}",
            f"{credit:.2f}",
            f"{net_amount:.2f}",
            currency,
        ])

        records.append({
            "account_id": account_id,
            "txn_date": txn_date,
            "description": description,
            "debit_amount": debit,
            "credit_amount": credit,
            "net_amount": net_amount,
            "running_balance": running_balance,
            "currency": currency,
            "txn_hash": txn_hash,
        })

    return records