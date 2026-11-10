import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from finance_bot import database, handlers
from finance_bot.planning import get_reserve, recurring_for_month
from finance_bot.utils import add_months, current_month


class ConversationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        for item in (patch.object(database, 'DB_PATH', str(Path(self.temp.name) / 'test.db')),
                     patch.object(handlers, 'OWNER_ID', 123)):
            item.start()
            self.addCleanup(item.stop)
        database.init_db()
        self.ctx = SimpleNamespace(user_data={})
        self.message = SimpleNamespace(reply_text=AsyncMock())
        self.query = SimpleNamespace(answer=AsyncMock(), edit_message_text=AsyncMock(),
                                     message=self.message, from_user=SimpleNamespace(id=123), data='')
        self.update = SimpleNamespace(callback_query=self.query, effective_user=SimpleNamespace(id=123),
                                      effective_message=self.message, message=None)

    async def button(self, data):
        self.update.callback_query = self.query
        self.query.data = data
        self.update.message = None
        await handlers.on_button(self.update, self.ctx)

    async def text(self, text):
        self.update.callback_query = None
        self.message.text = text
        self.update.message = self.message
        await handlers.on_text(self.update, self.ctx)

    async def test_ongoing_purchase_end_to_end_and_repeat_confirmation(self):
        await self.button('new:ongoing')
        await self.text('1000')
        await self.text('10')
        await self.text('6')
        await self.button('feature:month:0')
        await self.text('Notebook <novo> #pai')
        self.assertEqual(self.ctx.user_data['await'], 'feature_confirm')
        with database.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM purchases').fetchone()[0], 0)
        await self.button('feature:save')
        await self.button('feature:save')
        with database.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM purchases').fetchone()[0], 1)
            self.assertEqual(c.execute('SELECT num FROM entries ORDER BY num').fetchall(), [(7,), (8,), (9,), (10,)])
        self.assertNotIn('draft', self.ctx.user_data)

    async def test_fixed_purchase_next_month_then_cancel(self):
        await self.button('new:fixed')
        await self.text('39,90')
        await self.text('31')
        await self.button('feature:month:1')
        await self.text('Streaming #eu')
        await self.button('feature:save')
        month = add_months(current_month(), 1)
        self.assertEqual(len(recurring_for_month(month)), 1)
        await self.button('fixed:stop:1')
        self.assertEqual(len(recurring_for_month(month)), 1)  # Ainda precisa confirmar.
        await self.button('fixed:confirm:1')
        self.assertFalse(recurring_for_month(month))

    async def test_invalid_paid_count_keeps_step_and_does_not_save(self):
        await self.button('new:ongoing')
        await self.text('1000')
        await self.text('10')
        await self.text('10')
        self.assertEqual(self.ctx.user_data['await'], 'feature_paid')
        with database.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM purchases').fetchone()[0], 0)
        await self.button('cancel')
        self.assertNotIn('draft', self.ctx.user_data)

    async def test_reserve_can_be_set_and_cleared(self):
        await self.button('new:reserve')
        await self.text('500')
        self.assertEqual(get_reserve(), 50000)
        await self.button('new:reserve')
        await self.text('0')
        self.assertEqual(get_reserve(), 0)

    async def test_private_buttons_cannot_create_records_for_other_users(self):
        self.query.from_user.id = 456
        await self.button('new:fixed')
        self.assertEqual(self.ctx.user_data, {})
