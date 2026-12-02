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
from datetime import date, timedelta
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from .common import PharmaReturnsRecallCommon


@tagged('post_install', '-at_install')
class TestPharmaRecall(PharmaReturnsRecallCommon):
    """Tests for pharma.recall lifecycle and reconciliation gates."""

    def test_real_recall_sets_recalled_status_without_auto_deviation(self):
        """Real recall moves lot status to recalled without auto-creating a deviation."""
        self.assertEqual(self.released_lot.lot_status, 'released')
        recall = self.env['pharma.recall'].create({
            'reason': 'Critical potency failure',
            'recall_class': 'class_1',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        self.assertEqual(self.released_lot.lot_status, 'recalled')
        self.assertFalse(recall.deviation_id)
        self.assertEqual(recall.deviation_count, 0)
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
        cust_line = recall.customer_ids[0]
        with self.assertRaises(UserError):
            cust_line.action_mark_acknowledged()
        recall.action_start_recovery()
        with self.assertRaises(ValidationError):
            recall.with_user(self.qa_user).action_close_recall()
        cust_line.action_mark_acknowledged()
        with self.assertRaises(ValidationError):
            recall.with_user(self.qa_user).action_close_recall()
        cust_line.unaccounted_explanation = '20 units dispensed to patients.'
        recall.action_move_to_recalled_location()
        recall.with_user(self.qa_user).action_close_recall()
        self.assertEqual(recall.state, 'completed')
        self.assertEqual(recall.qa_closed_by, self.qa_user)

    def test_sold_lot_domain_filters_undelivered_lots(self):
        """Only released lots with at least one done customer delivery match is_sold."""
        self.assertFalse(self.released_lot.is_sold)
        self.assertFalse(self.near_expiry_lot.is_sold)
        domain = [('lot_status', '=', 'released'), ('is_sold', '=', True)]
        self.assertNotIn(self.released_lot, self.env['stock.lot'].search(domain))

        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        self.released_lot.invalidate_recordset(['is_sold'])
        self.assertTrue(self.released_lot.is_sold)
        matching_lots = self.env['stock.lot'].search(domain)
        self.assertIn(self.released_lot, matching_lots)
        self.assertNotIn(self.near_expiry_lot, matching_lots)

    def test_recall_validations_duplicate_batch_future_date_and_state(self):
        """Duplicate batch, future regulatory date, and invalid transitions are rejected."""
        with self.assertRaises(ValidationError):
            self.env['pharma.recall'].create({
                'reason': 'Duplicate batch test',
                'recall_class': 'class_2',
                'batch_ids': [
                    (0, 0, {'lot_id': self.released_lot.id}),
                    (0, 0, {'lot_id': self.released_lot.id}),
                ],
            })
        with self.assertRaises(ValidationError):
            self.env['pharma.recall'].create({
                'reason': 'Future date test',
                'recall_class': 'class_2',
                'regulator_notification_date': date.today() + timedelta(days=5),
            })
        recall = self.env['pharma.recall'].create({
            'reason': 'State guard test',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        with self.assertRaises(UserError):
            recall.action_start_recovery()
        with self.assertRaises(UserError):
            recall.with_user(self.qa_user).action_close_recall()

    def test_move_to_recalled_location_transfers_recovered_and_internal_stock(self):
        """Moving to Recalled Stock transfers recovered qty and internal lot stock to Recalled Products."""
        self.env['stock.quant']._update_available_quantity(
            self.tablet, self.stock_location, 25.0, lot_id=self.released_lot
        )
        recall = self.env['pharma.recall'].create({
            'reason': 'Recalled location transfer test',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
            'customer_ids': [(0, 0, {
                'partner_id': self.customer.id,
                'lot_id': self.released_lot.id,
                'delivered_qty': 40.0,
                'recovered_qty': 15.0,
            })],
        })
        recall.with_user(self.qa_user).action_initiate()
        recall.action_start_recovery()
        recall.action_move_to_recalled_location()

        self.assertEqual(recall.state, 'recalled_stock')
        data_loc = self.env.ref('pharma_returns_recall.stock_location_recalled_products')
        recalled_loc = recall._get_recalled_location()
        self.assertEqual(recalled_loc, data_loc)
        self.assertEqual(recalled_loc.name, 'Recalled Products')

        cust_line = recall.customer_ids[0]
        self.assertTrue(cust_line.recovery_picking_id)
        self.assertEqual(cust_line.recovery_picking_id.state, 'done')
        self.assertEqual(cust_line.recovery_picking_id.location_dest_id, recalled_loc)
        self.assertTrue(recall.internal_recovery_picking_ids)
        self.assertEqual(recall.recovery_picking_count, 2)

        qty_in_stock = self.env['stock.quant']._get_available_quantity(
            self.tablet, self.stock_location, lot_id=self.released_lot
        )
        self.assertEqual(qty_in_stock, 0.0)
        qty_in_recalled = self.env['stock.quant']._get_available_quantity(
            self.tablet, recalled_loc, lot_id=self.released_lot
        )
        self.assertEqual(qty_in_recalled, 40.0)

        action = recall.with_user(self.qa_user).action_create_deviation()
        self.assertEqual(action['res_model'], 'pharma.deviation')
        self.assertEqual(recall.state, 'under_deviation')
        self.assertEqual(recall.deviation_count, 1)
        self.assertEqual(recall.deviation_id.stage, 'recall')
        view_action = recall.action_view_deviation()
        self.assertEqual(view_action['res_model'], 'pharma.deviation')
        self.assertEqual(view_action['view_mode'], 'form')

    def test_recall_deviation_release_moves_to_storage_class_location(self):
        """Closing a recall deviation as Release restores lot_status and moves to storage class."""
        cold_cat = self.env['stock.storage.category'].create({'name': 'Cold Test'})
        cold_loc = self.env['stock.location'].create({
            'name': 'Cold',
            'usage': 'internal',
            'location_id': self.stock_location.id,
            'storage_category_id': cold_cat.id,
            'company_id': self.env.company.id,
        })
        self.tablet.storage_category_id = cold_cat.id

        recall = self.env['pharma.recall'].create({
            'reason': 'Recall release storage test',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
            'customer_ids': [(0, 0, {
                'partner_id': self.customer.id,
                'lot_id': self.released_lot.id,
                'delivered_qty': 20.0,
                'recovered_qty': 10.0,
            })],
        })
        recall.with_user(self.qa_user).action_initiate()
        recall.action_start_recovery()
        recall.action_move_to_recalled_location()
        recalled_loc = recall._get_recalled_location()
        recall.with_user(self.qa_user).action_create_deviation()
        self.assertEqual(recall.state, 'under_deviation')

        deviation = recall.deviation_id
        deviation.with_user(self.qa_user).action_investigate()
        for capa in deviation.capa_ids:
            capa.with_user(self.qa_user).write({'status': 'closed'})
        deviation.with_user(self.qa_user).write({'disposition': 'release'})
        deviation.with_user(self.qa_user).action_close()

        self.assertEqual(recall.state, 'completed')
        self.assertEqual(recall.qa_closed_by, self.qa_user)
        self.assertEqual(self.released_lot.lot_status, 'released')
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(
                self.tablet, recalled_loc, lot_id=self.released_lot
            ),
            0.0,
        )
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(
                self.tablet, cold_loc, lot_id=self.released_lot
            ),
            10.0,
        )

