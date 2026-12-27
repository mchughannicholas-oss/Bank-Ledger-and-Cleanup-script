from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from normalizer import (
    BANK_COLUMN_ALIASES,
    GL_COLUMN_ALIASES,
    clean_headers,
    normalize_bank_dataframe,
    normalize_gl_dataframe,
)
from repository import (
    DEFAULT_DB_PATH,
    ensure_account,
    fetch_category_summary,
    insert_bank_transactions,
    insert_gl_entries,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

DEFAULT_GL_CSV = DATA_DIR / "dirty_general_ledger.csv"
DEFAULT_BANK_CSV = DATA_DIR / "dirty_bank_statement.csv"

ACCOUNT_NAMES: dict[str, str] = {
    "1010": "Cash",
    "4000": "Revenue",
    "5100": "Office Supplies",
    "5200": "ATM / Cash Withdrawals",
    "5300": "Utilities",
}


def _resolve_input_path(path_arg: Path | str | None, default_path: Path) -> Path:
    if path_arg is None:
        resolved = default_path
    else:
        candidate = Path(path_arg).expanduser()
        if candidate.is_absolute():
            resolved = candidate
        elif candidate.exists():
            resolved = candidate.resolve()
        else:
            resolved = (PROJECT_ROOT / candidate).resolve()

    if not resolved.exists():
        raise FileNotFoundError(f"Input CSV not found: {resolved}")
    return resolved


def _normalize_account_code(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]
    return text


def run_pipeline(
    gl_csv: Path | str | None = None,
    bank_csv: Path | str | None = None,
    db_path: Path | str | None = None,
    *,
    currency: str = "USD",
    bank_account_code: str | None = "1010",
    show_summary: bool = False,
) -> dict[str, object]:
    gl_path = _resolve_input_path(gl_csv, DEFAULT_GL_CSV)
    bank_path = _resolve_input_path(bank_csv, DEFAULT_BANK_CSV)
    target_db = DEFAULT_DB_PATH if db_path is None else Path(db_path).expanduser().resolve()

    normalized_currency = (currency or "USD").strip().upper()

    gl_df = clean_headers(
        pd.read_csv(gl_path, dtype=str),
        aliases=GL_COLUMN_ALIASES,
    )
    bank_df = clean_headers(
        pd.read_csv(bank_path, dtype=str),
        aliases=BANK_COLUMN_ALIASES,
    )

    account_id_by_code: dict[str, int] = {}
    if "Account_Code" in gl_df.columns:
        codes = {
            code
            for code in (_normalize_account_code(v) for v in gl_df["Account_Code"])
            if code
        }
        for code in sorted(codes):
            name = ACCOUNT_NAMES.get(code, f"Account {code}")
            account_id_by_code[code] = ensure_account(
                code=code,
                name=name,
                currency=normalized_currency,
                db_path=target_db,
            )

    bank_account_id: int | None = None
    if bank_account_code and bank_account_code.strip():
        bank_code = _normalize_account_code(bank_account_code)
        if bank_code:
            bank_account_id = account_id_by_code.get(bank_code) or ensure_account(
                code=bank_code,
                name=ACCOUNT_NAMES.get(bank_code, f"Account {bank_code}"),
                currency=normalized_currency,
                db_path=target_db,
            )

    gl_records = normalize_gl_dataframe(
        gl_df,
        account_id_by_code=account_id_by_code,
        default_currency=normalized_currency,
    )
    bank_records = normalize_bank_dataframe(
        bank_df,
        account_id=bank_account_id,
        default_currency=normalized_currency,
    )

    gl_stats = insert_gl_entries(gl_records, db_path=target_db)
    bank_stats = insert_bank_transactions(bank_records, db_path=target_db)

    summary = fetch_category_summary(db_path=target_db) if show_summary else []

    return {
        "db_path": str(target_db),
        "gl": gl_stats,
        "bank": bank_stats,
        "summary": summary,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Normalize and idempotently import GL and bank CSVs into ledger.db."
    )
    parser.add_argument("--gl-csv", type=Path, default=None)
    parser.add_argument("--bank-csv", type=Path, default=None)
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--currency", type=str, default="USD")
    parser.add_argument(
        "--bank-account-code",
        type=str,
        default="1010",
        help="Account code to attach to imported bank transactions (empty to leave NULL).",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Print category summary totals from gl_entries after import.",
    )
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    bank_code = args.bank_account_code.strip() or None

    result = run_pipeline(
        gl_csv=args.gl_csv,
        bank_csv=args.bank_csv,
        db_path=args.db_path,
        currency=args.currency,
        bank_account_code=bank_code,
        show_summary=args.summary,
    )

    print(f"Database: {result['db_path']}")
    print(f"GL entries:        {result['gl']}")
    print(f"Bank transactions: {result['bank']}")

    if args.summary:
        print("\nCategory summary:")
        for row in result["summary"]:  # type: ignore[union-attr]
            print(
                f"  {row['category']}: count={row['entry_count']}, "
                f"debit={row['total_debit']:.2f}, credit={row['total_credit']:.2f}, "
                f"net={row['total_net']:.2f}"
            )


if __name__ == "__main__":
    main()