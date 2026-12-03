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
    """Recall stages are now Draft, Under Evaluation, Initiated, Recovery,
    QA Decision, Closed (+ Not Required, Cancelled): map the old ones.
    The cause-based mappings run only when the database has those columns."""
    if not column_exists(cr, 'pharma_recall', 'state'):
        return
    has_cause = column_exists(cr, 'pharma_recall', 'cause')
    not_required = ""
    if has_cause and column_exists(cr, 'pharma_recall', 'retention_verdict'):
        not_required = """
               WHEN state = 'recalled_stock' AND cause = 'manufacturing_defect'
                    AND retention_verdict = 'not_genuine' THEN 'not_required'"""
    cr.execute(f"""
        UPDATE pharma_recall
           SET state = CASE
               WHEN state = 'notifying' THEN 'initiated'
               WHEN state = 'recovering' THEN 'recovery'{not_required}
               WHEN state = 'recalled_stock' THEN 'qa_decision'
               WHEN state = 'completed' THEN 'closed'
               ELSE state END
         WHERE state IN ('notifying', 'recovering', 'recalled_stock', 'completed')
    """)
    if has_cause and column_exists(cr, 'pharma_recall', 'withdrawal_id'):
        cr.execute("""
            UPDATE pharma_recall
               SET state = 'under_evaluation'
             WHERE state = 'draft' AND cause = 'manufacturing_defect'
               AND withdrawal_id IS NOT NULL
        """)
