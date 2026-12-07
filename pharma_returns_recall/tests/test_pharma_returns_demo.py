# -*- coding: utf-8 -*-
from .common import PharmaReturnsRecallCommon


class TestPharmaReturnsDemo(PharmaReturnsRecallCommon):
    """Tests for pharma.returns.demo helper."""

    def test_demo_loader_exits_cleanly_without_shipment(self):
        """_load_demo_returns is a safe no-op when demo shipment is absent."""
        res = self.env['pharma.returns.demo']._load_demo_returns()
        self.assertFalse(res)

