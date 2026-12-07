# -*- coding: utf-8 -*-
from odoo.exceptions import ValidationError
from .common import PharmaReturnsRecallCommon


class TestResCompany(PharmaReturnsRecallCommon):
    """Tests for res.company pharma_returns_recall settings."""

    def test_company_day_thresholds_must_be_non_negative(self):
        """Negative complaint or expiry day thresholds raise ValidationError."""
        self.company.pharma_complaint_critical_days = 2
        self.assertEqual(self.company.pharma_complaint_critical_days, 2)
        with self.assertRaises(ValidationError):
            self.company.pharma_near_expiry_return_days = -1
        with self.assertRaises(ValidationError):
            self.company.pharma_complaint_major_days = -5

