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
import base64
import io

from PIL import Image

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import PharmaReturnsRecallCommon

def _photo():
    """A small PNG: the customer's photo of the transport damage."""
    buffer = io.BytesIO()
    Image.new('RGB', (4, 4), 'red').save(buffer, 'PNG')
    return base64.b64encode(buffer.getvalue()).decode()


@tagged('post_install', '-at_install')
class TestComplaintCause(PharmaReturnsRecallCommon):
    """Complaint cause: customer-specific, disposal, retention-checked defect,
    and the recall raised by repeated complaints."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        cls.defect_location = cls.env['stock.location'].create({
            'name': 'Manufacturing Defect Hold',
            'usage': 'internal',
            'location_id': cls.warehouse.view_location_id.id,
        })
        company.write({
            'pharma_recalled_location_id': cls.defect_location.id,
            'pharma_complaint_recall_threshold': 3,
            'pharma_complaint_recall_days': 30,
        })
        cls.disposal = cls.warehouse._get_or_create_dispose_location()
        cls.retention_location = cls.env['stock.location'].create({
            'name': 'Reserve Cabinet',
            'usage': 'internal',
            'location_id': cls.warehouse.view_location_id.id,
            'pharma_is_retention_location': True,
        })

    def _complaint(self, cause, qty=10.0, lot=None, **vals):
        """A complaint in review on a delivery of ``qty`` of the batch."""
        lot = lot or self.released_lot
        picking = self.create_outgoing_delivery(self.tablet, lot, qty=qty)
        complaint = self.env['pharma.complaint'].create(dict({
            'picking_id': picking.id,
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'lot_id': lot.id,
            'description': 'Customer complaint',
            'classification': 'major',
            'cause': cause,
            'quantity': qty,
        }, **vals))
        complaint.action_investigate()
        return complaint

    def _coa(self, lot=None, lines=(('Assay', 95.0, 105.0, 99.8, '%'),
                                    ('Friability', 0.0, 1.0, 0.4, '%'))):
        """Released CoA of the batch with its results."""
        lot = lot or self.released_lot
        return self.env['pharma.coa'].create({
            'lot_id': lot.id,
            'product_id': lot.product_id.product_tmpl_id.id,
            'is_locked': True,
            'coa_line_ids': [(0, 0, {
                'parameter': name, 'expected_min': lo, 'expected_max': hi,
                'actual_value': val, 'uom': uom, 'status': 'pass',
            }) for name, lo, hi, val, uom in lines],
        })

    def _retest(self, record, **values):
        """QA enters the re-test values of the reserve sample per parameter."""
        for line in record.retention_check_line_ids:
            line.with_user(self.qa_user).retest_value = values[line.parameter]

    def _on_hand(self, location, lot=None):
        return self.env['stock.quant']._get_available_quantity(
            self.tablet, location, lot_id=lot or self.released_lot, strict=True)

    def _retained_sample(self, lot=None):
        """A confirmed reserve sample of the batch, made from its button."""
        lot = lot or self.released_lot
        self.tablet_tmpl.write({
            'retention_required': True,
            'retention_period_months': 12,
            'retention_location_id': self.retention_location.id,
        })
        lot.action_create_retention_sample()
        sample = lot.retention_sample_ids
        sample.retained_qty = 5.0
        sample.action_confirm()
        return sample

    def test_cause_required_to_review_and_other_needs_customer_cause(self):
        complaint = self.env['pharma.complaint'].create({
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'description': 'No cause yet',
        })
        with self.assertRaisesRegex(UserError, 'cause'):
            complaint.action_investigate()
        with self.assertRaisesRegex(ValidationError, 'customer-specific'):
            complaint.cause = 'other'
        complaint.write({'cause': 'other',
                         'customer_cause': 'Stored next to a radiator at the pharmacy.'})
        complaint.action_investigate()
        self.assertEqual(complaint.state, 'in_review')

    def test_other_cause_moves_no_stock(self):
        complaint = self._complaint('other', customer_cause='Dropped by the pharmacist.')
        with self.assertRaisesRegex(UserError, 'customer-specific'):
            complaint.with_user(self.qa_user).action_process_stock()
        complaint.reply_text = 'Handled with the customer.'
        complaint.closure_justification = 'Customer-specific, no batch impact.'
        complaint.action_close()
        self.assertEqual(complaint.state, 'closed')

    def test_causes(self):
        """A complaint is a Transportation Issue or Other; a recall also has
        Manufacturing Defect; Expired is gone; the recall cause is required."""
        def causes(model):
            return [key for key, _label in self.env[model]._fields['cause'].selection]
        self.assertEqual(causes('pharma.complaint'), ['transport', 'other'])
        self.assertEqual(causes('pharma.recall'), ['manufacturing_defect', 'transport', 'other'])
        self.assertTrue(self.env['pharma.recall']._fields['cause'].required)
        self.assertNotIn('recall_level', self.env['pharma.recall']._fields)
        for cause in ('expired', 'manufacturing_defect'):
            with self.assertRaises(ValueError):
                self._complaint(cause)
        with self.assertRaisesRegex(ValidationError, 'specific cause'):
            self.env['pharma.recall'].create({'reason': 'Unclear', 'cause': 'other'})

    def test_transport_goes_to_disposal(self):
        complaint = self._complaint('transport', qty=8.0)
        complaint.transport_proof = _photo()
        complaint.reply_text = 'Replacement sent.'
        complaint.closure_justification = 'Broken in transit.'
        with self.assertRaisesRegex(ValidationError, 'Process Stock'):
            complaint.action_close()
        complaint.with_user(self.qa_user).action_process_stock()
        self.assertTrue(complaint.stock_processed)
        self.assertEqual(self._on_hand(self.disposal), 8.0)
        self.assertEqual(complaint.stock_picking_ids.location_dest_id, self.disposal)
        self.assertEqual(self.released_lot.lot_status, 'released',
                         'the batch itself stays released')
        with self.assertRaisesRegex(UserError, 'already processed'):
            complaint.with_user(self.qa_user).action_process_stock()
        complaint.action_close()
        self.assertEqual(complaint.state, 'closed')

    def test_transport_needs_photo_and_leaves_our_stock(self):
        self.env['stock.quant']._update_available_quantity(
            self.tablet, self.stock_location, 50.0, lot_id=self.released_lot)
        complaint = self._complaint('transport', qty=5.0)
        before = self._on_hand(self.stock_location)
        with self.assertRaisesRegex(UserError, 'photo'):
            complaint.with_user(self.qa_user).action_process_stock()
        complaint.transport_proof = _photo()
        complaint.with_user(self.qa_user).action_process_stock()
        self.assertEqual(self._on_hand(self.disposal), 5.0)
        self.assertEqual(self._on_hand(self.stock_location), before,
                         'our own stock is not touched by a transportation issue')

    def test_quantity_cannot_exceed_delivered(self):
        complaint = self._complaint('transport', qty=4.0, transport_proof=_photo())
        self.assertEqual(complaint.delivered_qty, 4.0)
        with self.assertRaisesRegex(ValidationError, 'more than'):
            complaint.quantity = 40.0
        with self.assertRaisesRegex(ValidationError, 'more than'):
            self._complaint('transport', qty=4.0, quantity=5.0)
        complaint.quantity = 3.0

    def test_workflow_fields_cannot_be_written(self):
        complaint = self._complaint('transport')
        for vals in ({'stock_processed': True}, {'recall_id': False}):
            with self.assertRaisesRegex(UserError, 'workflow'):
                complaint.with_user(self.qa_user).write(vals)

    def test_repeated_complaints_raise_one_recall(self):
        first = self._complaint('transport', qty=2.0)
        self._complaint('other', qty=2.0, customer_cause='Customer-side mix-up.')
        second = self._complaint('transport', qty=2.0, classification='critical')
        self.assertFalse(first.recall_id, 'Other is not counted, two complaints are not enough')
        third = self._complaint('transport', qty=2.0)
        recall = third.recall_id
        self.assertTrue(recall)
        self.assertEqual(recall.state, 'draft')
        self.assertEqual((first | second | third).recall_id, recall)
        self.assertEqual(recall.cause, 'transport')
        self.assertEqual(recall.recall_class, 'class_1')
        self.assertEqual(recall.batch_ids.lot_id, self.released_lot)
        fourth = self._complaint('transport', qty=2.0)
        self.assertEqual(fourth.recall_id, recall, 'a later complaint joins the open recall')
        self.assertEqual(self.env['pharma.recall'].search_count(
            [('complaint_ids.product_id', '=', self.tablet.id)]), 1)
        with self.assertRaisesRegex(UserError, 'recall'):
            third.with_user(self.qa_user).action_process_stock()
        # The recovered goods are held in the recall location, then the
        # deviation's Reject sends them to disposal; our stock stays (transport).
        self.env['stock.quant']._update_available_quantity(
            self.tablet, self.stock_location, 20.0, lot_id=self.released_lot)
        in_stock = self._on_hand(self.stock_location)
        recall.with_user(self.qa_user).action_initiate()
        self.recover(recall, recovered={recall.customer_ids[:1]: 4.0})
        recall.action_move_to_recalled_location()
        self.assertEqual(self._on_hand(recall.location_dest_id), 4.0)
        self.close_deviation(recall.deviation_id, 'reject')
        self.assertEqual(self._on_hand(self.disposal), 4.0)
        self.assertEqual(self._on_hand(self.stock_location), in_stock)
        self.assertEqual(self.released_lot.lot_status, 'released')

    def test_defect_recall_needs_genuine_verdict(self):
        self._retained_sample()
        self._coa()
        for _i in range(3):
            self.create_outgoing_delivery(self.tablet, self.released_lot, qty=2.0)
        recall = self.env['pharma.recall'].create({
            'reason': 'Tablets crumble at three pharmacies',
            'cause': 'manufacturing_defect',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        qa_recall = recall.with_user(self.qa_user)
        self.assertIn('Start Evaluation', recall.retention_steps)
        with self.assertRaisesRegex(UserError, 'Start Evaluation'):
            qa_recall.action_initiate()
        with self.assertRaises(AccessError):
            recall.with_user(self.operator).action_start_evaluation()
        qa_recall.action_start_evaluation()
        self.assertEqual(recall.state, 'under_evaluation')
        self.assertIn('re-test result', recall.retention_steps)
        self._retest(recall, Assay=99.0, Friability=1.8)
        with self.assertRaisesRegex(UserError, 'verdict'):
            recall.write({'retention_verdict': 'genuine'})
        self.assertIn('Click Initiate Recall', recall.retention_steps)
        with self.assertRaises(AccessError):
            recall.with_user(self.operator).action_initiate()
        # Initiate Recall runs the CoA check (Friability fails: genuine).
        qa_recall.action_initiate()
        self.assertEqual(recall.retention_verdict, 'genuine')
        self.assertFalse(recall.retention_steps)
        self.assertEqual(recall.state, 'initiated')
        self.assertEqual(self.released_lot.lot_status, 'recalled')
        # Recovered goods + our own stock end up in the defect location.
        self.env['stock.quant']._update_available_quantity(
            self.tablet, self.stock_location, 12.0, lot_id=self.released_lot)
        self.recover(recall, recovered=2.0)
        qa_recall.action_move_to_recalled_location()
        self.assertEqual(recall.state, 'qa_decision')
        moved = recall.internal_recovery_picking_ids | recall.customer_ids.recovery_picking_id
        self.assertEqual(moved.location_dest_id, self.defect_location)
        self.assertEqual(self._on_hand(self.defect_location), 14.0)
        self.close_deviation(recall.deviation_id, 'reject')
        self.assertEqual(self._on_hand(self.disposal), 14.0)
        self.assertEqual(self.released_lot.lot_status, 'rejected')
        self.assertEqual(recall.state, 'closed')

    def test_defect_without_reserve_sample_says_how_to_go_on(self):
        """No reserve sample on the batch: the refusal says to create one."""
        recall = self.env['pharma.recall'].create({
            'reason': 'Capsules split',
            'cause': 'manufacturing_defect',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        qa_recall = recall.with_user(self.qa_user)
        self.assertIn('no reserve sample', recall.retention_steps)
        with self.assertRaisesRegex(UserError, 'click Retention Sample'):
            qa_recall.action_start_evaluation()
        # A sample of another batch does not count.
        other_lot = self.env['stock.lot'].create({
            'name': 'LOT-OTHER', 'product_id': self.tablet.id, 'lot_status': 'released'})
        self._retained_sample(other_lot)
        self.assertIn(self.released_lot.name, recall.retention_steps)
        # The batch's own reserve sample can still be recorded.
        self.released_lot.action_create_retention_sample()
        sample = self.released_lot.retention_sample_ids
        self.assertIn('Confirm the draft reserve sample', recall.retention_steps)
        sample.write({'retained_qty': 3.0, 'location_id': self.retention_location.id})
        sample.action_confirm()
        qa_recall.action_start_evaluation()
        self.assertEqual(recall.withdrawal_id.sample_id, sample)
        # No CoA results for the batch: QA adds the parameter tested.
        self.assertFalse(recall.retention_check_line_ids)
        self.assertIn('Load CoA Parameters', recall.retention_steps)
        with self.assertRaisesRegex(UserError, 'no CoA results'):
            recall.with_user(self.qa_user).action_load_coa_lines()
        recall.with_user(self.qa_user).retention_check_line_ids = [(0, 0, {
            'parameter': 'Capsule integrity', 'status': 'fail'})]
        qa_recall.action_initiate()
        self.assertEqual(recall.retention_verdict, 'genuine')
        self.assertEqual(recall.state, 'initiated')


    def test_coa_parameters_are_locked(self):
        """The CoA parameters and limits cannot be changed or removed on the check."""
        self._retained_sample()
        self._coa()
        recall = self.env['pharma.recall'].create({
            'reason': 'Assay doubt',
            'cause': 'manufacturing_defect',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        qa = recall.with_user(self.qa_user)
        qa.action_start_evaluation()
        line = recall.retention_check_line_ids[:1].with_user(self.qa_user)
        self.assertEqual((line.coa_value, line.status), (99.8, 'pending'))
        with self.assertRaisesRegex(UserError, 'come from the batch CoA'):
            line.expected_max = 200.0
        with self.assertRaisesRegex(UserError, 'cannot be removed'):
            line.unlink()
        with self.assertRaisesRegex(UserError, 'already loaded'):
            qa.action_load_coa_lines()
        with self.assertRaises(AccessError):
            recall.retention_check_line_ids.with_user(self.operator).retest_value = 1.0

    def test_recall_destination_from_settings_and_changeable(self):
        """The recall proposes the settings location for its cause, QA can pick
        another one, and the recovered stock is held there."""
        recalled = self.env['stock.location'].create({
            'name': 'Recall Cage', 'usage': 'internal',
            'location_id': self.warehouse.view_location_id.id})
        self.env.company.pharma_recalled_location_id = recalled
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=7.0)
        recall = self.env['pharma.recall'].create({
            'reason': 'Label mix-up',
            'cause': 'manufacturing_defect',
            'other_cause': 'Leaflet of another product',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        self.assertEqual(recall.location_dest_id, recalled,
                         'every cause uses the Recalled Products location')
        recall.cause = 'other'
        self.assertEqual(recall.location_dest_id, recalled)
        recall.cause = 'transport'
        self.assertEqual(recall.location_dest_id, recalled)
        chosen = self.env['stock.location'].create({
            'name': 'QA Hold Bay', 'usage': 'internal',
            'location_id': self.warehouse.view_location_id.id})
        recall.write({'cause': 'other', 'location_dest_id': chosen.id})
        recall.with_user(self.qa_user).action_initiate()
        self.recover(recall, recovered=7.0)
        recall.action_move_to_recalled_location()
        self.assertEqual(self._on_hand(chosen), 7.0)
        self.assertEqual(recall.customer_ids.recovery_picking_id.location_dest_id, chosen)
        with self.assertRaisesRegex(UserError, 'cannot change'):
            recall.location_dest_id = recalled

    def test_defect_recall_moves_reserved_stock_to_settings_location(self):
        """Stock of the batch reserved on an open delivery is unreserved and moved
        to the Manufacturing Defect Location of the settings."""
        self._retained_sample()
        self._coa()
        self.env['stock.quant']._update_available_quantity(
            self.tablet, self.stock_location, 15.0, lot_id=self.released_lot)
        delivery = self.env['stock.picking'].create({
            'partner_id': self.customer.id,
            'picking_type_id': self.outgoing_type.id,
            'location_id': self.stock_location.id,
            'location_dest_id': self.customer_location.id,
            'move_ids': [(0, 0, {
                'product_id': self.tablet.id, 'product_uom_qty': 15.0,
                'uom_id': self.tablet.uom_id.id,
                'location_id': self.stock_location.id,
                'location_dest_id': self.customer_location.id,
            })],
        })
        delivery.action_confirm()
        delivery.action_assign()
        self.assertEqual(delivery.move_ids.quantity, 15.0, 'the batch is reserved')
        recall = self.env['pharma.recall'].create({
            'reason': 'Tablets crumble',
            'cause': 'manufacturing_defect',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        qa_recall = recall.with_user(self.qa_user)
        qa_recall.action_start_evaluation()
        self._retest(recall, Assay=97.0, Friability=1.4)
        qa_recall.action_initiate()
        self.recover(recall)
        qa_recall.action_move_to_recalled_location()
        self.assertEqual(self._on_hand(self.defect_location), 15.0)
        self.assertEqual(self._on_hand(self.stock_location), 0.0)
        self.assertEqual(delivery.move_ids.quantity, 0.0, 'the delivery no longer holds it')

    def test_recall_moving_nothing_says_so(self):
        recall = self.env['pharma.recall'].create({
            'reason': 'Precaution',
            'cause': 'other', 'other_cause': 'Quality concern',
            'batch_ids': [(0, 0, {'lot_id': self.near_expiry_lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        self.recover(recall)
        recall.action_move_to_recalled_location()
        self.assertEqual(recall.state, 'qa_decision')
        self.assertIn('No stock was moved', recall.message_ids[:1].body)

    def test_transport_recall_holds_only_delivered_goods(self):
        """Transportation issue: only the recovered delivered goods come in, our
        own stock stays and the batch stays released; Reject sends them to
        disposal, still without touching our stock."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=9.0)
        self.env['stock.quant']._update_available_quantity(
            self.tablet, self.stock_location, 25.0, lot_id=self.released_lot)
        in_stock = self._on_hand(self.stock_location)
        recall = self.env['pharma.recall'].create({
            'reason': 'Pallets crushed by the carrier',
            'cause': 'transport',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        qa_recall = recall.with_user(self.qa_user)
        with self.assertRaisesRegex(UserError, 'only for a manufacturing defect'):
            qa_recall.action_start_evaluation()
        qa_recall.action_initiate()
        self.assertEqual(self.released_lot.lot_status, 'released')
        with self.assertRaisesRegex(UserError, 'before it is initiated'):
            recall.cause = 'manufacturing_defect'
        self.assertFalse(recall.retention_steps)
        self.recover(recall, recovered=9.0)
        recall.action_move_to_recalled_location()
        self.assertEqual(self._on_hand(recall.location_dest_id), 9.0)
        self.assertFalse(recall.internal_recovery_picking_ids)
        self.assertEqual(recall.mock_reconciled_percentage, 100.0)
        self.close_deviation(recall.deviation_id, 'reject')
        self.assertEqual(self._on_hand(self.disposal), 9.0)
        self.assertEqual(self._on_hand(self.stock_location), in_stock)
        self.assertEqual(self.released_lot.lot_status, 'released')

    def test_defect_recall_not_genuine_is_not_required(self):
        """All CoA parameters within limits: Initiate Recall records Not Genuine,
        nothing is recalled and the recall ends as Not Required."""
        self._retained_sample()
        self._coa()
        self.env['stock.quant']._update_available_quantity(
            self.tablet, self.stock_location, 10.0, lot_id=self.released_lot)
        recall = self.env['pharma.recall'].create({
            'reason': 'Suspected friability failure',
            'cause': 'manufacturing_defect',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        qa_recall = recall.with_user(self.qa_user)
        qa_recall.action_start_evaluation()
        self._retest(recall, Assay=100.0, Friability=0.6)
        qa_recall.action_initiate()
        self.assertEqual(recall.retention_verdict, 'not_genuine')
        self.assertEqual(recall.state, 'not_required')
        self.assertEqual(self.released_lot.lot_status, 'released')
        self.assertFalse(recall.internal_recovery_picking_ids)
        self.assertEqual(self._on_hand(self.defect_location), 0.0)
        # Not genuine: a complaint on the batch is still possible.
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=3.0)
        self.assertFalse(delivery.pharma_in_recall)
        form = self.env['pharma.complaint'].new({'description': 'x'})
        form.picking_id = delivery
        self.assertFalse(form._onchange_picking_id())

    def _closed_recall(self, disposition, lot):
        recall = self.env['pharma.recall'].create({
            'reason': 'Wrong leaflet',
            'cause': 'other', 'other_cause': 'Quality concern',
            'batch_ids': [(0, 0, {'lot_id': lot.id})],
        })
        recall.with_user(self.qa_user).action_initiate()
        self.recover(recall, recovered=4.0)
        recall.action_move_to_recalled_location()
        self.close_deviation(recall.deviation_id, disposition)
        self.assertEqual(recall.state, 'closed')
        return recall

    def test_recalled_delivery_cannot_be_complained_about(self):
        """Only a delivery whose recall sent the stock to disposal shows the
        alert and is refused; a recall in progress or released does not."""
        released = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        other_lot = self.released_lot.copy({'name': 'LOT-DISPOSED'})
        disposed = self.create_outgoing_delivery(self.tablet, other_lot, qty=10.0)
        Complaint = self.env['pharma.complaint']

        def picked(delivery):
            delivery.invalidate_recordset(['pharma_in_recall'])
            form = Complaint.new({'description': 'x'})
            form.picking_id = delivery
            return form, form._onchange_picking_id()

        self._closed_recall('release', self.released_lot)
        form, result = picked(released)
        self.assertFalse(result, 'a released recall shows no alert')
        self.assertEqual(form.picking_id, released)

        recall = self._closed_recall('reject', other_lot)
        delivery = disposed
        self.assertTrue(delivery.pharma_in_recall)
        form, result = picked(delivery)
        self.assertEqual(result['warning']['title'], 'Already recalled')
        self.assertIn(recall.name, result['warning']['message'])
        self.assertIn('disposal', result['warning']['message'])
        self.assertFalse(form.picking_id or form.partner_id or form.lot_id)
        with self.assertRaisesRegex(ValidationError, 'already been recalled'):
            Complaint.create({
                'picking_id': delivery.id,
                'partner_id': delivery.partner_id.id,
                'product_id': self.tablet.id,
                'lot_id': other_lot.id,
                'description': 'Complaint on a disposed delivery',
                'cause': 'transport',
                'quantity': 2.0,
            })
        self.assertNotIn('recalled_back_qty', Complaint._fields)
