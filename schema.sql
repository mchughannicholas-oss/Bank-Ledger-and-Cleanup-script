PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS accounts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT    NOT NULL UNIQUE,
    name        TEXT    NOT NULL,
    currency    TEXT    NOT NULL DEFAULT 'USD',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS gl_entries (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id     INTEGER NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
    txn_date       TEXT    NOT NULL, -- ISO format: YYYY-MM-DD
    payee_name     TEXT    NOT NULL DEFAULT '',
    category       TEXT    NOT NULL DEFAULT 'UNCATEGORIZED',
    debit_amount   REAL    NOT NULL DEFAULT 0.0 CHECK (debit_amount >= 0.0),
    credit_amount  REAL    NOT NULL DEFAULT 0.0 CHECK (credit_amount >= 0.0),
    net_amount     REAL    NOT NULL DEFAULT 0.0, -- credit_amount - debit_amount
    entry_hash     TEXT    NOT NULL UNIQUE,
    imported_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS bank_transactions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id   INTEGER REFERENCES accounts(id) ON DELETE SET NULL,
    txn_date     TEXT    NOT NULL, -- ISO format: YYYY-MM-DD
    description  TEXT    NOT NULL,
    amount       REAL    NOT NULL, -- Negative for outflows/parentheses, positive for inflows
    txn_hash     TEXT    NOT NULL UNIQUE,
    imported_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_gl_entries_account_date
    ON gl_entries (account_id, txn_date);

CREATE INDEX IF NOT EXISTS idx_gl_entries_category
    ON gl_entries (category);

CREATE INDEX IF NOT EXISTS idx_bank_transactions_account_date
    ON bank_transactions (account_id, txn_date);
    