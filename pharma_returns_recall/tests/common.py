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
from odoo.addons.pharma_traceability_coa.tests.common import PharmaTraceabilityCommon


class PharmaReturnsRecallCommon(PharmaTraceabilityCommon):
    """Base test class providing customers, pickings, and released lots."""

    @classmethod
    def setUpClass(cls):
        """Set up shared test fixtures and user permissions."""
        super().setUpClass()
        stock_user = cls.env.ref('stock.group_stock_user', raise_if_not_found=False)
        account_user = cls.env.ref('account.group_account_invoice', raise_if_not_found=False)
        groups_to_add = []
        if stock_user:
            groups_to_add.append((4, stock_user.id))
        if account_user:
            groups_to_add.append((4, account_user.id))
        if groups_to_add:
            cls.qa_user.write({'group_ids': groups_to_add})

        cls.customer = cls.env['res.partner'].create({
            'name': 'City General Hospital Pharmacy',
            'email': 'pharmacy@cityhospital.test',
        })
        cls.pv_user = cls.env['res.users'].create({
            'name': 'Dr. PV Safety Officer',
            'login': 'pv_officer_test',
            'email': 'pv@pharma.test',
        })
        cls.env.company.pharma_pv_user_id = cls.pv_user.id

        cls.released_lot = cls.env['stock.lot'].create({
            'name': 'LOT-REL-01',
            'product_id': cls.tablet.id,
            'lot_status': 'released',
            'expiry_date': date.today() + timedelta(days=365),
        })
        cls.near_expiry_lot = cls.env['stock.lot'].create({
            'name': 'LOT-NEAR-01',
            'product_id': cls.tablet.id,
            'lot_status': 'released',
            'expiry_date': date.today() + timedelta(days=30),
        })

        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1
        )
        cls.stock_location = cls.warehouse.lot_stock_id
        cls.customer_location = cls.env.ref('stock.stock_location_customers')
        cls.outgoing_type = cls.warehouse.out_type_id

    def create_outgoing_delivery(self, product, lot, qty=100.0, location=None):
        """Create and validate a done outgoing delivery picking for a lot
        (taken from ``location``, the warehouse stock by default)."""
        location = location or self.stock_location
        self.env['stock.quant']._update_available_quantity(
            product, location, qty, lot_id=lot
        )
        picking = self.env['stock.picking'].create({
            'partner_id': self.customer.id,
            'picking_type_id': self.outgoing_type.id,
            'location_id': location.id,
            'location_dest_id': self.customer_location.id,
            'move_ids': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': qty,
                'uom_id': product.uom_id.id,
                'location_id': location.id,
                'location_dest_id': self.customer_location.id,
            })],
        })
        picking.action_confirm()
        for move in picking.move_ids:
            move.move_line_ids.unlink()
            self.env['stock.move.line'].create({
                'move_id': move.id,
                'picking_id': picking.id,
                'product_id': product.id,
                'uom_id': product.uom_id.id,
                'lot_id': lot.id,
                'quantity': qty,
                'picked': True,
                'location_id': location.id,
                'location_dest_id': self.customer_location.id,
            })
            move.picked = True
        # Customer deliveries are validated by their shipment's Dispatch
        # (pharma_dispatch); these fixtures stand in for a dispatched one.
        picking.with_context(pharma_shipment_validation=True).button_validate()
        return picking


    def recover(self, recall, recovered=None):
        """Initiated recall: notify and acknowledge every customer, start the
        recovery and enter ``recovered`` ({customer line: qty}, or one qty
        for every line) when given."""
        qa = recall.with_user(self.qa_user)
        if qa._pharma_unnotified_customers():
            qa.action_send_notifications()
        recall.customer_ids.filtered(
            lambda c: c.acknowledgement_status == 'pending').action_mark_acknowledged()
        qa.action_start_recovery()
        if recovered is not None:
            recall.recover_stock = True
            if not isinstance(recovered, dict):
                recovered = {line: recovered for line in recall.customer_ids}
            for line, qty in recovered.items():
                line.recovered_qty = qty
            recall.customer_ids.filtered('unaccounted_qty').unaccounted_explanation = \
                'Not returned by the customer.'
        return recall

    def close_deviation(self, deviation, disposition):
        """Investigate, close CAPAs, and close a deviation with the given disposition."""
        deviation.with_user(self.qa_user).action_investigate()
        for capa in deviation.capa_ids:
            capa.with_user(self.qa_user).write({'status': 'closed'})
        deviation.with_user(self.qa_user).write({'disposition': disposition})
        deviation.with_user(self.qa_user).action_close()
