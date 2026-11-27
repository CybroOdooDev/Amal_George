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
class TestStockPicking(PharmaReturnsRecallCommon):
    """Tests for stock.picking quarantine return routing and QA disposition."""

    @classmethod
    def setUpClass(cls):
        """Set up quarantine location for return picking tests."""
        super().setUpClass()
        cls.quarantine_loc = cls.env['stock.location'].create({
            'name': 'Returns Quarantine',
            'usage': 'internal',
            'company_id': cls.env.company.id,
        })
        cls.env.company.pharma_returns_quarantine_location_id = cls.quarantine_loc.id

    def _create_done_return_picking(self, lot, qty=10.0):
        """Create and validate a return transfer for a done outgoing delivery."""
        delivery = self.create_outgoing_delivery(self.tablet, lot, qty=qty)
        ret_picking = delivery.sudo()._create_return()
        ret_picking.sudo().action_confirm()
        for move in ret_picking.move_ids:
            move.move_line_ids.sudo().unlink()
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id,
                'picking_id': ret_picking.id,
                'product_id': self.tablet.id,
                'uom_id': self.tablet.uom_id.id,
                'lot_id': lot.id,
                'quantity': qty,
                'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret_picking.company_id.id,
            })
            move.picked = True
        ret_picking.sudo()._action_done()
        return ret_picking

    def test_return_type_and_reason_recorded(self):
        """Return picking stores pharma_return_type and pharma_return_reason."""
        ret_picking = self._create_done_return_picking(self.released_lot, qty=5.0)
        ret_picking.write({
            'pharma_return_type': 'damaged',
            'pharma_return_reason': 'Broken outer carton in transit',
        })
        self.assertEqual(ret_picking.pharma_return_type, 'damaged')
        self.assertEqual(ret_picking.pharma_return_reason, 'Broken outer carton in transit')

    def test_outgoing_return_routes_to_quarantine(self):
        """Outgoing return picking routes to Returns Quarantine even without pre-config."""
        self.env.company.pharma_returns_quarantine_location_id = False
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=5.0)
        ret_picking = delivery.sudo()._create_return()
        self.assertIn('Quarantine', ret_picking.location_dest_id.name)
        for move in ret_picking.move_ids:
            self.assertEqual(move.location_dest_id, ret_picking.location_dest_id)

    def test_validate_return_without_reason_opens_wizard(self):
        """Validating a return picking without a reason opens the Return Reason Wizard."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=5.0)
        ret_picking = delivery.sudo()._create_return()
        ret_picking.sudo().action_confirm()
        for move in ret_picking.move_ids:
            move.move_line_ids.sudo().unlink()
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id,
                'picking_id': ret_picking.id,
                'product_id': self.tablet.id,
                'uom_id': self.tablet.uom_id.id,
                'lot_id': self.released_lot.id,
                'quantity': 5.0,
                'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret_picking.company_id.id,
            })
            move.picked = True

        action = ret_picking.button_validate()
        self.assertIsInstance(action, dict)
        self.assertEqual(action.get('res_model'), 'pharma.return.reason.wizard')
        self.assertEqual(ret_picking.state, 'assigned')

        wizard = self.env['pharma.return.reason.wizard'].with_context(
            action['context']
        ).create({
            'pharma_return_type': 'rejected',
            'pharma_return_reason': 'Customer rejected damaged outer box',
        })
        wizard.action_confirm_and_validate()
        self.assertEqual(ret_picking.state, 'done')
        self.assertEqual(ret_picking.pharma_return_type, 'rejected')
        self.assertEqual(ret_picking.pharma_return_reason, 'Customer rejected damaged outer box')
        self.assertTrue(ret_picking.pharma_deviation_id)
        self.assertEqual(ret_picking.pharma_deviation_id.stage, 'sales_return')
        self.assertEqual(ret_picking.pharma_deviation_id.lot_id, self.released_lot)
        self.assertIn(
            'Customer rejected damaged outer box',
            ret_picking.pharma_deviation_id.description,
        )

