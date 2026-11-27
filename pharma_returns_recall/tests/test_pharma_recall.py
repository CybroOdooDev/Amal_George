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
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from .common import PharmaReturnsRecallCommon


@tagged('post_install', '-at_install')
class TestPharmaRecall(PharmaReturnsRecallCommon):
    """Tests for pharma.recall lifecycle and reconciliation gates."""

    def test_real_recall_sets_recalled_status_and_deviation(self):
        """Real recall moves lot status to recalled and creates a deviation."""
        self.assertEqual(self.released_lot.lot_status, 'released')
        recall = self.env['pharma.recall'].create({
            'reason': 'Critical potency failure',
            'recall_class': 'class_1',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        self.assertEqual(self.released_lot.lot_status, 'recalled')
        self.assertTrue(recall.deviation_id)
        self.assertEqual(recall.deviation_id.stage, 'recall')
        self.assertEqual(recall.state, 'initiated')

    def test_reconciliation_completion_gate(self):
        """Completion gate enforces acknowledgement and unaccounted justification."""
        recall = self.env['pharma.recall'].create({
            'reason': 'Defective seal recall',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
            'customer_ids': [(0, 0, {
                'partner_id': self.customer.id,
                'lot_id': self.released_lot.id,
                'delivered_qty': 100.0,
                'acknowledgement_status': 'pending',
                'recovered_qty': 80.0,
            })],
        })
        recall.with_user(self.qa_user).action_initiate()
        recall.action_start_reconciliation()
        with self.assertRaises(ValidationError):
            recall.with_user(self.qa_user).action_close_recall()
        cust_line = recall.customer_ids[0]
        cust_line.action_mark_acknowledged()
        with self.assertRaises(ValidationError):
            recall.with_user(self.qa_user).action_close_recall()
        cust_line.unaccounted_explanation = '20 units dispensed to patients.'
        recall.with_user(self.qa_user).action_close_recall()
        self.assertEqual(recall.state, 'completed')
        self.assertEqual(recall.qa_closed_by, self.qa_user)

