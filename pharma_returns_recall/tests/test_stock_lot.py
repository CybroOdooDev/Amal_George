# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from odoo.exceptions import AccessError
from odoo.tests import tagged
from .common import PharmaReturnsRecallCommon


@tagged('post_install', '-at_install')
class TestStockLot(PharmaReturnsRecallCommon):
    """Tests for stock.lot QA-controlled recall and hold methods."""

    def test_qa_can_recall_and_hold_lot(self):
        """QA user can recall or place a lot on hold."""
        lot = self.create_lot(self.tablet, 'LOT-QA-CTRL-01')
        lot.with_user(self.qa_user).action_hold_lot()
        self.assertEqual(lot.lot_status, 'on_hold')
        lot.with_user(self.qa_user).action_recall_lot()
        self.assertEqual(lot.lot_status, 'recalled')

    def test_non_qa_cannot_recall_or_hold_lot(self):
        """Non-QA user is blocked from recalling or holding a lot."""
        regular_user = self.env['res.users'].create({
            'name': 'Regular Warehouse User',
            'login': 'reg_wh_user_test',
            'email': 'wh@pharma.test',
        })
        lot = self.create_lot(self.tablet, 'LOT-QA-CTRL-02')
        with self.assertRaises(AccessError):
            lot.with_user(regular_user).action_recall_lot()
        with self.assertRaises(AccessError):
            lot.with_user(regular_user).action_hold_lot()

