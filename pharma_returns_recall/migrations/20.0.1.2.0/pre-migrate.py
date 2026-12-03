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


def migrate(cr, version):
    """Complaints report one batch now (lot_id) instead of several
    (lot_ids): keep the first reported batch of each complaint."""
    cr.execute("SELECT to_regclass('pharma_complaint_stock_lot_rel')")
    if not cr.fetchone()[0]:
        return
    cr.execute("ALTER TABLE pharma_complaint ADD COLUMN IF NOT EXISTS lot_id integer")
    cr.execute("""
        UPDATE pharma_complaint c
           SET lot_id = r.lot_id
          FROM (SELECT pharma_complaint_id, MIN(stock_lot_id) AS lot_id
                  FROM pharma_complaint_stock_lot_rel
              GROUP BY pharma_complaint_id) r
         WHERE r.pharma_complaint_id = c.id AND c.lot_id IS NULL
    """)
