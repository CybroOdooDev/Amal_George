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
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    """Company settings for pharmaceutical delivery, returns, and recall."""
    _inherit = 'res.company'

    pharma_complaint_critical_days = fields.Integer(
        string='Critical Complaint Response Days',
        default=1,
        help=(
            'Maximum calendar days allowed to investigate and reply to '
            'Critical customer complaints.'
        ),
    )
    pharma_complaint_major_days = fields.Integer(
        string='Major Complaint Response Days',
        default=7,
        help='Maximum calendar days allowed to investigate and reply to Major customer complaints.',
    )
    pharma_complaint_minor_days = fields.Integer(
        string='Minor Complaint Response Days',
        default=15,
        help='Maximum calendar days allowed to investigate and reply to Minor customer complaints.',
    )
    pharma_near_expiry_return_days = fields.Integer(
        string='Near-Expiry Return Threshold (Days)',
        default=90,
        help=(
            'Batches with fewer remaining days of shelf life are treated as '
            'near-expiry upon sales return.'
        ),
    )
    pharma_pv_user_id = fields.Many2one(
        comodel_name='res.users',
        string='Pharmacovigilance Responsible',
        help=(
            'Designated safety officer notified when a complaint flags an '
            'Adverse Drug Reaction (ADR).'
        ),
    )
    pharma_returns_quarantine_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Default Returns Quarantine Location',
        domain="[('usage', '=', 'internal')]",
        help=(
            'Location where returned pharmaceutical products are quarantined '
            'pending QA disposition.'
        ),
    )
    pharma_recalled_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Default Recalled Products Location',
        domain="[('usage', '=', 'internal')]",
        help=(
            'Location where recovered recalled pharmaceutical products are '
            'segregated upon moving to Recalled Stock.'
        ),
    )
    pharma_complaint_recall_threshold = fields.Integer(
        string='Complaints Raising a Recall',
        default=3,
        help='Number of complaints on the same product (cause other than Other) '
             'within the period below that raises a draft recall. 0 turns it off.',
    )
    pharma_complaint_recall_days = fields.Integer(
        string='Complaint Recall Period (Days)',
        default=30,
        help='Period in which the complaints are counted.',
    )

    @api.constrains(
        'pharma_complaint_critical_days',
        'pharma_complaint_major_days',
        'pharma_complaint_minor_days',
        'pharma_near_expiry_return_days',
        'pharma_complaint_recall_threshold',
        'pharma_complaint_recall_days',
    )
    def _check_pharma_day_thresholds(self):
        """Ensure complaint SLA days are positive and near-expiry threshold is non-negative."""
        for rec in self:
            if (
                rec.pharma_complaint_critical_days < 1
                or rec.pharma_complaint_major_days < 1
                or rec.pharma_complaint_minor_days < 1
            ):
                raise ValidationError(self.env._(
                    "Complaint response SLA days must be at least 1 day."
                ))
            if rec.pharma_complaint_recall_threshold < 0 or rec.pharma_complaint_recall_days < 1:
                raise ValidationError(self.env._(
                    "The complaint recall threshold cannot be negative and its period "
                    "must be at least 1 day."
                ))
            if rec.pharma_near_expiry_return_days < 0:
                raise ValidationError(self.env._(
                    "Near-expiry return threshold cannot be negative."
                ))

