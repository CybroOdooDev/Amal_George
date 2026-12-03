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
    """The overdue-complaint cron and the complaints email alias are removed
    (both were noupdate records, so the upgrade alone keeps them)."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    for xmlid in ('pharma_returns_recall.ir_cron_escalate_overdue_complaints',
                  'pharma_returns_recall.mail_alias_pharma_complaint'):
        record = env.ref(xmlid, raise_if_not_found=False)
        if record:
            record.unlink()
    env['ir.model.data'].search([
        ('module', '=', 'pharma_returns_recall'),
        ('name', 'in', ('ir_cron_escalate_overdue_complaints', 'mail_alias_pharma_complaint')),
    ]).unlink()
