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
class TestPharmaDeliveryConfirmationLine(PharmaReturnsRecallCommon):
    """Tests for pharma.delivery.confirmation.line quantity validation."""

    def test_quantity_discrepancy_raises_validation_error(self):
        """Line validation blocks confirmation when quantities do not sum to shipped."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=20.0)
        confirmation = self.env['pharma.delivery.confirmation'].create({
            'picking_id': delivery.id,
            'receiver_name': 'Pharmacist Alice',
            'line_ids': [(0, 0, {
                'product_id': self.tablet.id,
                'lot_id': self.released_lot.id,
                'shipped_qty': 20.0,
                'accepted_qty': 10.0,
                'rejected_qty': 5.0,
                'damaged_qty': 0.0,
            })],
        })
        with self.assertRaises(ValidationError):
            confirmation.action_confirm()

