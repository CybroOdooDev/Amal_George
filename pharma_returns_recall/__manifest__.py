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
{
    'name': 'Pharmaceutical ERP — Delivery, Returns & Recall',
    'version': '20.0.1.0.0',
    'category': 'Manufacturing',
    'summary': (
        'Post-dispatch pharma operations: sales returns, '
        'complaints, and product recalls.'
    ),
    'description': """Post-dispatch pharmaceutical governance:
- Sales Returns: Returned goods routed to Returns Quarantine with mandatory return reason capture, linked Quality Deviations, and QA-controlled release to storage-class locations or disposal.
- Customer Complaints: Complaint intake linked to customer deliveries, pharmacovigilance (ADR) escalation, and Quality Deviation investigation with storage-class release or disposal.
- Product Recalls: Class I/II/III recalls with batch genealogy search, customer traceability and reconciliation, stock recovery to Recalled Products, retention sample withdrawal, and deviation-driven QA closure.""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'stock',
        'sale',
        'account',
        'mail',
        'pharmaceutical_base',
        'pharma_traceability_coa',
        'pharma_capa_deviation',
        'pharma_retention_sample',
    ],
    'data': [
        'security/pharma_returns_recall_security.xml',
        'security/ir.access.csv',
        'data/pharma_sequence_data.xml',
        'data/stock_location_data.xml',
        'data/mail_template_data.xml',
        'views/pharma_complaint_views.xml',
        'views/pharma_recall_views.xml',
        'views/stock_picking_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
        'wizard/pharma_return_reason_wizard_views.xml',
        'report/pharma_recall_report_templates.xml',
        'report/pharma_reports.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}

