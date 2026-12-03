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
    """Complaints no longer have the Manufacturing Defect cause (a recall
    checks it): those become Other with the reason kept, and their CoA check
    lines go. A recall cause is required, Other with its specific cause.
    Each step runs only when the database already has the columns it uses."""
    if (column_exists(cr, 'pharma_complaint', 'cause')
            and column_exists(cr, 'pharma_complaint', 'customer_cause')):
        cr.execute("""
            UPDATE pharma_complaint
               SET cause = 'other',
                   customer_cause = CASE
                       WHEN COALESCE(TRIM(customer_cause), '') = '' THEN 'Manufacturing defect'
                       ELSE 'Manufacturing defect: ' || customer_cause END
             WHERE cause = 'manufacturing_defect'
        """)
    if (column_exists(cr, 'pharma_retention_check_line', 'complaint_id')
            and column_exists(cr, 'pharma_retention_check_line', 'recall_id')):
        cr.execute("""
            DELETE FROM pharma_retention_check_line
             WHERE complaint_id IS NOT NULL AND recall_id IS NULL
        """)
    if not column_exists(cr, 'pharma_recall', 'cause'):
        # The cause column is created by the upgrade itself: nothing to map.
        return
    cr.execute("ALTER TABLE pharma_recall ADD COLUMN IF NOT EXISTS other_cause varchar")
    cr.execute("UPDATE pharma_recall SET cause = 'other' WHERE cause IS NULL")
    if column_exists(cr, 'pharma_recall', 'reason'):
        cr.execute("""
            UPDATE pharma_recall
               SET other_cause = COALESCE(NULLIF(LEFT(TRIM(reason), 120), ''), 'Other')
             WHERE cause = 'other' AND COALESCE(TRIM(other_cause), '') = ''
        """)
