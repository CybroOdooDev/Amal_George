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
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from .common import PharmaReturnsRecallCommon


@tagged('post_install', '-at_install')
class TestResCompany(PharmaReturnsRecallCommon):
    """Tests for res.company pharma returns and recall defaults."""

    def test_company_pharma_defaults(self):
        """Company has expected default complaint and near-expiry thresholds."""
        company = self.env.company
        self.assertEqual(company.pharma_complaint_critical_days, 1)
        self.assertEqual(company.pharma_complaint_major_days, 7)
        self.assertEqual(company.pharma_complaint_minor_days, 15)
        self.assertEqual(company.pharma_near_expiry_return_days, 90)

    def test_company_pharma_threshold_validations(self):
        """Non-positive SLA days and negative near-expiry threshold raise ValidationError."""
        with self.assertRaises(ValidationError):
            self.env.company.pharma_complaint_critical_days = 0
        with self.assertRaises(ValidationError):
            self.env.company.pharma_near_expiry_return_days = -5

