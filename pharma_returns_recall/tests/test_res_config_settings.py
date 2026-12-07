# -*- coding: utf-8 -*-
from .common import PharmaReturnsRecallCommon


class TestResConfigSettings(PharmaReturnsRecallCommon):
    """Tests for res.config.settings pharma_returns_recall fields."""

    def test_settings_sync_with_company(self):
        """Settings transient model reads/writes company pharma fields."""
        settings = self.env['res.config.settings'].create({
            'pharma_complaint_critical_days': 3,
            'pharma_near_expiry_return_days': 60,
        })
        settings.execute()
        self.assertEqual(self.company.pharma_complaint_critical_days, 3)
        self.assertEqual(self.company.pharma_near_expiry_return_days, 60)

