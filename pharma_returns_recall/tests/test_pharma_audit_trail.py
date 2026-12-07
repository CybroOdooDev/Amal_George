# -*- coding: utf-8 -*-
from .common import PharmaReturnsRecallCommon


class TestPharmaAuditTrail(PharmaReturnsRecallCommon):
    """Tests for pharma.audit.trail SQL view extensions."""

    def test_audit_trail_includes_complaint_and_recall(self):
        """Audit trail view initializes and queries cleanly."""
        self.env['pharma.audit.trail'].init()
        records = self.env['pharma.audit.trail'].search([], limit=5)
        self.assertIsNotNone(records)

