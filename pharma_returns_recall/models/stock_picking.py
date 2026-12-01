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


class StockPicking(models.Model):
    """Extends stock.picking with native return QA controls."""
    _inherit = 'stock.picking'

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
            ('near_expiry', 'Near Expiry / Expired'),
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

    def _is_pharma_sales_return(self):
        """Return True if this picking is a customer (sales) return."""
        self.ensure_one()
        return bool(
            self.return_id
            and self.picking_type_id.code == 'incoming'
            and (
                self.return_id.picking_type_id.code == 'outgoing'
                or self.location_id.usage == 'customer'
            )
        )

    def _prepare_return_picking_default_values(self):
        """Route native outgoing returns to the Returns Quarantine location when configured."""
        vals = super()._prepare_return_picking_default_values()
        if self.picking_type_id.code == 'outgoing':
            quarantine_loc = self._get_returns_quarantine_location()
            if quarantine_loc:
                vals['location_dest_id'] = quarantine_loc.id
        return vals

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
            'damaged': 'major',
            'complaint': 'major',
            'near_expiry': 'major',
            'other': 'minor',
        }
        type_labels = dict(self._fields['pharma_return_type'].selection)
        for picking in self:
            if not picking._is_pharma_sales_return() or picking.state != 'done' or picking.pharma_deviation_id:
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
            lambda p: p._is_pharma_sales_return()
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
            lambda p: p._is_pharma_sales_return() and p.state == 'done' and not p.pharma_deviation_id
        )._create_return_deviation()
        return res

