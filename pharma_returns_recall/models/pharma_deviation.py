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

