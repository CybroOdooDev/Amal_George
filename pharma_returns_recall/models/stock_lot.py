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
from odoo import models


class StockLot(models.Model):
    """Extends stock.lot with QA-controlled methods for Recalled and On Hold status."""
    _inherit = ['stock.lot', 'pharma.workflow.mixin']

    def action_recall_lot(self):
        """Set the lot status to Recalled.

        Only users with the QA role can execute a product batch recall.
        """
        self._check_pharma_group(
            'pharmaceutical_base.group_pharma_role_qa',
            self.env._("Only QA can recall a lot / batch."),
        )
        self.write({'lot_status': 'recalled'})

    def action_hold_lot(self):
        """Set the lot status to On Hold.

        Only users with the QA role can place a lot / batch on hold.
        """
        self._check_pharma_group(
            'pharmaceutical_base.group_pharma_role_qa',
            self.env._("Only QA can place a lot / batch on hold."),
        )
        self.write({'lot_status': 'on_hold'})

