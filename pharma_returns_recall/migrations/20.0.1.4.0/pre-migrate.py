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
from odoo.tools.sql import column_exists


def migrate(cr, version):
    """The Expired cause is gone: those complaints and recalls become Other
    (a complaint keeps the reason in its customer-specific cause). The recall
    depth is gone: drop its NOT NULL column so new recalls can be saved.
    A database older than the cause fields has no Expired rows to map."""
    if column_exists(cr, 'pharma_complaint', 'cause'):
        if column_exists(cr, 'pharma_complaint', 'customer_cause'):
            cr.execute("""
                UPDATE pharma_complaint
                   SET cause = 'other',
                       customer_cause = COALESCE(NULLIF(TRIM(customer_cause), ''), 'Expired')
                 WHERE cause = 'expired'
            """)
        else:
            cr.execute("UPDATE pharma_complaint SET cause = 'other' WHERE cause = 'expired'")
    if column_exists(cr, 'pharma_recall', 'cause'):
        cr.execute("UPDATE pharma_recall SET cause = 'other' WHERE cause = 'expired'")
    cr.execute("ALTER TABLE pharma_recall DROP COLUMN IF EXISTS recall_level")
