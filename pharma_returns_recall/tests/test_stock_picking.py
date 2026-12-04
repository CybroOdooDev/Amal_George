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
from odoo.exceptions import UserError, ValidationError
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
            'pharma_return_type': 'damaged',
            'pharma_return_reason': 'Customer rejected damaged outer box',
        })
        wizard.action_confirm_and_validate()
        self.assertEqual(ret_picking.state, 'done')
        self.assertEqual(ret_picking.pharma_return_type, 'damaged')
        self.assertEqual(ret_picking.pharma_return_reason, 'Customer rejected damaged outer box')
        self.assertTrue(ret_picking.pharma_deviation_id)
        self.assertEqual(ret_picking.pharma_deviation_id.stage, 'sales_return')
        self.assertEqual(ret_picking.pharma_deviation_id.lot_id, self.released_lot)
        self.assertIn(
            'Customer rejected damaged outer box',
            ret_picking.pharma_deviation_id.description,
        )

    def _validate_return_with_wizard(self, lot, qty=5.0, return_type='damaged'):
        """Create and validate a return picking via the Return Reason Wizard."""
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
        action = ret_picking.button_validate()
        wizard = self.env['pharma.return.reason.wizard'].with_context(
            action['context']
        ).create({
            'pharma_return_type': return_type,
            'pharma_return_reason': 'Customer returned stock for QA review',
        })
        wizard.action_confirm_and_validate()
        return ret_picking

    def test_deviation_release_auto_restocks_return(self):
        """Closing a sales return deviation as Release automatically restocks the return."""
        ret_picking = self._validate_return_with_wizard(self.released_lot, qty=5.0)
        self.assertEqual(ret_picking.pharma_qa_decision, 'pending')
        self.assertTrue(ret_picking.pharma_deviation_id)

        self.close_deviation(ret_picking.pharma_deviation_id, 'release')
        self.assertEqual(ret_picking.pharma_qa_decision, 'restock')
        self.assertEqual(ret_picking.pharma_qa_user_id, self.qa_user)
        qty_quarantine = self.env['stock.quant']._get_available_quantity(
            self.tablet, self.quarantine_loc, lot_id=self.released_lot
        )
        self.assertEqual(qty_quarantine, 0.0)

    def test_deviation_release_restocks_to_storage_class_location(self):
        """Closing a sales return deviation as Release routes the returned
        product to the warehouse location matching its Storage Class."""
        storage_cat = self.env['stock.storage.category'].create({
            'name': 'Controlled Ambient',
            'company_id': self.env.company.id,
        })
        storage_loc = self.env['stock.location'].create({
            'name': 'Ambient Release Zone',
            'usage': 'internal',
            'location_id': self.warehouse.view_location_id.id,
            'storage_category_id': storage_cat.id,
            'company_id': self.env.company.id,
        })
        self.tablet.product_tmpl_id.storage_category_id = storage_cat.id
        ret_picking = self._validate_return_with_wizard(self.released_lot, qty=5.0)
        ret_picking.write({
            'pharma_temperature_history_attachment': b'temp-log-ok',
            'pharma_temperature_history_filename': 'temp.csv',
        })

        self.close_deviation(ret_picking.pharma_deviation_id, 'release')
        self.assertEqual(ret_picking.pharma_qa_decision, 'restock')
        Quant = self.env['stock.quant']
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, self.quarantine_loc, lot_id=self.released_lot), 0.0)
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, storage_loc, lot_id=self.released_lot), 5.0)
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, self.warehouse.lot_stock_id, lot_id=self.released_lot), 0.0)

    def test_deviation_release_never_routes_to_recalled_location(self):
        """Even when only a Recalled location has the product's Storage Class,
        releasing a returned product falls back to warehouse stock, never Recalled."""
        recalled_ambient = self.env.ref('pharma_returns_recall.stock_location_recalled_ambient')
        ambient_cat = recalled_ambient.storage_category_id
        # Clear storage_category_id on any saleable locations so only Recalled Ambient has it.
        self.env['stock.location'].search([
            ('storage_category_id', '=', ambient_cat.id),
            ('id', '!=', recalled_ambient.id),
        ]).write({'storage_category_id': False})
        self.tablet.product_tmpl_id.storage_category_id = ambient_cat.id
        ret_picking = self._validate_return_with_wizard(self.released_lot, qty=3.0)
        ret_picking.write({
            'pharma_temperature_history_attachment': b'temp-log-ok',
            'pharma_temperature_history_filename': 'temp.csv',
        })
        self.close_deviation(ret_picking.pharma_deviation_id, 'release')
        Quant = self.env['stock.quant']
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, recalled_ambient, lot_id=self.released_lot), 0.0)
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, self.warehouse.lot_stock_id, lot_id=self.released_lot), 3.0)

    def test_logger_history_needed_for_cold_chain_class_only(self):
        """Every product has a Storage Class: only a cold-chain class asks for
        the temperature logger history before the QA decision."""
        Category = self.env['stock.storage.category']
        ambient = Category.create({'name': 'Test Ambient', 'pharma_temp_min': 15,
                                   'pharma_temp_max': 25})
        cold = Category.create({'name': 'Test Cold', 'pharma_temp_min': 2,
                                'pharma_temp_max': 8})
        self.tablet.storage_category_id = ambient
        ret_picking = self._validate_return_with_wizard(self.released_lot, qty=5.0)
        ret_picking._check_cold_chain_temperature_history()
        self.tablet.storage_category_id = cold
        with self.assertRaisesRegex(ValidationError, 'temperature logger'):
            ret_picking._check_cold_chain_temperature_history()
        ret_picking.pharma_temperature_history_attachment = 'bG9nZ2VyIGZpbGU='
        ret_picking._check_cold_chain_temperature_history()

    def test_deviation_reject_moves_to_disposal_and_blocks_near_expiry_release(self):
        """Near-expiry return cannot close as Release; Reject moves the returned
        stock to the Disposal location (nothing scrapped, batch not rejected)."""
        ret_picking = self._validate_return_with_wizard(
            self.near_expiry_lot, qty=4.0, return_type='near_expiry'
        )
        deviation = ret_picking.pharma_deviation_id
        deviation.with_user(self.qa_user).action_investigate()
        for capa in deviation.capa_ids:
            capa.with_user(self.qa_user).write({'status': 'closed'})
        deviation.with_user(self.qa_user).write({'disposition': 'release'})
        with self.assertRaises(ValidationError):
            deviation.with_user(self.qa_user).action_close()

        deviation.with_user(self.qa_user).write({'disposition': 'reject'})
        deviation.with_user(self.qa_user).action_close()
        self.assertEqual(ret_picking.pharma_qa_decision, 'dispose')
        Quant = self.env['stock.quant']
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, self.quarantine_loc, lot_id=self.near_expiry_lot), 0.0)
        disposal = self.warehouse._get_or_create_dispose_location()
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, disposal, lot_id=self.near_expiry_lot), 4.0)
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, self.env.company.scrap_location_id, lot_id=self.near_expiry_lot), 0.0)
        self.assertNotEqual(self.near_expiry_lot.lot_status, 'rejected')
        self.assertFalse(hasattr(ret_picking, 'action_pharma_qa_destroy'))

    def test_deviation_reject_disposes_full_qty_even_when_reserved_in_quarantine(self):
        """Closing a sales return deviation as Reject unreserves any open transfer
        holding part of the returned lot in quarantine and disposes the full qty."""
        ret_picking = self._validate_return_with_wizard(self.released_lot, qty=5.0)
        int_type = self.env['stock.picking.type'].search([
            ('code', '=', 'internal'), ('company_id', '=', self.env.company.id),
        ], limit=1)
        blocker = self.env['stock.picking'].sudo().create({
            'picking_type_id': int_type.id,
            'location_id': self.quarantine_loc.id,
            'location_dest_id': self.warehouse.lot_stock_id.id,
            'company_id': self.env.company.id,
            'move_ids': [(0, 0, {
                'product_id': self.tablet.id,
                'product_uom_qty': 1.0,
                'uom_id': self.tablet.uom_id.id,
                'location_id': self.quarantine_loc.id,
                'location_dest_id': self.warehouse.lot_stock_id.id,
                'company_id': self.env.company.id,
            })],
        })
        blocker.action_confirm()
        blocker.action_assign()
        self.assertEqual(blocker.move_ids.quantity, 1.0)

        self.close_deviation(ret_picking.pharma_deviation_id, 'reject')
        Quant = self.env['stock.quant']
        disposal = self.warehouse._get_or_create_dispose_location()
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, self.quarantine_loc, lot_id=self.released_lot), 0.0)
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, disposal, lot_id=self.released_lot), 5.0)

    def test_rejected_return_destruction_wizard_moves_to_inventory_loss(self):
        """Rejected return opens Destruction wizard and moves stock to Inventory Loss."""
        ret_picking = self._validate_return_with_wizard(self.released_lot, qty=5.0)
        self.close_deviation(ret_picking.pharma_deviation_id, 'reject')
        self.assertEqual(ret_picking.pharma_qa_decision, 'dispose')

        action = ret_picking.with_user(self.qa_user).action_open_destruction_wizard()
        wizard = self.env['pharma.destruction.wizard'].browse(action['res_id'])
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertEqual(wizard.line_ids.lot_id, self.released_lot)
        self.assertEqual(wizard.line_ids.quantity, 5.0)

        wizard.with_user(self.qa_user).write({
            'destruction_method': 'incineration',
            'witness_id': self.qa_user.id,
            'certificate': b'cert-pdf-data',
            'certificate_filename': 'destruction_cert.pdf',
        })
        wizard.with_user(self.qa_user).action_confirm_destruction()

        self.assertTrue(ret_picking.pharma_destroyed)
        self.assertEqual(ret_picking.pharma_destruction_method, 'incineration')
        Quant = self.env['stock.quant']
        disposal = self.warehouse._get_or_create_dispose_location()
        dest_loc = wizard._get_destruction_location(self.tablet)
        self.assertEqual(dest_loc.usage, 'inventory')
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, disposal, lot_id=self.released_lot), 0.0)
        self.tablet.invalidate_recordset(['qty_available'])
        self.assertEqual(self.tablet.qty_available, 0.0)

    def test_customer_return_of_recalled_batch_is_linked_to_recall(self):
        """A customer return of a recalled batch is recovered on the recall and
        shows under its Transfers / Stock Moves buttons."""
        recall = self.env['pharma.recall'].create({
            'cause': 'other', 'other_cause': 'Quality concern',
            'reason': 'Return linked to recall',
            'recall_class': 'class_2',
            'batch_ids': [(0, 0, {'lot_id': self.released_lot.id})],
        })
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        recall.write({'state': 'initiated', 'customer_ids': [(0, 0, {
            'partner_id': delivery.partner_id.id,
            'lot_id': self.released_lot.id,
            'delivered_qty': 10.0,
        })]})
        self.released_lot.lot_status = 'recalled'
        ret_picking = delivery.sudo()._create_return()
        ret_picking.sudo().action_confirm()
        for move in ret_picking.move_ids:
            move.move_line_ids.sudo().unlink()
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id, 'picking_id': ret_picking.id,
                'product_id': self.tablet.id, 'uom_id': self.tablet.uom_id.id,
                'lot_id': self.released_lot.id, 'quantity': 4.0, 'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret_picking.company_id.id,
            })
            move.picked = True
        ret_picking.sudo()._action_done()

        self.assertEqual(recall.customer_ids.returned_qty, 4.0)
        self.assertEqual(recall.return_picking_ids, ret_picking)
        # The recall decides this stock: no sales return deviation, no restock.
        self.assertTrue(ret_picking.pharma_recall_return)
        ret_picking._create_return_deviation()
        self.assertFalse(ret_picking.pharma_deviation_id)
        with self.assertRaisesRegex(UserError, 'belongs to a recall'):
            ret_picking.with_user(self.qa_user).action_pharma_qa_restock()
        self.assertEqual(recall.recovery_picking_count, 1)
        self.assertEqual(recall.stock_move_count, len(ret_picking.move_ids))
        lines = self.env['stock.move.line'].search(recall.action_view_stock_moves()['domain'])
        self.assertEqual(lines, ret_picking.move_line_ids)
