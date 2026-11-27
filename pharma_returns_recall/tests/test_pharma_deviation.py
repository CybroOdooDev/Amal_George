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
from odoo.tests import tagged
from .common import PharmaReturnsRecallCommon


@tagged('post_install', '-at_install')
class TestPharmaDeviation(PharmaReturnsRecallCommon):
    """Tests for pharma.deviation stage extensions."""

    def test_deviation_supports_complaint_and_recall_stages(self):
        """Deviation accepts customer_complaint and recall stages."""
        comp_dev = self.env['pharma.deviation'].create({
            'stage': 'customer_complaint',
            'classification': 'major',
            'lot_id': self.released_lot.id,
            'description': 'Complaint-linked deviation',
        })
        recall_dev = self.env['pharma.deviation'].create({
            'stage': 'recall',
            'classification': 'critical',
            'lot_id': self.released_lot.id,
            'description': 'Recall-linked deviation',
        })
        self.assertEqual(comp_dev.stage, 'customer_complaint')
        self.assertEqual(recall_dev.stage, 'recall')

