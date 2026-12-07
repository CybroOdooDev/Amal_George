# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from .common import PharmaReturnsRecallCommon


class TestStockLot(PharmaReturnsRecallCommon):
    """Tests for stock.lot extensions (is_sold, action_recall_lot, action_hold_lot)."""

    def test_is_sold_and_qa_status_actions(self):
        """is_sold reflects net delivered qty; only QA can recall/hold lots."""
        self.assertFalse(self.released_lot.is_sold)
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=5.0)
        self.released_lot.invalidate_recordset(['is_sold'])
        self.assertTrue(self.released_lot.is_sold)
        self.assertIn(self.released_lot, self.env['stock.lot'].search([('is_sold', '=', True)]))

        with self.assertRaises(UserError):
            self.released_lot.with_user(self.role_user).action_hold_lot()
        self.released_lot.with_user(self.qa_user).action_hold_lot()
        self.assertEqual(self.released_lot.lot_status, 'on_hold')

        with self.assertRaises(UserError):
            self.released_lot.with_user(self.role_user).action_recall_lot()
        self.released_lot.with_user(self.qa_user).action_recall_lot()
        self.assertEqual(self.released_lot.lot_status, 'recalled')

