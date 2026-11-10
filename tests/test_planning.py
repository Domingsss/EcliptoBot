import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from finance_bot import database, planning
from finance_bot.presentation import render, split_text
from finance_bot.reports import build_report, build_summary


class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = str(Path(self.temp.name) / 'finance.db')
        self.patcher = patch.object(database, 'DB_PATH', self.path)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        database.init_db()

    def test_ten_installments_six_paid_only_four_remaining(self):
        pid = database.save_purchase('cartao', 'Notebook', 'eu', 100000, 10,
                                     '2026-11', 'cartao', paid_installments=6)
        with database.db() as c:
            rows = c.execute('SELECT num,month,amount FROM entries WHERE purchase_id=? ORDER BY num',
                             (pid,)).fetchall()
        self.assertEqual(rows, [(7, '2026-11', 10000), (8, '2026-12', 10000),
                                (9, '2027-01', 10000), (10, '2027-02', 10000)])
        self.assertIn('parcela 7/10', build_report('2026-11'))
        self.assertNotIn('Notebook', build_report('2026-10'))
        text, more = planning.installments_text('2026-11')
        self.assertIn('Próxima: 7/10', text)
        self.assertIn('R$ 400,00', text)
        self.assertFalse(more)

    def test_rounding_does_not_recharge_cents_already_paid(self):
        database.save_purchase('cartao', 'Compra', 'eu', 10001, 3, '2026-11', 'cartao', 1)
        with database.db() as c:
            amounts = c.execute('SELECT amount FROM entries ORDER BY num').fetchall()
        self.assertEqual(amounts, [(3333,), (3333,)])

    def test_invalid_paid_count_leaves_no_purchase(self):
        for paid in (-1, 10, 11):
            with self.assertRaises(ValueError):
                database.save_purchase('cartao', 'Teste', 'eu', 100000, 10, '2026-11', 'cartao', paid)
        with database.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM purchases').fetchone()[0], 0)

    def test_recurring_projection_is_idempotent_and_cancellation_keeps_history(self):
        rid = planning.save_recurring('Netflix', 3990, 'mae', 31, '2026-11')
        self.assertFalse(planning.recurring_for_month('2026-10'))
        for _ in range(3):
            self.assertIn('Total gasto: R$ 39,90', build_summary('2027-02'))
        self.assertIn('vence 28/02', build_report('2027-02'))
        planning.stop_recurring(rid, '2027-02')
        self.assertEqual(len(planning.recurring_for_month('2027-02')), 1)
        self.assertFalse(planning.recurring_for_month('2027-03'))
        with database.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM entries').fetchone()[0], 0)

    def test_leisure_current_income_fixed_installments_and_reserve(self):
        database.save_purchase('receita', 'Salário', 'eu', 500000, 1, '2026-11')
        database.save_purchase('cartao', 'Notebook', 'pai', 100000, 10, '2026-11', 'cartao', 6)
        database.save_purchase('avista', 'Mercado', 'eu', 50000, 1, '2026-11')
        planning.save_recurring('Aluguel', 150000, 'eu', 5, '2026-11')
        planning.set_reserve(100000)
        with patch.object(planning, 'current_month', return_value='2026-11'), \
             patch.object(planning, 'today', return_value=date(2026, 11, 10)):
            data = planning.leisure_data('2026-11')
        self.assertEqual(data['available'], 190000)
        self.assertEqual(data['daily'], 190000 // 21)
        self.assertEqual(data['weekly'], 190000 * 7 // 21)
        self.assertFalse(data['estimated'])
        self.assertIn('Total gasto: R$ 2.100,00', build_summary('2026-11'))

    def test_income_average_is_limited_to_three_previous_calendar_months(self):
        for month, amount in [('2026-07', 999999), ('2026-08', 300000), ('2026-10', 500000)]:
            database.save_purchase('receita', 'Salário', 'eu', amount, 1, month)
        data = planning.leisure_data('2026-11')
        self.assertTrue(data['estimated'])
        self.assertEqual(data['history_count'], 2)
        self.assertEqual(data['basis'], 400000)
        self.assertEqual(data['income'], 0)

    def test_no_income_and_overspending_never_show_negative_leisure(self):
        database.save_purchase('avista', 'Despesa', 'eu', 10000, 1, '2026-11')
        self.assertEqual(planning.leisure_data('2026-11')['available'], 0)
        planning.set_reserve(0)
        self.assertEqual(planning.get_reserve(), 0)

    def test_future_fixed_can_be_cancelled_before_start(self):
        rid = planning.save_recurring('Assinatura futura', 1000, start_month='2027-01')
        planning.stop_recurring(rid, '2026-11')
        self.assertFalse(planning.recurring_for_month('2027-01'))
        self.assertFalse(planning.recurring_page())

    def test_migration_preserves_existing_database(self):
        legacy_path = str(Path(self.temp.name) / 'legacy.db')
        with sqlite3.connect(legacy_path) as c:
            c.execute('CREATE TABLE purchases (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, '
                      'description TEXT NOT NULL, tag TEXT NOT NULL, total INTEGER NOT NULL, '
                      'parcelas INTEGER NOT NULL DEFAULT 1, created TEXT NOT NULL)')
            c.execute("INSERT INTO purchases VALUES (1,'avista','Antigo','eu',10000,1,'2026-10-01')")
        with patch.object(database, 'DB_PATH', legacy_path):
            database.init_db()
            database.init_db()
            with database.db() as c:
                self.assertEqual(c.execute('SELECT description,total,method,paid_installments '
                                           'FROM purchases').fetchone(), ('Antigo', 10000, '', 0))


class PresentationTests(unittest.TestCase):
    def test_user_content_is_escaped(self):
        self.assertEqual(render('Título\n<b>Compra & lazer</b>'),
                         '<b>Título</b>\n&lt;b&gt;Compra &amp; lazer&lt;/b&gt;')

    def test_long_unicode_messages_are_split_safely(self):
        text = '📋 Relatório\n' + ('🎉' * 3000) + '\n' + 'Detalhes\n' * 1000
        chunks = split_text(text)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk.encode('utf-16-le')) // 2, 3500)
        self.assertEqual(''.join(chunks).replace('\n', ''), text.replace('\n', ''))
