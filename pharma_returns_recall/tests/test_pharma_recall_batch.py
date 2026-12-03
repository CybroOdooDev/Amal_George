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
class TestPharmaRecallBatch(PharmaReturnsRecallCommon):
    """Tests for pharma.recall.batch product relation and delivery quantity compute."""

    def test_batch_computes_delivered_quantity(self):
        """Recall batch line computes total delivered quantity from outgoing moves."""
        self.create_outgoing_delivery(self.tablet, self.released_lot, qty=75.0)
        recall = self.env['pharma.recall'].create({
            'cause': 'other', 'other_cause': 'Quality concern',
            'reason': 'Batch delivery quantity verification',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        batch_line = recall.batch_ids[0]
        self.assertEqual(batch_line.product_id, self.tablet)
        self.assertEqual(batch_line.total_delivered_qty, 75.0)

    def test_batch_delivered_qty_subtracts_customer_returns(self):
        """Net delivered qty subtracts done customer returns (e.g. 105 - 6 = 99)."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=105.0)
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
                'quantity': 6.0,
                'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret_picking.company_id.id,
            })
            move.picked = True
        ret_picking.sudo()._action_done()

        recall = self.env['pharma.recall'].create({
            'cause': 'other', 'other_cause': 'Quality concern',
            'reason': 'Partial return net delivered qty check',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        self.assertEqual(recall.batch_ids[0].total_delivered_qty, 99.0)
        recall._pharma_populate_customer_list()
        self.assertEqual(recall.customer_ids[0].gross_delivered_qty, 99.0)
        self.assertEqual(recall.customer_ids[0].previously_recovered_qty, 0.0)
        self.assertEqual(recall.customer_ids[0].delivered_qty, 99.0)

