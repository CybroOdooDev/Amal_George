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


class PharmaRecallCustomer(models.Model):
    """Customer recipient line in a product recall for notification and reconciliation."""
    _name = 'pharma.recall.customer'
    _description = 'Pharma Recalled Customer Record'

    recall_id = fields.Many2one(
        comodel_name='pharma.recall',
        string='Recall',
        required=True,
        index=True,
        ondelete='cascade',
        help='Parent product recall record.',
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Customer / Facility',
        required=True,
        index=True,
        ondelete='restrict',
        help='Customer, hospital, or pharmacy receiving the recalled goods.',
    )
    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Batch / Lot',
        index=True,
        ondelete='restrict',
        help='Specific batch delivered to this customer.',
    )
    delivered_qty = fields.Float(
        string='Net In Market Qty',
        digits='Product Unit of Measure',
        required=True,
        readonly=True,
        default=0.0,
        help='Net unreconciled quantity of the batch currently in market with this customer.',
    )
    gross_delivered_qty = fields.Float(
        string='Gross Shipped Qty',
        digits='Product Unit of Measure',
        readonly=True,
        default=0.0,
        help='Total historical quantity of this batch shipped and delivered to this customer.',
    )
    previously_recovered_qty = fields.Float(
        string='Previously Reconciled',
        digits='Product Unit of Measure',
        readonly=True,
        default=0.0,
        help=(
            'Quantity of this batch already recovered or justified in prior '
            'completed recalls or returns.'
        ),
    )
    notified_date = fields.Datetime(
        string='Notified On',
        readonly=True,
        help='Timestamp when the recall communication was dispatched to this customer.',
    )
    acknowledgement_status = fields.Selection(
        selection=[
            ('pending', 'Pending Response'),
            ('acknowledged', 'Acknowledged'),
            ('disputed', 'Disputed / No Stock'),
            ('already_reconciled', 'Already Reconciled in Prior Recall'),
        ],
        string='Customer Acknowledgement',
        default='pending',
        required=True,
        index=True,
        help='Customer response status to the recall notification.',
    )
    acknowledgement_date = fields.Datetime(
        string='Acknowledged On',
        readonly=True,
        help='Timestamp when the customer confirmed receipt of the recall notice.',
    )
    recovered_qty = fields.Float(
        string='Recovered Quantity',
        digits='Product Unit of Measure',
        default=0.0,
        help='Quantity of stock successfully retrieved or returned by this customer.',
    )
    unaccounted_qty = fields.Float(
        string='Unaccounted Quantity',
        digits='Product Unit of Measure',
        compute='_compute_unaccounted_qty',
        store=True,
        help='Remaining delivered quantity not physically recovered (delivered minus recovered).',
    )
    unaccounted_explanation = fields.Text(
        string='Unaccounted Justification',
        help=(
            'Mandatory written explanation for any quantity not physically retrieved '
            '(e.g. dispensed to patients, destroyed at pharmacy).'
        ),
    )

    @api.depends('delivered_qty', 'recovered_qty')
    def _compute_unaccounted_qty(self):
        """Compute the discrepancy between delivered and recovered stock."""
        for rec in self:
            rec.unaccounted_qty = max(0.0, (rec.delivered_qty or 0.0) - (rec.recovered_qty or 0.0))

    def action_mark_acknowledged(self):
        """Mark customer response as acknowledged."""
        for rec in self:
            rec.acknowledgement_status = 'acknowledged'
            rec.acknowledgement_date = fields.Datetime.now()

