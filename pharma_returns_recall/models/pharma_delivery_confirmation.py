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
from odoo.exceptions import UserError
from odoo.fields import Command


class PharmaDeliveryConfirmation(models.Model):
    """Customer delivery confirmation and proof-of-delivery (PoD) verification."""
    _name = 'pharma.delivery.confirmation'
    _description = 'Pharma Delivery Confirmation'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'pharma.workflow.mixin']
    _order = 'delivery_date desc, id desc'

    name = fields.Char(
        string='Confirmation Reference',
        default='New',
        copy=False,
        readonly=True,
        index=True,
        tracking=True,
        help='Unique sequence identifier for the delivery confirmation.',
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Delivery Order',
        required=True,
        index=True,
        ondelete='restrict',
        domain="[('picking_type_id.code', '=', 'outgoing'), ('state', '=', 'done')]",
        tracking=True,
        help='Outgoing transfer / delivery order being confirmed.',
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        related='picking_id.partner_id',
        string='Customer',
        store=True,
        readonly=True,
        index=True,
        help='Customer receiving the delivery.',
    )
    stage2_shipment_ref = fields.Char(
        string='Shipment Reference (Stage 2 Hook)',
        help='Overridable reference link for Stage 2 shipment model integration.',
    )
    delivery_date = fields.Datetime(
        string='Actual Delivery Date & Time',
        default=fields.Datetime.now,
        required=True,
        tracking=True,
        help='Timestamp when the shipment was physically handed over to the customer.',
    )
    receiver_name = fields.Char(
        string='Receiver Name',
        required=True,
        tracking=True,
        help='Name of the authorized hospital / pharmacy receiving agent.',
    )
    receiver_signature = fields.Binary(
        string='Proof of Delivery (Signature)',
        attachment=True,
        help='Customer receiver digital signature verifying receipt of goods.',
    )
    attachment_ids = fields.Many2many(
        comodel_name='ir.attachment',
        string='Proof of Delivery Documents',
        help='Scanned physical delivery notes, gate passes, or receipts.',
    )
    temperature_checked = fields.Boolean(
        string='Temperature Checked at Receipt',
        tracking=True,
        help='Flag indicating whether cold chain integrity was confirmed upon delivery.',
    )
    temperature_logger_file = fields.Binary(
        string='Logger Data File',
        attachment=True,
        help='Data logger extraction file uploaded during delivery receipt.',
    )
    temperature_logger_filename = fields.Char(
        string='Logger Filename',
        help='Name of the attached temperature logger data file.',
    )
    temperature_result = fields.Selection(
        selection=[
            ('pass', 'Pass'),
            ('fail', 'Fail'),
            ('not_applicable', 'Not Applicable'),
        ],
        string='Temperature Assessment',
        default='not_applicable',
        tracking=True,
        help='Outcome of the cold chain receipt inspection.',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
        index=True,
        tracking=True,
        help='Processing status of the delivery confirmation.',
    )
    line_ids = fields.One2many(
        comodel_name='pharma.delivery.confirmation.line',
        inverse_name='confirmation_id',
        string='Delivered Items',
        copy=True,
        help='Individual products and batches included in this delivery.',
    )
    return_picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Auto-Created Return Transfer',
        readonly=True,
        copy=False,
        ondelete='set null',
        help='Native return transfer automatically generated for rejected or damaged quantities.',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
        help='Company responsible for this delivery confirmation.',
    )

    @api.model
    def default_get(self, fields_list):
        """Pre-populate delivered line items when created from a delivery order."""
        res = super().default_get(fields_list)
        picking_id = res.get('picking_id') or self.env.context.get('default_picking_id')
        if picking_id and 'line_ids' in fields_list and not res.get('line_ids'):
            picking = self.env['stock.picking'].browse(picking_id)
            lines = self._prepare_lines_from_picking(picking)
            if lines:
                res['line_ids'] = lines
        return res

    @api.model_create_multi
    def create(self, vals_list):
        """Assign sequential delivery confirmation reference number."""
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('pharma.delivery.confirmation') or 'New'
                )
        return super().create(vals_list)

    @api.model
    def _prepare_lines_from_picking(self, picking):
        """Generate confirmation line item tuples from a picking's moves and move lines."""
        lines = []
        for move in picking.move_ids:
            if move.move_line_ids:
                for sml in move.move_line_ids:
                    qty = sml.quantity or move.product_uom_qty
                    lines.append((0, 0, {
                        'product_id': sml.product_id.id,
                        'lot_id': sml.lot_id.id if sml.lot_id else False,
                        'shipped_qty': qty,
                        'accepted_qty': qty,
                        'rejected_qty': 0.0,
                        'damaged_qty': 0.0,
                    }))
            else:
                qty = move.quantity or move.product_uom_qty
                lines.append((0, 0, {
                    'product_id': move.product_id.id,
                    'lot_id': False,
                    'shipped_qty': qty,
                    'accepted_qty': qty,
                    'rejected_qty': 0.0,
                    'damaged_qty': 0.0,
                }))
        return lines

    @api.onchange('picking_id')
    def _onchange_picking_id(self):
        """Populate line items from the delivery order move lines, replacing previous items."""
        if not self.picking_id:
            self.line_ids = [Command.clear()]
            return
        lines = self._prepare_lines_from_picking(self.picking_id)
        self.line_ids = [Command.clear()] + lines

    def _check_temperature_reading(self):
        """Overridable Stage 3 hook for temperature reading validation."""
        self.ensure_one()
        if self.temperature_checked and self.temperature_result == 'fail':
            self.message_post(body=self.env._(
                "WARNING: Cold chain temperature check failed upon customer receipt."
            ))

    def _set_stage2_shipment_delivered(self):
        """Overridable Stage 2 hook to set shipment status to Delivered."""
        self.ensure_one()
        # Stage 2 bridge placeholder

    def action_confirm(self):
        """Confirm delivery and auto-create sales return if items were rejected or damaged."""
        self.ensure_one()
        if not self.line_ids:
            raise UserError(self.env._("Confirmation must contain at least one line item."))

        for line in self.line_ids:
            line._validate_quantities_sum()

        self._check_temperature_reading()
        self._set_stage2_shipment_delivered()

        # Check for rejected or damaged quantities across lines
        defect_by_product = {}
        for line in self.line_ids:
            total_defect = line.rejected_qty + line.damaged_qty
            if total_defect > 0:
                lot_id = line.lot_id.id if line.lot_id else False
                defect_by_product.setdefault(line.product_id.id, []).append((lot_id, total_defect))

        if defect_by_product:
            return_picking = self.picking_id.sudo()._create_return()
            for move in return_picking.move_ids:
                if move.product_id.id in defect_by_product:
                    entries = defect_by_product[move.product_id.id]
                    move.product_uom_qty = sum(qty for _, qty in entries)
                else:
                    move.unlink()
            return_picking.sudo().action_confirm()
            for move in return_picking.move_ids:
                entries = defect_by_product.get(move.product_id.id, [])
                if entries:
                    move.move_line_ids.sudo().unlink()
                    for lot_id, qty in entries:
                        self.env['stock.move.line'].sudo().create({
                            'move_id': move.id,
                            'picking_id': return_picking.id,
                            'product_id': move.product_id.id,
                            'uom_id': move.uom_id.id or move.product_id.uom_id.id,
                            'lot_id': lot_id,
                            'quantity': qty,
                            'picked': True,
                            'location_id': move.location_id.id,
                            'location_dest_id': move.location_dest_id.id,
                            'company_id': return_picking.company_id.id,
                        })
                    move.picked = True
            defect_lines = self.line_ids.filtered(
                lambda l: (l.rejected_qty + l.damaged_qty) > 0
            )
            has_rejected = any(l.rejected_qty > 0 for l in defect_lines)
            reasons = [l.reason for l in defect_lines if l.reason]
            return_picking.sudo().write({
                'pharma_return_type': 'rejected' if has_rejected else 'damaged',
                'pharma_return_reason': '; '.join(reasons) if reasons else False,
            })
            self.return_picking_id = return_picking
            self.message_post(body=self.env._(
                "Delivery confirmed with rejected/damaged goods. Auto-created Return Transfer %s.",
                return_picking.name
            ))

        self.state = 'confirmed'
        self.message_post(body=self.env._("Delivery confirmed by %s.", self.receiver_name))

    def action_cancel(self):
        """Cancel delivery confirmation."""
        for rec in self:
            rec.state = 'cancelled'

    def action_view_picking(self):
        """Open the delivery order picking."""
        self.ensure_one()
        if not self.picking_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Delivery Order'),
            'res_model': 'stock.picking',
            'res_id': self.picking_id.id,
            'view_mode': 'form',
        }

    def action_view_return_picking(self):
        """Open the auto-generated native return transfer."""
        self.ensure_one()
        if not self.return_picking_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Return Transfer'),
            'res_model': 'stock.picking',
            'res_id': self.return_picking_id.id,
            'view_mode': 'form',
        }

