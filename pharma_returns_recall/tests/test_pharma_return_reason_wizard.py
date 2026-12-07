# -*- coding: utf-8 -*-
from .common import PharmaReturnsRecallCommon


class TestPharmaReturnReasonWizard(PharmaReturnsRecallCommon):
    """Tests for pharma.return.reason.wizard."""

    def test_return_reason_wizard_prompts_and_validates_customer_return(self):
        """Validating a customer return without reason opens wizard and completes."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=4.0)
        ret = delivery.sudo()._create_return()
        ret.sudo().action_confirm()
        for move in ret.move_ids:
            move.move_line_ids.sudo().unlink()
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id, 'picking_id': ret.id,
                'product_id': self.tablet.id, 'uom_id': self.tablet.uom_id.id,
                'lot_id': self.released_lot.id, 'quantity': 4.0, 'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret.company_id.id,
            })
            move.picked = True

        action = ret.button_validate()
        self.assertEqual(action['res_model'], 'pharma.return.reason.wizard')
        wizard = self.env['pharma.return.reason.wizard'].with_context(
            action['context']
        ).create({
            'picking_ids': [(6, 0, [ret.id])],
            'pharma_return_type': 'damaged',
            'pharma_return_reason': 'Crushed carton on delivery',
        })
        wizard.action_confirm_and_validate()
        self.assertEqual(ret.state, 'done')
        self.assertEqual(ret.pharma_return_type, 'damaged')
        self.assertTrue(ret.pharma_deviation_id)

