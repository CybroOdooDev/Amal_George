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
from datetime import date
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class StockPicking(models.Model):
    """Extends stock.picking with delivery confirmation and native return QA controls."""
    _inherit = 'stock.picking'

    delivery_confirmation_ids = fields.One2many(
        comodel_name='pharma.delivery.confirmation',
        inverse_name='picking_id',
        string='Delivery Confirmations',
        help='Delivery proof records linked to this transfer.',
    )
    delivery_confirmation_count = fields.Integer(
        string='Confirmation Count',
        compute='_compute_delivery_confirmation_count',
        help='Total number of delivery confirmations recorded for this transfer.',
    )
    pharma_qa_decision = fields.Selection(
        selection=[
            ('pending', 'Pending QA'),
            ('restock', 'Restocked (Saleable)'),
            ('destroy', 'Destroyed'),
        ],
        string='Pharma QA Disposition',
        default='pending',
        readonly=True,
        index=True,
        tracking=True,
        copy=False,
        help='QA disposition decision for returned pharmaceutical stock.',
    )
    pharma_qa_user_id = fields.Many2one(
        comodel_name='res.users',
        string='QA Decision By',
        readonly=True,
        tracking=True,
        copy=False,
        ondelete='set null',
        help='QA officer who approved restocking or destruction of this return.',
    )
    pharma_qa_decision_date = fields.Datetime(
        string='QA Decision Date',
        readonly=True,
        tracking=True,
        copy=False,
        help='Timestamp when QA recorded the return disposition.',
    )
    pharma_temperature_history_attachment = fields.Binary(
        string='Cold-Chain Logger File',
        attachment=True,
        copy=False,
        help='Temperature history data logger export file for returned cold-chain goods.',
    )
    pharma_temperature_history_filename = fields.Char(
        string='Logger Filename',
        copy=False,
        help='Filename of the uploaded cold-chain logger data.',
    )
    pharma_return_type = fields.Selection(
        selection=[
            ('damaged', 'Damaged in Transit'),
            ('rejected', 'Customer Rejected'),
            ('near_expiry', 'Near Expiry / Expired'),
            ('recall', 'Product Recall'),
            ('complaint', 'Quality Complaint'),
            ('other', 'Other'),
        ],
        string='Return Type',
        index=True,
        tracking=True,
        copy=False,
        help='Primary pharmaceutical category explaining why goods were returned.',
    )
    pharma_return_reason = fields.Text(
        string='Return Reason',
        tracking=True,
        copy=False,
        help='Detailed customer or transit reason for returning the product.',
    )
    pharma_deviation_id = fields.Many2one(
        comodel_name='pharma.deviation',
        string='Linked Deviation',
        readonly=True,
        copy=False,
        ondelete='set null',
        tracking=True,
        help='Quality deviation automatically opened when this return was validated.',
    )

    @api.depends('delivery_confirmation_ids')
    def _compute_delivery_confirmation_count(self):
        """Count linked delivery confirmations."""
        for picking in self:
            picking.delivery_confirmation_count = len(picking.delivery_confirmation_ids)

    def action_view_delivery_confirmations(self):
        """Open or create delivery confirmation for this picking."""
        self.ensure_one()
        action = {
            'name': self.env._('Delivery Confirmations'),
            'type': 'ir.actions.act_window',
            'res_model': 'pharma.delivery.confirmation',
            'view_mode': 'list,form',
            'domain': [('picking_id', '=', self.id)],
            'context': {
                'default_picking_id': self.id,
                'default_partner_id': self.partner_id.id,
            },
        }
        if len(self.delivery_confirmation_ids) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': self.delivery_confirmation_ids.id,
            })
        elif len(self.delivery_confirmation_ids) == 0:
            action.update({
                'view_mode': 'form',
                'views': [(False, 'form')],
            })
        return action

    def _get_returns_quarantine_location(self):
        """Return or auto-create the designated Returns Quarantine stock location."""
        self.ensure_one()
        loc = self.company_id.pharma_returns_quarantine_location_id
        if not loc:
            loc = self.env['stock.location'].sudo().search([
                ('company_id', 'in', [self.company_id.id, False]),
                ('usage', '=', 'internal'),
                ('name', 'ilike', 'Quarantine'),
            ], limit=1)
        if not loc:
            warehouse = self.picking_type_id.warehouse_id or self.env['stock.warehouse'].sudo().search(
                [('company_id', '=', self.company_id.id)], limit=1
            )
            loc = self.env['stock.location'].sudo().create({
                'name': 'Returns Quarantine',
                'usage': 'internal',
                'location_id': warehouse.view_location_id.id if warehouse else False,
                'company_id': self.company_id.id,
            })
            self.company_id.sudo().pharma_returns_quarantine_location_id = loc
        return loc

    def _get_saleable_stock_location(self):
        """Return the standard saleable warehouse stock location."""
        self.ensure_one()
        return self.env['stock.location'].search([
            ('company_id', '=', self.company_id.id),
            ('usage', '=', 'internal'),
            ('name', 'ilike', 'Stock'),
        ], limit=1)

    def _prepare_return_picking_default_values(self):
        """Route native outgoing returns to the Returns Quarantine location when configured."""
        vals = super()._prepare_return_picking_default_values()
        if self.picking_type_id.code == 'outgoing':
            quarantine_loc = self._get_returns_quarantine_location()
            if quarantine_loc:
                vals['location_dest_id'] = quarantine_loc.id
        return vals

    def _check_pharma_qa_role(self, error_msg):
        """Ensure the current user belongs to the QA role."""
        if not (self.env.user.has_group('pharmaceutical_base.group_pharma_role_qa') or self.env.su):
            raise AccessError(error_msg)

    def _check_cold_chain_temperature_history(self):
        """Verify temperature logger attachment for cold-chain returned products."""
        self.ensure_one()
        for move in self.move_ids:
            is_cold = (
                getattr(move.product_id, 'storage_category_id', False)
                or 'cold' in (move.product_id.name or '').lower()
            )
            if is_cold and not self.pharma_temperature_history_attachment:
                raise ValidationError(self.env._(
                    "Cold-Chain Compliance: Product '%s' requires temperature logger "
                    "history to be attached before QA decision.",
                    move.product_id.display_name,
                ))

    def action_pharma_qa_restock(self):
        """QA Decision: Restock returned goods from Quarantine to Saleable Stock."""
        self.ensure_one()
        self._check_pharma_qa_role(
            self.env._("Only QA can authorize restocking of returned pharmaceutical goods.")
        )
        if not self.return_id or self.state != 'done':
            raise UserError(self.env._("QA restock applies only to completed return transfers."))
        self._check_cold_chain_temperature_history()

        threshold_days = self.company_id.pharma_near_expiry_return_days or 90
        today = date.today()
        for sml in self.move_line_ids:
            lot = sml.lot_id.sudo() if sml.lot_id else False
            if lot and lot.expiry_date:
                remaining_days = (lot.expiry_date - today).days
                if remaining_days < threshold_days:
                    raise ValidationError(self.env._(
                        "QA Quality Gate: Batch %s has only %d days remaining before expiry "
                        "(below threshold of %d days). Restocking rejected — product must "
                        "be destroyed.",
                        lot.name, remaining_days, threshold_days,
                    ))

        quarantine_loc = self.location_dest_id
        saleable_loc = self._get_saleable_stock_location()
        if quarantine_loc and saleable_loc and quarantine_loc != saleable_loc:
            picking_type = (
                self.env['stock.picking.type'].search([
                    ('code', '=', 'internal'),
                    ('company_id', '=', self.company_id.id),
                ], limit=1)
                or self.env['stock.picking.type'].search([('code', '=', 'internal')], limit=1)
                or self.env['stock.picking.type'].search(
                    [('company_id', '=', self.company_id.id)], limit=1
                )
                or self.env['stock.picking.type'].search([], limit=1)
            )
            move_vals = []
            for move in self.move_ids.filtered(lambda m: m.quantity > 0):
                move_vals.append((0, 0, {
                    'product_id': move.product_id.id,
                    'product_uom_qty': move.quantity,
                    'uom_id': move.product_id.uom_id.id,
                    'location_id': quarantine_loc.id,
                    'location_dest_id': saleable_loc.id,
                    'company_id': self.company_id.id,
                }))
            if move_vals:
                transfer = self.env['stock.picking'].sudo().create({
                    'picking_type_id': picking_type.id,
                    'location_id': quarantine_loc.id,
                    'location_dest_id': saleable_loc.id,
                    'company_id': self.company_id.id,
                    'origin': self.env._("QA Restock: %s", self.name),
                    'move_ids': move_vals,
                })
                transfer.sudo().action_confirm()
                for m in transfer.move_ids:
                    src_sml = self.move_line_ids.filtered(
                        lambda l: l.product_id == m.product_id
                    )[:1]
                    m.move_line_ids.unlink()
                    self.env['stock.move.line'].sudo().create({
                        'move_id': m.id,
                        'picking_id': transfer.id,
                        'product_id': m.product_id.id,
                        'uom_id': m.product_id.uom_id.id,
                        'lot_id': src_sml.lot_id.id if src_sml and src_sml.lot_id else False,
                        'quantity': m.product_uom_qty,
                        'picked': True,
                        'location_id': quarantine_loc.id,
                        'location_dest_id': saleable_loc.id,
                        'company_id': self.company_id.id,
                    })
                    m.picked = True
                transfer.sudo()._action_done()

        self.write({
            'pharma_qa_decision': 'restock',
            'pharma_qa_user_id': self.env.user.id,
            'pharma_qa_decision_date': fields.Datetime.now(),
        })
        self.message_post(body=self.env._(
            "QA Decision: Returned stock restocked to saleable inventory by %s.",
            self.env.user.name,
        ))

    def action_view_pharma_deviation(self):
        """Open the quality deviation linked to this return picking."""
        self.ensure_one()
        if not self.pharma_deviation_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Quality Deviation'),
            'res_model': 'pharma.deviation',
            'res_id': self.pharma_deviation_id.id,
            'view_mode': 'form',
        }

    def _create_return_deviation(self):
        """Create and link a Quality Deviation for a validated return picking."""
        classification_map = {
            'recall': 'critical',
            'damaged': 'major',
            'complaint': 'major',
            'near_expiry': 'major',
            'rejected': 'minor',
            'other': 'minor',
        }
        type_labels = dict(self._fields['pharma_return_type'].selection)
        for picking in self:
            if not picking.return_id or picking.state != 'done' or picking.pharma_deviation_id:
                continue
            lot = picking.move_line_ids.mapped('lot_id')[:1]
            type_label = type_labels.get(picking.pharma_return_type, picking.pharma_return_type)
            deviation = self.env['pharma.deviation'].sudo().create({
                'stage': 'sales_return',
                'classification': classification_map.get(picking.pharma_return_type, 'minor'),
                'lot_id': lot.id if lot else False,
                'description': self.env._(
                    "Sales Return %s (%s): %s",
                    picking.name,
                    type_label or 'Return',
                    picking.pharma_return_reason or '',
                ),
            })
            picking.pharma_deviation_id = deviation
            picking.message_post(body=self.env._(
                "Quality Deviation %s automatically opened for validated return.",
                deviation.name,
            ))

    def button_validate(self):
        """Require return type/reason via wizard and log a deviation upon validation."""
        missing_reason_pickings = self.filtered(
            lambda p: p.return_id
            and (
                not p.pharma_return_type
                or not (p.pharma_return_reason and p.pharma_return_reason.strip())
            )
        )
        if missing_reason_pickings:
            first = missing_reason_pickings[0]
            return {
                'name': self.env._('Return Reason Required'),
                'type': 'ir.actions.act_window',
                'res_model': 'pharma.return.reason.wizard',
                'view_mode': 'form',
                'target': 'new',
                'context': {
                    'default_picking_ids': missing_reason_pickings.ids,
                    'default_pharma_return_type': first.pharma_return_type or False,
                    'default_pharma_return_reason': first.pharma_return_reason or False,
                },
            }
        res = super().button_validate()
        self.filtered(
            lambda p: p.return_id and p.state == 'done' and not p.pharma_deviation_id
        )._create_return_deviation()
        return res

