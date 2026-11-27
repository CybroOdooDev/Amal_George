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
from datetime import date
from odoo.tests import tagged
from .common import PharmaReturnsRecallCommon


@tagged('post_install', '-at_install')
class TestPharmaRetentionWithdrawal(PharmaReturnsRecallCommon):
    """Tests for pharma.retention.withdrawal display_name formatting."""

    def test_withdrawal_display_name(self):
        """Display name includes sample fallback, reference, and date."""
        with_ref = self.env['pharma.retention.withdrawal'].new({
            'reference': 'RCL/TEST/001',
            'date': date.today(),
        })
        self.assertIn('RCL/TEST/001', with_ref.display_name)
        with_date = self.env['pharma.retention.withdrawal'].new({
            'date': date.today(),
        })
        self.assertIn(str(date.today()), with_date.display_name)

