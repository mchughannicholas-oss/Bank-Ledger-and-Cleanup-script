import sqlite3
import tempfile
import unittest
from pathlib import Path

from reconcile import reconcile_ledger

ROOT = Path(__file__).resolve().parent.parent


class ReconciliationTests(unittest.TestCase):
    def _make_db(self, tmpdir: str) -> Path:
        db_path = Path(tmpdir) / "recon_test.db"
        conn = sqlite3.connect(db_path)
        conn.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
        seed_path = ROOT / "seed.sql"
        if seed_path.exists() and seed_path.read_text(encoding="utf-8").strip():
            conn.executescript(seed_path.read_text(encoding="utf-8"))
        conn.commit()
        conn.close()
        return db_path

    def test_exact_match_tolerance_date_and_one_to_one(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = self._make_db(tmpdir)
            conn = sqlite3.connect(db_path)

            conn.execute(
                """
                INSERT INTO gl_entries
                    (account_id, txn_date, payee_name, category, debit_amount, credit_amount, net_amount, entry_hash)
                VALUES
                    (1, '2026-10-01', 'Store A', 'OFFICE SUPPLIES', 50.0, 0.0, -50.0, 'h1'),
                    (1, '2026-10-01', 'Store A Dup', 'OFFICE SUPPLIES', 50.0, 0.0, -50.0, 'h2'),
                    (1, '2026-10-05', 'Office Depot', 'OFFICE SUPPLIES', 85.2, 0.0, -85.2, 'h3'),
                    (1, '2026-10-06', 'Outside Tol', 'UTILITIES', 100.0, 0.0, -100.0, 'h4')
                """
            )
            conn.execute(
                """
                INSERT INTO bank_transactions
                    (account_id, txn_date, description, amount, txn_hash)
                VALUES
                    (1, '2026-10-01', 'POS STORE A', -50.0, 'b1'),
                    (1, '2026-10-07', 'POS OFFICE DEPOT', -85.2, 'b2'),
                    (1, '2026-10-06', 'WITHIN TOL', -100.005, 'b3'),
                    (1, '2026-10-08', 'FEE', -15.0, 'b4')
                """
            )
            conn.commit()
            conn.close()

            report = reconcile_ledger(db_path, tolerance=0.01)
            self.assertEqual(len(report["matched"]), 2)
            self.assertEqual(len(report["gl_only"]), 2)
            self.assertEqual(len(report["bank_only"]), 2)


if __name__ == "__main__":
    unittest.main()
