.. |license| image:: https://img.shields.io/badge/license-OPL--1-red.svg
    :target: http://www.gnu.org/licenses/opl-3.0-standalone.html
    :alt: License: OPL-1

.. |odoo| image:: https://img.shields.io/badge/Odoo-20.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 20.0

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |maintainer|

Bike Lease Management for Odoo Online
=====================================
A comprehensive Bike Lease Management SaaS application developed for Odoo Online 20.0 (saas20.0). It streamlines bike leasing operations by managing customizable lease plans, customer applications, automated contracts, itemized installment schedules with daily vehicle surcharges, return inspections, security deposit net settlements, bike fleet vehicle inventory, maintenance service logs, and real-time operational analytics dashboard.

Key Features
------------
* **Interactive OWL Analytics Dashboard**:
  Real-time KPI metrics (Fleet Utilization, Available Fleet, Active Contracts, Invoiced Revenue, Overdue Receivables, Maintenance Load) alongside 5 interactive Chart.js visualizations (Fleet Status Doughnut, Period-Aware Revenue Trend Line, Bike Model Yield Polar Area, Fleet Reliability Grouped Bar, and Lease Plan Horizontal Bar) with dynamic period, vehicle model, and contract status filters.

* **Customizable Lease Plans & Surcharges**:
  Configure daily, weekly, monthly, or annual lease packages specifying base rental rates, payment frequencies, required security deposits, late fee policies, and vehicle-specific daily surcharges.

* **Customer Lease Application Pipeline**:
  Multi-stage Kanban application workflow (Draft, Submitted, Approved, Rejected, Cancelled) with customer identity verification, automated bike allocation, and an application rejection wizard with canned reasons.

* **Automated Lease Contracts & Itemized Billing**:
  One-click contract activation auto-generating itemized installment schedules combining base plan rental fees and vehicle daily surcharges, fully synchronized with Odoo customer invoices (``account.move``).

* **Security Deposit Tracking & Preconditions**:
  Automated security deposit invoice creation and validation enforcing deposit payment as a strict precondition prior to vehicle handover.

* **Dynamic Overdue & Late Fee Calculation**:
  Real-time computed fields identifying unpaid installments past due, dynamically calculating plan-based late fee penalties (Fixed Amount or Percentage), itemizing late charges directly on customer invoices, and reporting live metrics on the analytics dashboard.

* **Vehicle Return Inspection & Net Deposit Settlements**:
  Interactive return wizard recording observed bike damage issues, calculating repair cost deductions, automatically generating Fleet Service repair orders, and issuing Customer Credit Notes for net deposit refunds (Deposit minus Repair Costs).

* **Fleet Vehicle & Service Maintenance Tracking**:
  Centralized bike inventory with visual Kanban stages (Available, Reserved, Leased, Maintenance, Retired), odometer logs, manufacturer brand catalogs, and linked maintenance service history.

* **Contract Renewals & Official PDF Agreements**:
  Seamless one-click contract renewal creating pre-filled extension applications, along with professional printable PDF Lease Contract reports detailing terms, installment schedules, and return inspection findings.

* **100% Pure SaaS / Odoo Online Architecture**:
  Engineered strictly with XML views, menus, automated actions, server actions, and OWL JavaScript components—requiring zero custom backend Python code and running seamlessly on Odoo Online (SaaS), Odoo.sh, and Odoo Enterprise/Community.

Installation
------------
No external dependencies.

Configuration
-------------
No additional configuration is required.

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
Odoo Proprietary License v1.0.
(http://www.gnu.org/licenses/opl-3.0-standalone.html)

Contacts
--------
* Mail Contact : odoo@cybrosys.com
* Website : https://cybrosys.com

Maintainer
==========
.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com


This module is maintained by Cybrosys Technologies.

For support and more information, please visit `Our Website <https://cybrosys.com/>`__
