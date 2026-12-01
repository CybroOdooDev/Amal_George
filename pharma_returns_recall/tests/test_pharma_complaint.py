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

    def test_investigate_and_raise_deviation(self):
        """Reviewing complaint and raising deviation links a complaint deviation."""
        complaint = self.env['pharma.complaint'].create({
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'description': 'Broken tablets in bottle',
            'classification': 'major',
        })
        complaint.action_investigate()
        self.assertEqual(complaint.state, 'in_review')
        complaint.action_raise_deviation()
        self.assertTrue(complaint.deviation_id)
        self.assertEqual(complaint.deviation_id.stage, 'customer_complaint')
        with self.assertRaises(UserError):
            complaint.action_raise_deviation()

    def test_complaint_closure_gate(self):
        """Closure requires reply text and either closed deviation or justification."""
        complaint = self.env['pharma.complaint'].create({
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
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

    def test_mail_alias_message_new(self):
        """Incoming alias email creates draft complaint and matches sender."""
        complaint = self.env['pharma.complaint'].message_new({
            'subject': 'Damaged blister pack',
            'body': '<p>Please inspect batch.</p>',
            'email_from': self.customer.email,
        })
        self.assertEqual(complaint.state, 'new')
        self.assertEqual(complaint.source, 'email')
        self.assertEqual(complaint.partner_id, self.customer)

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

    def test_complaint_validations(self):
        """Future received_date and mismatched delivery/product/lot raise ValidationError."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        other_partner = self.env['res.partner'].create({'name': 'Other Pharmacy'})
        with self.assertRaises(ValidationError):
            self.env['pharma.complaint'].create({
                'partner_id': self.customer.id,
                'picking_id': delivery.id,
                'received_date': date.today() + timedelta(days=2),
                'description': 'Future date test',
            })
        with self.assertRaises(ValidationError):
            self.env['pharma.complaint'].create({
                'partner_id': other_partner.id,
                'picking_id': delivery.id,
                'description': 'Wrong partner test',
            })
        with self.assertRaises(ValidationError):
            self.env['pharma.complaint'].create({
                'partner_id': self.customer.id,
                'picking_id': delivery.id,
                'lot_id': self.near_expiry_lot.id,
                'description': 'Wrong lot for delivery test',
            })

    def test_complaint_deviation_release_moves_to_storage_class_location(self):
        """Closing a customer_complaint deviation as Release moves held stock to storage class."""
        ambient_cat = self.env['stock.storage.category'].create({'name': 'Ambient Complaint Test'})
        ambient_loc = self.env['stock.location'].create({
            'name': 'Ambient',
            'usage': 'internal',
            'location_id': self.stock_location.id,
            'storage_category_id': ambient_cat.id,
            'company_id': self.env.company.id,
        })
        hold_loc = self.env['stock.location'].create({
            'name': 'Complaint Hold',
            'usage': 'internal',
            'company_id': self.env.company.id,
        })
        self.tablet.storage_category_id = ambient_cat.id
        self.env['stock.quant']._update_available_quantity(
            self.tablet, hold_loc, 8.0, lot_id=self.released_lot
        )
        self.released_lot.sudo().write({'lot_status': 'on_hold'})

        complaint = self.env['pharma.complaint'].create({
            'partner_id': self.customer.id,
            'product_id': self.tablet.id,
            'lot_id': self.released_lot.id,
            'classification': 'major',
            'description': 'Complaint release storage test',
        })
        complaint.action_investigate()
        complaint.action_raise_deviation()
        deviation = complaint.deviation_id
        deviation.with_user(self.qa_user).action_investigate()
        for capa in deviation.capa_ids:
            capa.with_user(self.qa_user).write({'status': 'closed'})
        deviation.with_user(self.qa_user).write({'disposition': 'release'})
        deviation.with_user(self.qa_user).action_close()

        self.assertEqual(self.released_lot.lot_status, 'released')
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(
                self.tablet, hold_loc, lot_id=self.released_lot
            ),
            0.0,
        )
        self.assertEqual(
            self.env['stock.quant']._get_available_quantity(
                self.tablet, ambient_loc, lot_id=self.released_lot
            ),
            8.0,
        )

