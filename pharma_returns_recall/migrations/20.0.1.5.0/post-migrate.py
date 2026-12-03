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
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """A transportation issue no longer goes straight to Disposal: running
    recalls hold the stock in the recall location until the QA decision.
    Customer lines with stock already recovered keep Recover Stock on."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    recalls = env['pharma.recall'].search([
        ('state', 'in', ('draft', 'initiated', 'recovery')), ('cause', '=', 'transport')])
    recalls._compute_location_dest_id()
    cr.execute("""
        UPDATE pharma_recall r
           SET recover_stock = TRUE
         WHERE EXISTS (SELECT 1 FROM pharma_recall_customer c
                        WHERE c.recall_id = r.id AND c.recovered_qty > 0)
    """)
