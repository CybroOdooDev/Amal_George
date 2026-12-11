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

# ir.model.data rows of these models point at records that both modules
# define under the same name: the base copy is dropped with its record.
DROP_DUPLICATE_RECORD = {'ir.access': 'ir_access'}


def migrate(cr, version):
    """The delivery confirmation (model, picking fields, Delivery Proof
    button, sequence, access rows) belongs to Dispatch, not to the base
    module. Its records are handed over to pharma_dispatch so the existing
    confirmations and the sequence counter are kept."""
    cr.execute("""
        SELECT 1 FROM ir_module_module
         WHERE name = 'pharma_dispatch' AND state IN ('installed', 'to upgrade')
    """)
    if not cr.fetchone():
        return
    # The sequence may still sit with Returns & Recall on older databases.
    cr.execute("""
        UPDATE ir_model_data SET module = 'pharmaceutical_base'
         WHERE module = 'pharma_returns_recall'
           AND name = 'seq_pharma_delivery_confirmation'
           AND NOT EXISTS (SELECT 1 FROM ir_model_data
                            WHERE module IN ('pharmaceutical_base', 'pharma_dispatch')
                              AND name = 'seq_pharma_delivery_confirmation')
    """)
    cr.execute("""
        SELECT d.id, d.model, d.res_id,
               EXISTS (SELECT 1 FROM ir_model_data e
                        WHERE e.module = 'pharma_dispatch' AND e.name = d.name)
          FROM ir_model_data d
         WHERE d.module = 'pharmaceutical_base'
           AND d.name LIKE '%%delivery_confirmation%%'
    """)
    for data_id, model, res_id, in_dispatch in cr.fetchall():
        if not in_dispatch:
            cr.execute("UPDATE ir_model_data SET module = 'pharma_dispatch' WHERE id = %s",
                       [data_id])
            continue
        if model in DROP_DUPLICATE_RECORD:
            cr.execute(f"DELETE FROM {DROP_DUPLICATE_RECORD[model]} WHERE id = %s", [res_id])
        cr.execute("DELETE FROM ir_model_data WHERE id = %s", [data_id])
