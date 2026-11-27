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

