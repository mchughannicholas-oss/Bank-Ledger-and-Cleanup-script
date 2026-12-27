import importlib.util
import sqlite3
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIPELINE_PATH = ROOT / "data script" / "pipeline.py"


def _load_pipeline_module():
    spec = importlib.util.spec_from_file_location("ledger_pipeline", PIPELINE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class PipelineIdempotencyTests(unittest.TestCase):
    def test_double_import_is_idempotent(self):
        pipeline = _load_pipeline_module()
        gl_csv = ROOT / "data script" / "dirty_general_ledger.csv"
        bank_csv = ROOT / "data script" / "raw_bank_statement.csv"
        schema_sql = (ROOT / "schema.sql").read_text(encoding="utf-8")
        seed_path = ROOT / "seed.sql"

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test_ledger.db"
            conn = sqlite3.connect(db_path)
            conn.executescript(schema_sql)
            if seed_path.exists() and seed_path.read_text(encoding="utf-8").strip():
                conn.executescript(seed_path.read_text(encoding="utf-8"))
            conn.commit()
            conn.close()

            run1 = pipeline.run_pipeline(
                gl_csv=str(gl_csv),
                bank_csv=str(bank_csv),
                db_path=str(db_path),
                show_summary=False,
            )
            run2 = pipeline.run_pipeline(
                gl_csv=str(gl_csv),
                bank_csv=str(bank_csv),
                db_path=str(db_path),
                show_summary=False,
            )

            self.assertEqual(run1["gl"]["inserted"], 5)
            self.assertEqual(run1["gl"]["skipped"], 0)
            self.assertEqual(run1["bank"]["inserted"], 5)
            self.assertEqual(run1["bank"]["skipped"], 0)

            self.assertEqual(run2["gl"]["inserted"], 0)
            self.assertEqual(run2["gl"]["skipped"], 5)
            self.assertEqual(run2["bank"]["inserted"], 0)
            self.assertEqual(run2["bank"]["skipped"], 5)


if __name__ == "__main__":
    unittest.main()
