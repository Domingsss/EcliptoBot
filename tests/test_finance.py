import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from finance_bot import database
from finance_bot.utils import parse_amount, parse_month, parse_args, add_months, money
from finance_bot.reports import build_summary


class ValidationTests(unittest.TestCase):
    def test_amounts(self):
        self.assertEqual(parse_amount("R$ 1.234,56"), 123456)
        self.assertEqual(parse_amount("1.005"), 101)
        self.assertEqual(money(123456), "R$ 1.234,56")
        for value in ("NaN", "Infinity", "-1", "0", "0.001", "abc", "1e999"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_amount(value)

    def test_months(self):
        self.assertEqual(parse_month("11/2026"), "2026-11")
        self.assertEqual(add_months("2026-12", 1), "2027-01")
        for value in ("2026-00", "2026-13", "0000-01", "13", "abc"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_month(value)

    def test_installment_limit(self):
        for value in ("0x", "61x"):
            with self.assertRaises(ValueError):
                parse_args(["100", value])


class DatabaseTests(unittest.TestCase):
    def test_installments_summary_and_cascade(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(database, "DB_PATH", str(Path(directory) / "test.db")):
                database.init_db()
                database.init_db()
                pid = database.save_purchase("cartao", "Compra", "eu", 10001, 3, "2026-12", "cartao")
                with database.db() as connection:
                    rows = connection.execute("SELECT month, amount FROM entries ORDER BY num").fetchall()
                self.assertEqual(rows, [("2026-12", 3335), ("2027-01", 3333), ("2027-02", 3333)])
                self.assertIn("Total gasto: R$ 33,35", build_summary("2026-12"))
                with database.db() as connection:
                    connection.execute("DELETE FROM purchases WHERE id = ?", (pid,))
                with database.db() as connection:
                    self.assertEqual(connection.execute("SELECT COUNT(*) FROM entries").fetchone()[0], 0)

    def test_invalid_purchase_does_not_write(self):
        with self.assertRaises(ValueError):
            database.save_purchase("cartao", "Teste", "eu", 100, 0, "2026-11")


if __name__ == "__main__":
    unittest.main()
