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
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare


class PharmaDeliveryConfirmationLine(models.Model):
    """Line item for customer delivery confirmations."""
    _name = 'pharma.delivery.confirmation.line'
    _description = 'Pharma Delivery Confirmation Line'

    confirmation_id = fields.Many2one(
        comodel_name='pharma.delivery.confirmation',
        string='Delivery Confirmation',
        required=True,
        index=True,
        ondelete='cascade',
        help='Parent delivery confirmation record.',
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        string='Product',
        required=True,
        ondelete='restrict',
        help='Pharmaceutical product delivered.',
    )
    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Lot / Batch',
        ondelete='restrict',
        domain="[('product_id', '=', product_id)]",
        help='Specific batch or lot number of the delivered product.',
    )
    shipped_qty = fields.Float(
        string='Shipped Quantity',
        digits='Product Unit of Measure',
        required=True,
        default=0.0,
        help='Total quantity dispatched according to the delivery order.',
    )
    accepted_qty = fields.Float(
        string='Accepted Quantity',
        digits='Product Unit of Measure',
        default=0.0,
        help='Quantity accepted in good condition by the customer.',
    )
    rejected_qty = fields.Float(
        string='Rejected Quantity',
        digits='Product Unit of Measure',
        default=0.0,
        help='Quantity rejected by the customer upon delivery inspection.',
    )
    damaged_qty = fields.Float(
        string='Damaged Quantity',
        digits='Product Unit of Measure',
        default=0.0,
        help='Quantity found broken or compromised during transit.',
    )
    reason = fields.Char(
        string='Defect / Discrepancy Reason',
        help='Reason for rejection, breakage, or shortage.',
    )

    @api.constrains('shipped_qty', 'accepted_qty', 'rejected_qty', 'damaged_qty')
    def _check_quantities_sum(self):
        """Enforce: accepted + rejected + damaged == shipped quantity when confirmed."""
        for line in self:
            if line.confirmation_id.state == 'confirmed':
                line._validate_quantities_sum()

    def _validate_quantities_sum(self):
        """Validate that accepted + rejected + damaged equals shipped quantity."""
        self.ensure_one()
        total_accounted = self.accepted_qty + self.rejected_qty + self.damaged_qty
        if float_compare(total_accounted, self.shipped_qty, precision_digits=2) != 0:
            raise ValidationError(self.env._(
                "Quantity Discrepancy on line '%(product)s': Accepted (%(accepted).2f) + "
                "Rejected (%(rejected).2f) + Damaged (%(damaged).2f) must equal "
                "Shipped Quantity (%(shipped).2f).",
                product=self.product_id.display_name,
                accepted=self.accepted_qty,
                rejected=self.rejected_qty,
                damaged=self.damaged_qty,
                shipped=self.shipped_qty,
            ))

