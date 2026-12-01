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
import logging
from datetime import timedelta
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import email_normalize, html2plaintext

_logger = logging.getLogger(__name__)


class PharmaComplaint(models.Model):
    """Customer complaint management with pharmacovigilance and deviation links."""
    _name = 'pharma.complaint'
    _description = 'Pharma Customer Complaint'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'pharma.workflow.mixin']
    _order = 'received_date desc, id desc'

    name = fields.Char(
        string='Complaint Reference',
        default='New',
        copy=False,
        readonly=True,
        index=True,
        tracking=True,
        help='Auto-generated sequence number for the customer complaint.',
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Customer',
        index=True,
        ondelete='restrict',
        tracking=True,
        help='Customer or hospital raising the complaint.',
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        string='Product',
        index=True,
        ondelete='restrict',
        tracking=True,
        help='Pharmaceutical product subject to the complaint.',
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Delivery Order',
        ondelete='set null',
        domain="[('picking_type_id.code', '=', 'outgoing'), ('state', '=', 'done')]",
        tracking=True,
        help='Outgoing delivery order linked to this complaint.',
    )
    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Batch / Lot',
        ondelete='set null',
        index=True,
        tracking=True,
        domain="[('product_id', '=', product_id)]",
        help='Batch or lot reported by the customer.',
    )
    description = fields.Text(
        string='Complaint Description',
        required=True,
        help='Detailed description of the defect, adverse reaction, or issue reported.',
    )
    received_date = fields.Date(
        string='Received Date',
        default=fields.Date.today,
        required=True,
        index=True,
        tracking=True,
        help='Date on which the complaint was received.',
    )
    received_by_id = fields.Many2one(
        comodel_name='res.users',
        string='Received By',
        default=lambda self: self.env.user,
        ondelete='set null',
        tracking=True,
        help='Staff member who received or logged the complaint.',
    )
    source = fields.Selection(
        selection=[
            ('email', 'Email'),
            ('phone', 'Phone Call'),
            ('portal', 'Web Portal'),
            ('regulatory', 'Regulatory Authority'),
            ('sales_rep', 'Sales Representative'),
            ('other', 'Other'),
        ],
        string='Complaint Source',
        default='email',
        required=True,
        index=True,
        tracking=True,
        help='Channel through which the customer complaint was received.',
    )
    classification = fields.Selection(
        selection=[
            ('critical', 'Critical'),
            ('major', 'Major'),
            ('minor', 'Minor'),
        ],
        string='Severity Classification',
        default='minor',
        required=True,
        index=True,
        tracking=True,
        help=(
            'Critical (safety risk / contamination), Major (functional flaw), '
            'Minor (cosmetic / packaging).'
        ),
    )
    response_deadline = fields.Date(
        string='Response Deadline',
        compute='_compute_response_deadline',
        store=True,
        readonly=False,
        index=True,
        tracking=True,
        help='Target date to complete investigation and communicate reply to customer.',
    )
    is_adr = fields.Boolean(
        string='Adverse Drug Reaction (ADR)',
        tracking=True,
        help='Check if the complaint involves an adverse clinical event or drug reaction.',
    )
    adr_notes = fields.Text(
        string='ADR Clinical Details',
        help='Patient symptoms, onset, outcome, and pharmacovigilance details.',
    )
    reply_text = fields.Text(
        string='Customer Reply / Resolution',
        help='Official explanation and resolution communicated to the customer.',
    )
    reply_date = fields.Date(
        string='Reply Sent Date',
        readonly=True,
        copy=False,
        tracking=True,
        help='Date on which the response was dispatched to the customer.',
    )
    state = fields.Selection(
        selection=[
            ('new', 'New – to review'),
            ('in_review', 'In Review'),
            ('reply_sent', 'Reply Sent'),
            ('closed', 'Closed'),
        ],
        string='Status',
        default='new',
        required=True,
        copy=False,
        index=True,
        tracking=True,
        help='Lifecycle processing stage of the complaint.',
    )
    deviation_id = fields.Many2one(
        comodel_name='pharma.deviation',
        string='Linked Deviation',
        readonly=True,
        copy=False,
        ondelete='set null',
        tracking=True,
        help='Quality deviation opened to investigate root cause.',
    )
    closure_justification = fields.Text(
        string='Closure Justification',
        help='Required if the complaint is closed without a closed deviation.',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
        help='Company managing this customer complaint record.',
    )
    allowed_product_ids = fields.Many2many(
        comodel_name='product.product',
        compute='_compute_allowed_delivery_items',
        string='Allowed Delivery Products',
    )
    allowed_lot_ids = fields.Many2many(
        comodel_name='stock.lot',
        compute='_compute_allowed_delivery_items',
        string='Allowed Delivery Lots',
    )

    @api.depends('picking_id', 'product_id')
    def _compute_allowed_delivery_items(self):
        """Compute products and lots present on the selected delivery order."""
        for rec in self:
            if not rec.picking_id:
                rec.allowed_product_ids = self.env['product.product']
                rec.allowed_lot_ids = self.env['stock.lot']
                continue
            rec.allowed_product_ids = rec.picking_id.move_ids.mapped('product_id')
            move_lines = rec.picking_id.move_line_ids.filtered(
                lambda sml: sml.lot_id
                and (not rec.product_id or sml.product_id == rec.product_id)
            )
            rec.allowed_lot_ids = move_lines.mapped('lot_id')

    @api.onchange('picking_id')
    def _onchange_picking_id(self):
        """Auto-select customer and filter product/lots from the delivery order."""
        if not self.picking_id:
            return
        self.partner_id = self.picking_id.partner_id
        picking_products = self.picking_id.move_ids.mapped('product_id')
        if len(picking_products) == 1:
            self.product_id = picking_products
        elif self.product_id not in picking_products:
            self.product_id = False
        picking_lots = self.picking_id.move_line_ids.filtered(
            lambda sml: sml.lot_id
            and (not self.product_id or sml.product_id == self.product_id)
        ).mapped('lot_id')
        if len(picking_lots) == 1:
            self.lot_id = picking_lots
        elif self.lot_id not in picking_lots:
            self.lot_id = False

    @api.onchange('product_id')
    def _onchange_product_id(self):
        """Clear selected lot if it does not belong to the chosen product."""
        if self.product_id and self.lot_id and self.lot_id.product_id != self.product_id:
            self.lot_id = False

    @api.constrains('received_date')
    def _check_received_date(self):
        """Ensure complaint received date is not in the future."""
        today = fields.Date.today()
        for rec in self:
            if rec.received_date and rec.received_date > today:
                raise ValidationError(self.env._("Complaint received date cannot be in the future."))

    @api.constrains('product_id', 'lot_id')
    def _check_product_lot_match(self):
        """Ensure selected batch / lot belongs to the selected product."""
        for rec in self:
            if rec.product_id and rec.lot_id and rec.lot_id.product_id != rec.product_id:
                raise ValidationError(self.env._(
                    "Batch / Lot %s does not belong to Product %s.",
                    rec.lot_id.display_name,
                    rec.product_id.display_name,
                ))

    @api.constrains('picking_id', 'partner_id', 'product_id', 'lot_id')
    def _check_delivery_consistency(self):
        """Validate customer, product, and lot against the selected delivery order."""
        for rec in self:
            picking = rec.picking_id
            if not picking:
                continue
            if picking.picking_type_id.code != 'outgoing' or picking.state != 'done':
                raise ValidationError(self.env._(
                    "Delivery Order %s must be a completed outgoing delivery.",
                    picking.display_name,
                ))
            if picking.partner_id and rec.partner_id and rec.partner_id != picking.partner_id:
                raise ValidationError(self.env._(
                    "Customer %s does not match Delivery Order %s partner (%s).",
                    rec.partner_id.display_name,
                    picking.display_name,
                    picking.partner_id.display_name,
                ))
            picking_products = picking.move_ids.mapped('product_id')
            if rec.product_id and rec.product_id not in picking_products:
                raise ValidationError(self.env._(
                    "Product %s was not dispatched on Delivery Order %s.",
                    rec.product_id.display_name,
                    picking.display_name,
                ))
            picking_lots = picking.move_line_ids.mapped('lot_id')
            if rec.lot_id and rec.lot_id not in picking_lots:
                raise ValidationError(self.env._(
                    "Batch / Lot %s was not dispatched on Delivery Order %s.",
                    rec.lot_id.display_name,
                    picking.display_name,
                ))

    @api.depends('received_date', 'classification', 'company_id')
    def _compute_response_deadline(self):
        """Compute the regulatory response deadline according to severity classification."""
        for rec in self:
            if not rec.received_date:
                rec.response_deadline = False
                continue
            company = rec.company_id or self.env.company
            if rec.classification == 'critical':
                days = company.pharma_complaint_critical_days or 1
            elif rec.classification == 'major':
                days = company.pharma_complaint_major_days or 7
            else:
                days = company.pharma_complaint_minor_days or 15
            rec.response_deadline = rec.received_date + timedelta(days=days)

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        """Create a draft complaint from an incoming email to the complaints alias."""
        defaults = dict(custom_values or {})
        author_id = msg_dict.get('author_id')
        if not author_id and msg_dict.get('email_from'):
            email_norm = email_normalize(msg_dict['email_from'])
            if email_norm:
                partner = self.env['res.partner'].search([('email', 'ilike', email_norm)], limit=1)
                if partner:
                    author_id = partner.id
        if author_id and not defaults.get('partner_id'):
            defaults['partner_id'] = author_id

        subject = (msg_dict.get('subject') or '').strip()
        body_text = html2plaintext(msg_dict.get('body') or '').strip()
        description = (
            f"{subject}\n\n{body_text}".strip()
            if subject
            else (body_text or self.env._("Email complaint received."))
        )
        defaults.setdefault('description', description)
        defaults.setdefault('source', 'email')
        defaults.setdefault('received_date', fields.Date.today())
        defaults.setdefault('state', 'new')
        return super().message_new(msg_dict, custom_values=defaults)

    @api.model_create_multi
    def create(self, vals_list):
        """Assign sequence, send customer acknowledgement email, and dispatch PV alert if ADR."""
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('pharma.complaint') or 'New'
        records = super().create(vals_list)
        ack_template = self.env.ref(
            'pharma_returns_recall.mail_template_complaint_acknowledgement',
            raise_if_not_found=False,
        )
        for rec in records:
            if ack_template and rec.partner_id.email:
                try:
                    rec.message_post_with_source(
                        ack_template,
                        subtype_xmlid='mail.mt_comment',
                        partner_ids=rec.partner_id.ids,
                    )
                except Exception:  # pylint: disable=broad-exception-caught
                    _logger.warning(
                        "Failed to send acknowledgement email for complaint %s",
                        rec.name,
                        exc_info=True,
                    )
            if rec.is_adr:
                rec._notify_pharmacovigilance()
        return records

    def write(self, vals):
        """Monitor ADR changes to trigger PV alerts."""
        res = super().write(vals)
        if vals.get('is_adr'):
            for rec in self:
                rec._notify_pharmacovigilance()
        return res

    def _notify_pharmacovigilance(self):
        """Notify the designated Pharmacovigilance responsible about an ADR complaint."""
        self.ensure_one()
        pv_user = self.company_id.pharma_pv_user_id
        if not pv_user:
            return
        activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        if activity_type:
            self.activity_schedule(
                activity_type_id=activity_type.id,
                user_id=pv_user.id,
                summary=self.env._(
                    'URGENT: Adverse Drug Reaction (ADR) on Complaint %s', self.name
                ),
                note=self.env._(
                    'Complaint %s for product %s has been flagged as an Adverse Drug '
                    'Reaction (ADR). Please review clinical details immediately.',
                    self.name,
                    self.product_id.display_name,
                ),
            )
        self.message_post(
            body=self.env._(
                'Adverse Drug Reaction (ADR) notification dispatched to '
                'Pharmacovigilance Officer %s.',
                pv_user.name,
            ),
            partner_ids=[pv_user.partner_id.id],
        )

    def action_investigate(self):
        """Move status from New – to review to In Review."""
        for rec in self:
            if rec.state != 'new':
                raise UserError(self.env._("Only New complaints can be moved to In Review."))
            if not rec.partner_id or not rec.product_id:
                raise UserError(self.env._(
                    "Please link Customer and Product before moving to In Review."
                ))
            rec.state = 'in_review'

    def action_raise_deviation(self):
        """Raise a quality deviation classified under Customer Complaint."""
        self.ensure_one()
        if self.deviation_id:
            raise UserError(self.env._(
                "A deviation (%s) is already linked to this complaint.",
                self.deviation_id.name,
            ))
        lot = self.lot_id
        deviation = self.env['pharma.deviation'].create({
            'stage': 'customer_complaint',
            'classification': self.classification,
            'lot_id': lot.id if lot else False,
            'description': self.env._("Raised from Complaint %s: %s", self.name, self.description),
        })
        self.deviation_id = deviation
        self.message_post(
            body=self.env._('Quality Deviation %s created for this complaint.', deviation.name)
        )
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Linked Deviation'),
            'res_model': 'pharma.deviation',
            'res_id': deviation.id,
            'view_mode': 'form',
        }

    def _dispatch_reply_email(self):
        """Send and record the official reply email to the customer."""
        self.ensure_one()
        reply_template = self.env.ref(
            'pharma_returns_recall.mail_template_complaint_reply',
            raise_if_not_found=False,
        )
        if reply_template and self.partner_id.email:
            try:
                self.message_post_with_source(
                    reply_template,
                    subtype_xmlid='mail.mt_comment',
                    partner_ids=self.partner_id.ids,
                )
            except Exception:  # pylint: disable=broad-exception-caught
                _logger.warning(
                    "Failed to send reply email for complaint %s",
                    self.name,
                    exc_info=True,
                )
        if not self.reply_date:
            self.reply_date = fields.Date.today()

    def action_send_reply(self):
        """Record customer reply communication, queue email, and update state."""
        for rec in self:
            if rec.state == 'closed':
                raise UserError(self.env._("Cannot send a reply on a closed complaint."))
            if not rec.reply_text:
                raise UserError(self.env._(
                    "Enter the Customer Reply / Resolution text before marking reply sent."
                ))
            rec._dispatch_reply_email()
            rec.state = 'reply_sent'
            rec.message_post(body=self.env._(
                "Official response recorded and dispatched to customer."
            ))

    def action_close(self):
        """Close complaint, enforcing regulatory closure gate and recording reply email."""
        for rec in self:
            if rec.state == 'closed':
                raise UserError(self.env._("Complaint %s is already closed.", rec.name))
            if not rec.reply_text:
                raise ValidationError(self.env._(
                    "A complaint reply must be recorded before closure."
                ))
            deviation_ok = rec.deviation_id and rec.deviation_id.status == 'closed'
            justification_ok = bool(
                rec.closure_justification and rec.closure_justification.strip()
            )
            if not (deviation_ok or justification_ok):
                raise ValidationError(self.env._(
                    "Closure Gate: Complaint %s cannot be closed. The linked quality "
                    "deviation (%s) must be Closed, or an explicit Closure Justification "
                    "must be provided.",
                    rec.name, rec.deviation_id.name if rec.deviation_id else "None"
                ))
            if not rec.reply_date:
                rec._dispatch_reply_email()
            rec.state = 'closed'
            rec.message_post(body=self.env._(
                "Complaint formally closed by %s.", self.env.user.name
            ))

    def action_view_deviation(self):
        """Open the linked quality deviation."""
        self.ensure_one()
        if not self.deviation_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Quality Deviation'),
            'res_model': 'pharma.deviation',
            'res_id': self.deviation_id.id,
            'view_mode': 'form',
        }

    @api.model
    def _cron_escalate_overdue_complaints(self):
        """Cron job to identify overdue complaints and alert QA leadership."""
        today = fields.Date.today()
        overdue = self.search([
            ('state', 'in', ('new', 'in_review')),
            ('response_deadline', '<', today),
        ])
        qa_group = self.env.ref(
            'pharmaceutical_base.group_pharma_qa_manager', raise_if_not_found=False
        )
        qa_users = qa_group.users if qa_group else self.env['res.users']
        activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)

        for complaint in overdue:
            for qa_user in qa_users:
                if activity_type:
                    complaint.activity_schedule(
                        activity_type_id=activity_type.id,
                        user_id=qa_user.id,
                        summary=self.env._('OVERDUE COMPLAINT: %s', complaint.name),
                        note=self.env._(
                            'Complaint %s (Class %s) has breached response deadline %s.',
                            complaint.name,
                            complaint.classification,
                            complaint.response_deadline,
                        ),
                    )

