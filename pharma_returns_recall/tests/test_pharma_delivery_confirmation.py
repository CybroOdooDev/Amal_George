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
from odoo.tests import tagged
from .common import PharmaReturnsRecallCommon


@tagged('post_install', '-at_install')
class TestPharmaDeliveryConfirmation(PharmaReturnsRecallCommon):
    """Tests for pharma.delivery.confirmation workflow and return drafting."""

    def test_confirm_creates_return_picking_for_rejected_qty(self):
        """Confirming delivery with rejected qty auto-creates a return transfer."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=50.0)
        confirmation = self.env['pharma.delivery.confirmation'].create({
            'picking_id': delivery.id,
            'receiver_name': 'Nurse Sarah Connor',
            'line_ids': [(0, 0, {
                'product_id': self.tablet.id,
                'lot_id': self.released_lot.id,
                'shipped_qty': 50.0,
                'accepted_qty': 40.0,
                'rejected_qty': 10.0,
                'damaged_qty': 0.0,
                'reason': 'Damaged seal',
            })],
        })
        confirmation.action_confirm()
        self.assertEqual(confirmation.state, 'confirmed')
        self.assertTrue(confirmation.return_picking_id)
        self.assertEqual(confirmation.return_picking_id.return_id, delivery)
        self.assertEqual(confirmation.return_picking_id.pharma_return_type, 'rejected')
        self.assertIn('Damaged seal', confirmation.return_picking_id.pharma_return_reason)

    def test_cancel_confirmation(self):
        """Draft delivery confirmation can be cancelled."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=20.0)
        confirmation = self.env['pharma.delivery.confirmation'].create({
            'picking_id': delivery.id,
            'receiver_name': 'John Doe',
        })
        confirmation.action_cancel()
        self.assertEqual(confirmation.state, 'cancelled')

