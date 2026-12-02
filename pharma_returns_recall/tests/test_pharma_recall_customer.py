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
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from .common import PharmaReturnsRecallCommon


@tagged('post_install', '-at_install')
class TestPharmaRecallCustomer(PharmaReturnsRecallCommon):
    """Tests for pharma.recall.customer acknowledgement and unaccounted qty."""

    def test_unaccounted_qty_and_acknowledgement(self):
        """Customer line computes unaccounted_qty and updates acknowledgement."""
        recall = self.env['pharma.recall'].create({
            'reason': 'Customer reconciliation line test',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
            'customer_ids': [(0, 0, {
                'partner_id': self.customer.id,
                'lot_id': self.released_lot.id,
                'delivered_qty': 60.0,
                'recovered_qty': 45.0,
            })],
        })
        line = recall.customer_ids[0]
        self.assertEqual(line.unaccounted_qty, 15.0)
        with self.assertRaises(UserError):
            line.action_mark_acknowledged()
        recall.with_user(self.qa_user).action_initiate()
        recall.action_start_recovery()
        line.action_mark_acknowledged()
        self.assertEqual(line.acknowledgement_status, 'acknowledged')
        self.assertTrue(line.acknowledgement_date)

    def test_recovered_qty_and_duplicate_validations(self):
        """Recovered qty cannot exceed delivered_qty or be negative, and lines cannot duplicate."""
        recall = self.env['pharma.recall'].create({
            'reason': 'Quantity validation test',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
            'customer_ids': [(0, 0, {
                'partner_id': self.customer.id,
                'lot_id': self.released_lot.id,
                'delivered_qty': 50.0,
                'recovered_qty': 10.0,
            })],
        })
        line = recall.customer_ids[0]
        with self.assertRaises(ValidationError):
            line.recovered_qty = 51.0
        with self.assertRaises(ValidationError):
            line.recovered_qty = -1.0
        with self.assertRaises(ValidationError):
            self.env['pharma.recall.customer'].create({
                'recall_id': recall.id,
                'partner_id': self.customer.id,
                'lot_id': self.released_lot.id,
                'delivered_qty': 10.0,
            })

