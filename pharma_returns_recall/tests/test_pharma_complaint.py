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
class TestPharmaComplaint(PharmaReturnsRecallCommon):
    """Tests for pharma.complaint workflow, deadlines, ADR alerts, and alias."""

    def test_response_deadline_computation(self):
        """Response deadline is computed from received_date and classification."""
        today = date.today()
        complaint = self.env['pharma.complaint'].create({
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'lot_id': self.released_lot.id,
            'description': 'Critical contamination report',
            'classification': 'critical',
            'received_date': today,
        })
        self.assertEqual(complaint.response_deadline, today + timedelta(days=1))

    def test_adr_schedules_pv_activity(self):
        """Flagging is_adr schedules an activity for the PV officer."""
        complaint = self.env['pharma.complaint'].create({
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'lot_id': self.released_lot.id,
            'description': 'Patient reported severe rash',
            'classification': 'critical',
            'is_adr': True,
        })
        activities = self.env['mail.activity'].search([
            ('res_model', '=', 'pharma.complaint'),
            ('res_id', '=', complaint.id),
            ('user_id', '=', self.pv_user.id),
        ])
        self.assertTrue(activities)

    def test_investigate_complaint(self):
        """Reviewing complaint transitions it to in_review."""
        complaint = self.env['pharma.complaint'].create({
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'lot_id': self.released_lot.id,
            'description': 'Broken tablets in bottle',
            'classification': 'major',
        })
        complaint.action_investigate()
        self.assertEqual(complaint.state, 'in_review')

    def test_complaint_closure_gate(self):
        """Closure requires reply text and closure justification."""
        complaint = self.env['pharma.complaint'].create({
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'lot_id': self.released_lot.id,
            'description': 'Packaging scuff',
            'classification': 'minor',
        })
        complaint.action_investigate()
        with self.assertRaises(ValidationError):
            complaint.action_close()
        complaint.reply_text = 'Isolated transit scuff.'
        with self.assertRaises(ValidationError):
            complaint.action_close()
        complaint.closure_justification = 'No manufacturing impact.'
        complaint.action_close()
        self.assertEqual(complaint.state, 'closed')
        self.assertEqual(complaint.reply_date, date.today())
        self.assertTrue(
            any('Isolated transit scuff.' in (m.body or '') for m in complaint.message_ids),
            "Customer reply email body must be recorded in chatter.",
        )


    def test_picking_onchange_populates_customer_and_filters_items(self):
        """Selecting a delivery order auto-selects customer and filters product/lots."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=25.0)
        complaint = self.env['pharma.complaint'].new({
            'picking_id': delivery.id,
            'description': 'Delivery-linked complaint test',
        })
        complaint._onchange_picking_id()
        self.assertEqual(complaint.partner_id, self.customer)
        self.assertEqual(complaint.product_id, self.tablet)
        self.assertEqual(complaint.lot_id, self.released_lot)
        self.assertEqual(complaint.allowed_product_ids._origin, self.tablet)
        self.assertEqual(complaint.allowed_lot_ids._origin, self.released_lot)

    def test_fully_returned_delivery_excluded_from_complaint_domain(self):
        """Outgoing deliveries that are 100% returned are excluded from complaint picking_id."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        domain = [('picking_type_id.code', '=', 'outgoing'), ('state', '=', 'done'),
                  ('pharma_fully_returned', '=', False)]
        self.assertFalse(delivery.pharma_fully_returned)
        self.assertIn(delivery, self.env['stock.picking'].search(domain))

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

        delivery.invalidate_recordset(['pharma_fully_returned'])
        self.assertTrue(delivery.pharma_fully_returned)
        self.assertNotIn(delivery, self.env['stock.picking'].search(domain))

    def test_complaint_validations(self):
        """Future received_date and mismatched delivery/product/lot raise ValidationError."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        other_partner = self.env['res.partner'].create({'name': 'Other Pharmacy'})
        with self.assertRaises(ValidationError):
            self.env['pharma.complaint'].create({
                'partner_id': self.customer.id,
                'product_id': self.tablet.id,
                'lot_id': self.released_lot.id,
                'picking_id': delivery.id,
                'received_date': date.today() + timedelta(days=2),
                'description': 'Future date test',
            })
        with self.assertRaises(ValidationError):
            self.env['pharma.complaint'].create({
                'partner_id': other_partner.id,
                'product_id': self.tablet.id,
                'lot_id': self.released_lot.id,
                'picking_id': delivery.id,
                'description': 'Wrong partner test',
            })
        with self.assertRaises(ValidationError):
            self.env['pharma.complaint'].create({
                'partner_id': self.customer.id,
                'product_id': self.tablet.id,
                'picking_id': delivery.id,
                'lot_id': self.near_expiry_lot.id,
                'description': 'Wrong lot for delivery test',
            })

