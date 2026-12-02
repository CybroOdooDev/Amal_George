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
from odoo import fields, models


class PharmaDeviation(models.Model):
    """Extends pharma.deviation with Customer Complaint and Recall stages."""
    _inherit = 'pharma.deviation'

    stage = fields.Selection(
        selection_add=[
            ('customer_complaint', 'Customer Complaint'),
            ('recall', 'Recall'),
            ('sales_return', 'Sales Return'),
        ],
        ondelete={
            'customer_complaint': 'cascade',
            'recall': 'cascade',
            'sales_return': 'cascade',
        },
        help='Investigation and resolution lifecycle stage of the deviation.',
    )

    def _resolve_storage_class_destination(self, lot, company):
        """Return the storage-class location for the lot's product, or warehouse stock."""
        warehouse = self.env['stock.warehouse'].sudo().search(
            [('company_id', '=', company.id)], limit=1
        )
        stock_loc = (
            warehouse.lot_stock_id
            if warehouse and warehouse.lot_stock_id
            else self.env['stock.location'].sudo().search([
                ('company_id', 'in', [company.id, False]),
                ('usage', '=', 'internal'),
                ('name', 'ilike', 'Stock'),
            ], limit=1)
        )
        required_cat = lot.product_id.storage_category_id
        if required_cat:
            if stock_loc:
                putaway = stock_loc._get_putaway_strategy(lot.product_id)
                if putaway and putaway.storage_category_id == required_cat:
                    return putaway
            cat_loc = self.env['stock.location'].sudo().search([
                ('usage', '=', 'internal'),
                ('storage_category_id', '=', required_cat.id),
                ('company_id', 'in', [company.id, False]),
            ], limit=1, order='complete_name')
            if cat_loc:
                return cat_loc
        return stock_loc

    def _resolve_disposal_destination(self, company):
        """Return the warehouse Disposal location, or fall back to Rejected location."""
        warehouse = self.env['stock.warehouse'].sudo().search(
            [('company_id', '=', company.id)], limit=1
        )
        if warehouse and 'dispose_location_id' in warehouse._fields:
            return warehouse.dispose_location_id or warehouse.sudo()._get_or_create_dispose_location()
        domain = [
            ('usage', '=', 'internal'),
            ('name', 'ilike', 'dispos'),
            ('company_id', 'in', [company.id, False]),
        ]
        if warehouse:
            dispose_loc = self.env['stock.location'].sudo().search(
                domain + [('warehouse_id', '=', warehouse.id)], limit=1
            )
            if dispose_loc:
                return dispose_loc
        dispose_loc = self.env['stock.location'].sudo().search(domain, limit=1)
        return dispose_loc or company.pharma_rejected_location_id

    def _pharma_dispose_rejected_lot(self):
        """Move rejected post-dispatch deviation lots to the Disposal location."""
        self.ensure_one()
        if self.stage not in ('sales_return', 'recall', 'customer_complaint'):
            return super()._pharma_dispose_rejected_lot()
        lots = self.lot_id | self.oos_investigation_id.lot_id
        if self.stage == 'sales_return':
            return_pickings = self.env['stock.picking'].sudo().search([
                ('pharma_deviation_id', '=', self.id),
                ('return_id', '!=', False),
                ('picking_type_id.code', '=', 'incoming'),
                ('state', '=', 'done'),
            ])
            lots |= return_pickings.mapped('move_line_ids.lot_id')
        for lot in lots:
            lot.sudo().action_reject_lot()
            company = lot.company_id or self.env.company
            dest = self._resolve_disposal_destination(company)
            if not dest:
                self.message_post(body=self.env._(
                    'Deviation closed as Rejected, but no Disposal or Rejected Location '
                    'is configured, so lot %s was not segregated.',
                    lot.name,
                ))
                continue
            picking = lot.sudo()._pharma_create_disposition_transfer(
                dest,
                origin=self.env._("Deviation Reject: %s", self.name),
            )
            if picking:
                self.message_post(body=self.env._(
                    "Lot %(lot)s moved to %(location)s via transfer %(picking)s.",
                    lot=lot.name,
                    location=dest.complete_name,
                    picking=picking.name,
                ))

    def _pharma_release_lot_to_storage_location(self, lot, deviation):
        """Restore lot status and move stock to its product's storage-class location."""
        if not lot:
            return False
        if lot.lot_status in ('recalled', 'on_hold', 'quarantine'):
            lot.sudo().write({'lot_status': 'released'})
        company = lot.company_id or self.env.company
        dest = self._resolve_storage_class_destination(lot, company)
        if not dest:
            return False
        picking = lot.sudo()._pharma_create_disposition_transfer(
            dest,
            origin=self.env._("Deviation Release: %s", deviation.name),
            keep_inside=True,
        )
        if picking:
            deviation.message_post(body=self.env._(
                "Lot %(lot)s moved to %(location)s via transfer %(picking)s.",
                lot=lot.name,
                location=dest.complete_name,
                picking=picking.name,
            ))
        return picking

    def action_close(self):
        """Move released products to their storage-class location and update return QA state."""
        res = super().action_close()
        for rec in self:
            if rec.stage not in ('sales_return', 'recall', 'customer_complaint'):
                continue
            return_pickings = self.env['stock.picking']
            if rec.stage == 'sales_return':
                return_pickings = self.env['stock.picking'].search([
                    ('pharma_deviation_id', '=', rec.id),
                    ('return_id', '!=', False),
                    ('picking_type_id.code', '=', 'incoming'),
                    ('state', '=', 'done'),
                    ('pharma_qa_decision', '=', 'pending'),
                ])
                for picking in return_pickings:
                    if rec.disposition in ('release', 'reject'):
                        decision = 'restock' if rec.disposition == 'release' else 'dispose'
                        label = 'Release' if rec.disposition == 'release' else 'Reject'
                        picking.sudo().write({
                            'pharma_qa_decision': decision,
                            'pharma_qa_user_id': self.env.user.id,
                            'pharma_qa_decision_date': fields.Datetime.now(),
                        })
                        picking.message_post(body=self.env._(
                            "QA Decision: Deviation %s closed as %s by %s.",
                            rec.name,
                            label,
                            self.env.user.name,
                        ))
            if rec.disposition == 'release':
                lots = rec.lot_id | return_pickings.mapped('move_line_ids.lot_id')
                for lot in lots:
                    rec._pharma_release_lot_to_storage_location(lot, rec)
            if rec.stage == 'recall':
                recalls = self.env['pharma.recall'].sudo().search([
                    '|',
                    ('deviation_id', '=', rec.id),
                    ('deviation_ids', 'in', rec.id),
                ])
                for recall in recalls:
                    if recall.state == 'under_deviation':
                        linked_devs = recall.deviation_ids | recall.deviation_id
                        if all(d.status == 'closed' for d in linked_devs):
                            recall.write({
                                'state': 'completed',
                                'qa_closed_by': self.env.user.id,
                                'qa_closed_on': fields.Datetime.now(),
                            })
                            recall.message_post(body=self.env._(
                                "Deviation %s closed (%s). Recall completed and QA closed by %s.",
                                rec.name,
                                dict(rec._fields['disposition'].selection).get(
                                    rec.disposition, rec.disposition
                                ),
                                self.env.user.name,
                            ))
        return res

