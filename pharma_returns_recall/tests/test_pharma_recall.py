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

    def test_real_recall_sets_recalled_status(self):
        """Initiating marks the batch Recalled; the deviation comes with the stock."""
        self.assertEqual(self.released_lot.lot_status, 'released')
        recall = self.env['pharma.recall'].create({
            'cause': 'other', 'other_cause': 'Quality concern',
            'reason': 'Critical potency failure',
            'recall_class': 'class_1',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        self.assertEqual(self.released_lot.lot_status, 'recalled')
        self.assertEqual(recall.state, 'initiated')
        self.assertFalse(recall.deviation_id)
        self.recover(recall)
        self.assertEqual(recall.state, 'recovery')
        recall.action_move_to_recalled_location()
        self.assertEqual(recall.state, 'qa_decision')
        self.assertEqual(recall.deviation_id.stage, 'recall')
        self.assertEqual(recall.deviation_id.classification, 'critical')

    def test_reconciliation_gate_before_qa_decision(self):
        """Recall needs every customer notified, acknowledged and, when stock is
        recovered, every missing quantity explained."""
        recall = self.env['pharma.recall'].create({
            'cause': 'other', 'other_cause': 'Quality concern',
            'reason': 'Defective seal recall',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
            'customer_ids': [(0, 0, {
                'partner_id': self.customer.id,
                'lot_id': self.released_lot.id,
                'delivered_qty': 100.0,
                'acknowledgement_status': 'pending',
            })],
        })
        qa = recall.with_user(self.qa_user)
        qa.action_initiate()
        with self.assertRaisesRegex(UserError, 'Notify Customers'):
            qa.action_start_recovery()
        qa.action_send_notifications()
        qa.action_start_recovery()
        recall.recover_stock = True
        cust_line = recall.customer_ids[0]
        cust_line.recovered_qty = 80.0
        with self.assertRaisesRegex(ValidationError, 'acknowledged'):
            qa.action_move_to_recalled_location()
        cust_line.action_mark_acknowledged()
        with self.assertRaisesRegex(ValidationError, 'explanation'):
            qa.action_move_to_recalled_location()
        cust_line.unaccounted_explanation = '20 units dispensed to patients.'
        qa.action_move_to_recalled_location()
        self.assertEqual(recall.state, 'qa_decision')
        with self.assertRaisesRegex(UserError, 'Close deviation'):
            qa.action_close_recall()
        self.close_deviation(recall.deviation_id, 'reject')
        self.assertEqual(recall.state, 'closed')
        self.assertEqual(recall.qa_closed_by, self.qa_user)

    def test_sold_lot_domain_filters_undelivered_lots(self):
        """Only released lots with at least one done customer delivery match is_sold."""
        self.assertFalse(self.released_lot.is_sold)
        self.assertFalse(self.near_expiry_lot.is_sold)
        domain = [('lot_status', '=', 'released'), ('is_sold', '=', True)]
        self.assertNotIn(self.released_lot, self.env['stock.lot'].search(domain))

        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        self.released_lot.invalidate_recordset(['is_sold'])
        self.assertTrue(self.released_lot.is_sold)
        matching_lots = self.env['stock.lot'].search(domain)
        self.assertIn(self.released_lot, matching_lots)
        self.assertNotIn(self.near_expiry_lot, matching_lots)

        # Fully returned lot has net delivered qty = 0 and is no longer recallable.
        ret = delivery.sudo()._create_return()
        ret.sudo().action_confirm()
        for move in ret.move_ids:
            move.move_line_ids.sudo().unlink()
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id, 'picking_id': ret.id,
                'product_id': self.tablet.id, 'uom_id': self.tablet.uom_id.id,
                'lot_id': self.released_lot.id, 'quantity': 10.0, 'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret.company_id.id,
            })
            move.picked = True
        ret.sudo()._action_done()
        self.released_lot.invalidate_recordset(['is_sold'])
        self.assertFalse(self.released_lot.is_sold)
        self.assertNotIn(self.released_lot, self.env['stock.lot'].search(domain))

    def test_recall_validations_duplicate_batch_future_date_and_state(self):
        """Duplicate batch, future regulatory date, and invalid transitions are rejected."""
        with self.assertRaises(ValidationError):
            self.env['pharma.recall'].create({
                'cause': 'other', 'other_cause': 'Quality concern',
                'reason': 'Duplicate batch test',
                'recall_class': 'class_2',
                'batch_ids': [
                    (0, 0, {'lot_id': self.released_lot.id}),
                    (0, 0, {'lot_id': self.released_lot.id}),
                ],
            })
        recall = self.env['pharma.recall'].create({
            'cause': 'other', 'other_cause': 'Quality concern',
            'reason': 'State guard test',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        with self.assertRaises(UserError):
            recall.action_start_recovery()
        with self.assertRaises(UserError):
            recall.action_move_to_recalled_location()
        with self.assertRaises(UserError):
            recall.with_user(self.qa_user).action_close_recall()
        with self.assertRaisesRegex(UserError, 'only for a manufacturing defect'):
            recall.with_user(self.qa_user).action_start_evaluation()

    def test_defect_recall_holds_recovered_and_internal_stock_then_release(self):
        """Manufacturing defect: the recovered quantity and our own stock go to the
        recall location; the deviation's Release puts them back in stock."""
        self.env['stock.quant']._update_available_quantity(
            self.tablet, self.stock_location, 25.0, lot_id=self.released_lot
        )
        recall = self.env['pharma.recall'].create({
            'reason': 'Recalled location transfer test',
            'recall_class': 'class_2',
            'cause': 'manufacturing_defect',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
            'customer_ids': [(0, 0, {
                'partner_id': self.customer.id,
                'lot_id': self.released_lot.id,
                'delivered_qty': 40.0,
                'acknowledgement_status': 'acknowledged',
                'unaccounted_explanation': 'Dispensed.',
            })],
        })
        # Stands in for a confirmed CoA check (tested in test_pharma_complaint_cause).
        recall.write({'state': 'initiated'})
        self.released_lot.lot_status = 'recalled'
        self.recover(recall, recovered=15.0)
        recall.action_move_to_recalled_location()

        self.assertEqual(recall.state, 'qa_decision')
        recall_loc = recall.location_dest_id
        self.assertTrue(recall_loc)
        cust_line = recall.customer_ids[0]
        self.assertEqual(cust_line.recovery_picking_id.state, 'done')
        self.assertEqual(cust_line.recovery_picking_id.location_dest_id, recall_loc)
        self.assertTrue(recall.internal_recovery_picking_ids)
        self.assertEqual(recall.recovery_picking_count, 2)
        quant = self.env['stock.quant']
        self.assertEqual(quant._get_available_quantity(
            self.tablet, self.stock_location, lot_id=self.released_lot, strict=True), 0.0)
        self.assertEqual(quant._get_available_quantity(
            self.tablet, recall_loc, lot_id=self.released_lot), 40.0)

        self.close_deviation(recall.deviation_id, 'release')
        self.assertEqual(recall.state, 'closed')
        self.assertEqual(self.released_lot.lot_status, 'released')
        self.assertEqual(quant._get_available_quantity(
            self.tablet, recall_loc, lot_id=self.released_lot), 0.0)
        self.assertEqual(quant._get_available_quantity(
            self.tablet, self.warehouse.lot_stock_id, lot_id=self.released_lot), 40.0)

        # Stock Moves smart button: the move lines of every recall transfer.
        pickings = recall._pharma_stock_pickings()
        self.assertEqual(recall.stock_move_count, len(pickings.move_ids))
        action = recall.action_view_stock_moves()
        self.assertEqual(action['res_model'], 'stock.move.line')
        lines = self.env['stock.move.line'].search(action['domain'])
        self.assertIn(recall_loc, lines.location_dest_id)
        self.assertIn(recall_loc, lines.location_id)

    def test_customer_traceability_shown_from_draft(self):
        """The customers who received the batch are listed as soon as the batch
        is in scope, before Initiate Recall; removing the batch drops them."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=12.0)
        recall = self.env['pharma.recall'].create({
            'reason': 'Leaflet misprint',
            'cause': 'other', 'other_cause': 'Labelling',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        self.assertEqual(recall.state, 'draft')
        line = recall.customer_ids
        self.assertEqual(line.partner_id, self.customer)
        self.assertEqual(line.delivered_qty, 12.0)
        self.assertEqual(line.acknowledgement_status, 'pending')
        # A later delivery before initiation is reflected on the line.
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=3.0)
        recall.with_user(self.qa_user).action_initiate()
        self.assertEqual(recall.customer_ids, line)
        self.assertEqual(line.delivered_qty, 15.0)

        other = self.env['pharma.recall'].create({
            'reason': 'Wrong batch picked', 'cause': 'other', 'other_cause': 'Typo',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        self.assertTrue(other.customer_ids)
        other.write({'batch_ids': [(5, 0, 0)]})
        self.assertFalse(other.customer_ids)

    def test_customer_traceability_on_the_form(self):
        """Adding a batch on the form shows its customers right away."""
        from odoo.tests import Form
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=7.0)
        form = Form(self.env['pharma.recall'])
        form.reason = 'Seal defect'
        form.cause = 'other'
        form.other_cause = 'Packaging'
        with form.batch_ids.new() as batch:
            batch.lot_id = self.released_lot
        self.assertEqual(len(form.customer_ids), 1)
        recall = form.save()
        self.assertEqual(recall.customer_ids.partner_id, self.customer)
        self.assertEqual(recall.customer_ids.delivered_qty, 7.0)

    def test_release_returns_stock_where_it_came_from(self):
        """Release puts every quantity back where it came from: our own stock in
        the location it was taken from, the stock recovered from the customer in
        the location it was delivered from (not the default stock location)."""
        Location = self.env['stock.location']
        shelf_own = Location.create({'name': 'Shelf Own', 'usage': 'internal',
                                     'location_id': self.stock_location.id})
        shelf_shipped = Location.create({'name': 'Shelf Shipped', 'usage': 'internal',
                                         'location_id': self.stock_location.id})
        self.env['stock.quant']._update_available_quantity(
            self.tablet, shelf_own, 25.0, lot_id=self.released_lot)
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=40.0,
                                      location=shelf_shipped)
        recall = self.env['pharma.recall'].create({
            'reason': 'Potency drift', 'cause': 'manufacturing_defect',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        self.assertEqual(recall.customer_ids.delivered_qty, 40.0)
        # Stands in for a confirmed CoA check (tested in test_pharma_complaint_cause).
        recall.write({'state': 'initiated'})
        self.released_lot.lot_status = 'recalled'
        self.recover(recall, recovered=15.0)
        recall.action_move_to_recalled_location()
        quant = self.env['stock.quant']
        recall_loc = recall.location_dest_id
        self.assertEqual(quant._get_available_quantity(
            self.tablet, recall_loc, lot_id=self.released_lot), 40.0)

        self.close_deviation(recall.deviation_id, 'release')
        self.assertEqual(recall.state, 'closed')
        self.assertEqual(quant._get_available_quantity(
            self.tablet, recall_loc, lot_id=self.released_lot), 0.0)
        self.assertEqual(quant._get_available_quantity(
            self.tablet, shelf_own, lot_id=self.released_lot, strict=True), 25.0)
        self.assertEqual(quant._get_available_quantity(
            self.tablet, shelf_shipped, lot_id=self.released_lot, strict=True), 15.0)
        self.assertEqual(quant._get_available_quantity(
            self.tablet, self.stock_location, lot_id=self.released_lot, strict=True), 0.0)

    def test_other_cause_holds_only_recovered_stock_then_reject(self):
        """Other cause: only the recovered quantity comes in; Reject rejects the
        batch and sends all its stock to Disposal."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        self.env['stock.quant']._update_available_quantity(
            self.tablet, self.stock_location, 5.0, lot_id=self.released_lot)
        recall = self.env['pharma.recall'].create({
            'reason': 'Wrong leaflet',
            'cause': 'other', 'other_cause': 'Quality concern',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        self.recover(recall, recovered=10.0)
        recall.action_move_to_recalled_location()
        quant = self.env['stock.quant']
        recall_loc = recall.location_dest_id
        self.assertEqual(quant._get_available_quantity(
            self.tablet, recall_loc, lot_id=self.released_lot), 10.0)
        self.assertEqual(quant._get_available_quantity(
            self.tablet, self.stock_location, lot_id=self.released_lot, strict=True), 5.0)
        self.close_deviation(recall.deviation_id, 'reject')
        disposal = self.warehouse._get_or_create_dispose_location()
        self.assertEqual(self.released_lot.lot_status, 'rejected')
        self.assertEqual(quant._get_available_quantity(
            self.tablet, disposal, lot_id=self.released_lot), 15.0)
        self.assertEqual(recall.state, 'closed')

    def test_recover_stock_off_moves_no_customer_stock(self):
        """Without Recover Stock the recovered quantity is not asked for."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=6.0)
        recall = self.env['pharma.recall'].create({
            'reason': 'Precautionary notice',
            'cause': 'other', 'other_cause': 'Quality concern',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        self.recover(recall)
        self.assertFalse(recall.recover_stock)
        recall.action_move_to_recalled_location()
        self.assertFalse(recall.customer_ids.recovery_picking_id)
        self.assertEqual(recall.state, 'qa_decision')
        with self.assertRaisesRegex(UserError, 'Recover Stock'):
            recall.recover_stock = True

    def test_cancel_releases_the_batch(self):
        recall = self.env['pharma.recall'].create({
            'cause': 'other', 'other_cause': 'Quality concern',
            'reason': 'Created on the wrong batch',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        qa = recall.with_user(self.qa_user)
        qa.action_initiate()
        self.assertEqual(self.released_lot.lot_status, 'recalled')
        qa.action_cancel()
        self.assertEqual(recall.state, 'cancelled')
        self.assertEqual(self.released_lot.lot_status, 'released')
        other = self.env['pharma.recall'].create({
            'cause': 'other', 'other_cause': 'Quality concern',
            'reason': 'Too late to cancel',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        other.with_user(self.qa_user).action_initiate()
        self.recover(other)
        with self.assertRaisesRegex(UserError, 'before the Recovery'):
            other.with_user(self.qa_user).action_cancel()

    def test_recall_routes_to_storage_class_recalled_location(self):
        """Recalling a lot moves recovered stock into the recalled location
        matching the product's Storage Class (e.g., Recalled Ambient)."""
        recalled_ambient = self.env.ref('pharma_returns_recall.stock_location_recalled_ambient')
        self.assertEqual(
            recalled_ambient.storage_category_id,
            self.env.ref('pharmaceutical_distribution.storage_category_ambient'),
        )
        for xmlid in (
            'pharma_returns_recall.stock_location_recalled_controlled_cool',
            'pharma_returns_recall.stock_location_recalled_cold',
            'pharma_returns_recall.stock_location_recalled_frozen',
        ):
            self.assertTrue(self.env.ref(xmlid).storage_category_id)

        self.tablet.product_tmpl_id.storage_category_id = recalled_ambient.storage_category_id.id
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        recall = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Ambient excursion during transit',
            'reason': 'Ambient excursion during transit',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        self.assertEqual(recall.location_dest_id, recalled_ambient)
        self.recover(recall, qty=4.0)
        recall.action_move_to_recalled_location()
        Quant = self.env['stock.quant']
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, recalled_ambient, lot_id=self.released_lot), 4.0)
        self.close_deviation(recall.deviation_id, 'release')
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, recalled_ambient, lot_id=self.released_lot), 0.0)

    def test_rejected_recall_destruction_wizard_moves_to_inventory_loss(self):
        """Rejected recall opens Destruction wizard and moves stock to Inventory Loss."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=6.0)
        recall = self.env['pharma.recall'].create({
            'cause': 'other',
            'other_cause': 'Packaging defect',
            'reason': 'Damaged blister packs',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        self.recover(recall, qty=6.0)
        recall.action_move_to_recalled_location()
        self.close_deviation(recall.deviation_id, 'reject')

        action = recall.with_user(self.qa_user).action_open_destruction_wizard()
        wizard = self.env['pharma.destruction.wizard'].browse(action['res_id'])
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertEqual(wizard.line_ids.lot_id, self.released_lot)
        self.assertEqual(wizard.line_ids.quantity, 6.0)

        wizard.with_user(self.qa_user).write({
            'destruction_method': 'autoclaving',
            'witness_id': self.qa_user.id,
            'certificate': b'recall-cert-pdf',
            'certificate_filename': 'recall_cert.pdf',
        })
        wizard.with_user(self.qa_user).action_confirm_destruction()

        self.assertTrue(recall.destroyed)
        self.assertEqual(recall.destruction_method, 'autoclaving')
        Quant = self.env['stock.quant']
        disposal = self.warehouse._get_or_create_dispose_location()
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, disposal, lot_id=self.released_lot), 0.0)
        self.tablet.invalidate_recordset(['qty_available'])
        self.assertEqual(self.tablet.qty_available, 0.0)
