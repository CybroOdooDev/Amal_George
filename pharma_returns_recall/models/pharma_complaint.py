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

from .complaint_stock import (
    COMPLAINT_CAUSES, DISPOSED_RECALL_DOMAIN, company_warehouse, internal_write, is_internal_write, picking_type,
    recalled_lots, transfer_lot)

_logger = logging.getLogger(__name__)

# Set only by the complaint workflow, never by hand.
WORKFLOW_FIELDS = {'stock_processed', 'stock_picking_ids', 'recall_id'}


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
        domain="[('picking_type_id.code', '=', 'outgoing'), ('state', '=', 'done'), ('pharma_fully_returned', '=', False)]",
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
    closure_justification = fields.Text(
        string='Closure Justification',
        help='Required justification when closing the complaint.',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
        help='Company managing this customer complaint record.',
    )
    cause = fields.Selection(
        selection=COMPLAINT_CAUSES,
        string='Cause',
        index=True,
        tracking=True,
        help='Transportation Issue: the customer\'s stock goes to the warehouse '
             'Disposal Location. Other: specific to this customer (describe it), no '
             'batch action. A manufacturing defect is handled by a product recall.',
    )
    customer_cause = fields.Char(
        string='Customer-Specific Cause',
        help='What happened at this customer. Required when the cause is Other.',
    )
    quantity = fields.Float(
        string='Complained Quantity',
        digits='Product Unit',
        tracking=True,
        help='Quantity of the batch at the customer concerned by the complaint.',
    )
    delivered_qty = fields.Float(
        string='Delivered Quantity',
        digits='Product Unit',
        compute='_compute_delivered_qty',
        help='Quantity of the product (of the batch, when set) delivered on the '
             'delivery order: the complained quantity cannot exceed it.',
    )
    transport_proof = fields.Image(
        string='Transport Damage Proof',
        max_width=1920,
        max_height=1920,
        help='Photo from the customer showing the transport damage. Required '
             'before the stock of a Transportation Issue is processed.',
    )
    stock_processed = fields.Boolean(
        string='Stock Processed',
        readonly=True,
        copy=False,
        tracking=True,
        help='The complained stock has been moved according to the cause.',
    )
    stock_picking_ids = fields.Many2many(
        comodel_name='stock.picking',
        relation='pharma_complaint_stock_picking_rel',
        column1='complaint_id',
        column2='picking_id',
        string='Complaint Transfers',
        readonly=True,
        copy=False,
        help='Transfers that moved the complained stock.',
    )
    stock_picking_count = fields.Integer(
        string='Transfers',
        compute='_compute_stock_picking_count',
    )
    recall_id = fields.Many2one(
        comodel_name='pharma.recall',
        string='Recall',
        readonly=True,
        copy=False,
        index=True,
        ondelete='set null',
        tracking=True,
        help='Recall raised because of repeated complaints on this product.',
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

    @api.depends('stock_picking_ids')
    def _compute_stock_picking_count(self):
        for rec in self:
            rec.stock_picking_count = len(rec.stock_picking_ids)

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
        return self._pharma_recalled_warning(
            'lot_id' if self.lot_id in recalled_lots(self.env)
            and not self.picking_id.pharma_in_recall else 'picking_id')

    def _pharma_recalled_target(self):
        """The recalled batch, else the recalled delivery, of this complaint."""
        if self.lot_id and self.lot_id in recalled_lots(self.env):
            return self.lot_id
        if self.picking_id:
            self.picking_id.invalidate_recordset(['pharma_in_recall'])
        if self.picking_id and self.picking_id.pharma_in_recall:
            return self.picking_id
        return False

    def _pharma_recalled_message(self):
        target = self._pharma_recalled_target()
        recall = self.env['pharma.recall.batch'].sudo().search([
            ('lot_id', 'in', (target if target._name == 'stock.lot'
                              else target.move_line_ids.lot_id).ids),
        ] + DISPOSED_RECALL_DOMAIN, limit=1).recall_id
        return self.env._(
            "%(target)s has already been recalled (%(recall)s) and its stock sent to "
            "disposal: no complaint is needed for it.",
            target=target.display_name, recall=recall.name)

    def _pharma_recalled_warning(self, field):
        """Alert shown when a recalled delivery or batch is picked; the
        selection is cleared."""
        if self.recall_id or not self._pharma_recalled_target():
            return None
        message = self._pharma_recalled_message()
        if field == 'picking_id':
            self.update({'picking_id': False, 'partner_id': False,
                         'product_id': False, 'lot_id': False})
        else:
            self[field] = False
        return {'warning': {'title': self.env._("Already recalled"), 'message': message}}

    @api.onchange('lot_id')
    def _onchange_lot_id_recalled(self):
        return self._pharma_recalled_warning('lot_id')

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

    @api.constrains('cause', 'customer_cause', 'state')
    def _check_customer_cause(self):
        """An Other cause is specific to the customer and must be described."""
        for rec in self:
            if rec.cause == 'other' \
                    and not (rec.customer_cause or '').strip():
                raise ValidationError(self.env._(
                    "Describe the customer-specific cause of complaint %s.", rec.name))

    @api.depends('picking_id', 'product_id', 'lot_id')
    def _compute_delivered_qty(self):
        for rec in self:
            lines = rec.picking_id.move_line_ids.filtered(
                lambda l: l.product_id == rec.product_id
                and (not rec.lot_id or l.lot_id == rec.lot_id))
            rec.delivered_qty = sum(
                l.uom_id._compute_quantity(l.quantity, l.product_id.uom_id) for l in lines)

    @api.constrains('quantity', 'picking_id', 'product_id', 'lot_id')
    def _check_quantity(self):
        """The complained quantity cannot exceed what was delivered."""
        for rec in self:
            if rec.quantity < 0:
                raise ValidationError(self.env._("The complained quantity cannot be negative."))
            if rec.quantity and rec.picking_id and rec.product_id \
                    and rec.product_id.uom_id.compare(rec.quantity, rec.delivered_qty) > 0:
                raise ValidationError(self.env._(
                    "The complained quantity (%(qty)s) of complaint %(name)s is more than "
                    "the %(delivered)s %(what)s delivered on %(picking)s.",
                    qty=rec.quantity, name=rec.name, delivered=rec.delivered_qty,
                    what=rec.lot_id and self.env._("of batch %s", rec.lot_id.name)
                    or rec.product_id.display_name,
                    picking=rec.picking_id.name))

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
            if not rec.recall_id and rec._pharma_recalled_target():
                raise ValidationError(rec._pharma_recalled_message())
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
        records._pharma_check_repeat_complaints()
        return records

    def write(self, vals):
        """Monitor ADR changes to trigger PV alerts; workflow fields are set
        by the workflow only; a cause or product change may raise a recall."""
        if WORKFLOW_FIELDS & set(vals) and not is_internal_write():
            raise UserError(self.env._(
                "The stock processing and recall of a complaint "
                "are set by its workflow buttons."))
        res = super().write(vals)
        if vals.get('is_adr'):
            for rec in self:
                rec._notify_pharmacovigilance()
        if {'cause', 'product_id', 'lot_id', 'received_date'} & set(vals):
            self._pharma_check_repeat_complaints()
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
            if not rec.cause:
                raise UserError(self.env._(
                    "Select the cause of complaint %s before starting the review.", rec.name))
            rec.state = 'in_review'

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
            if not (rec.closure_justification and rec.closure_justification.strip()):
                raise ValidationError(self.env._(
                    "Closure Gate: Complaint %s cannot be closed without an explicit "
                    "Closure Justification.",
                    rec.name,
                ))
            stock_issue = rec._pharma_stock_closure_issue()
            if stock_issue:
                raise ValidationError(stock_issue)
            if not rec.reply_date:
                rec._dispatch_reply_email()
            rec.state = 'closed'
            rec.message_post(body=self.env._(
                "Complaint formally closed by %s.", self.env.user.name
            ))

    # ------------------------------------------------------------------
    # Cause handling
    # ------------------------------------------------------------------
    def _pharma_stock_closure_issue(self):
        """Why the complaint cannot be closed yet because of its stock, if so."""
        self.ensure_one()
        if self.recall_id or self.cause in (False, 'other') or self.stock_processed:
            return False
        return self.env._(
            "Complaint %s: process the complained stock (Process Stock) before closing.",
            self.name)

    def _pharma_check_qa(self, message):
        self._check_pharma_group('pharmaceutical_base.group_pharma_role_qa', message)

    def _pharma_cause_destination(self):
        """Where the complained stock goes for this cause."""
        self.ensure_one()
        warehouse = company_warehouse(self.env, self.company_id, self.picking_id)
        return warehouse.sudo()._get_or_create_dispose_location()

    def action_process_stock(self):
        """QA moves the complained stock according to the cause."""
        self.ensure_one()
        self._pharma_check_qa(self.env._("Only QA can process the stock of a complaint."))
        if self.state != 'in_review':
            raise UserError(self.env._("Only a complaint in review can process its stock."))
        if self.stock_processed:
            raise UserError(self.env._("The stock of this complaint is already processed."))
        if self.recall_id:
            raise UserError(self.env._(
                "The stock is handled by recall %s.", self.recall_id.name))
        if self.cause in (False, 'other'):
            raise UserError(self.env._(
                "A customer-specific complaint has no stock to process."))
        if self.cause == 'transport' and not self.transport_proof:
            raise UserError(self.env._(
                "Attach the customer's photo of the transport damage first."))
        if not (self.picking_id and self.lot_id):
            raise UserError(self.env._("Select the delivery order and batch first."))
        if self.quantity <= 0:
            raise UserError(self.env._("Enter the complained quantity."))
        dest = self._pharma_cause_destination()
        warehouse = company_warehouse(self.env, self.company_id, self.picking_id)
        pickings = transfer_lot(
            self.env, self.lot_id, self.quantity,
            self.env.ref('stock.stock_location_customers'), dest,
            picking_type(self.env, warehouse, 'incoming'), self.name, self.partner_id)
        with internal_write():
            self.write({'stock_processed': True,
                        'stock_picking_ids': [(4, p.id) for p in pickings]})
        body = self.env._(
            "Complained stock moved to %(dest)s: %(pickings)s.",
            dest=dest.display_name, pickings=', '.join(pickings.mapped('name')))
        self.message_post(body=body)

    def action_view_stock_pickings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Complaint Transfers'),
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.stock_picking_ids.ids)],
        }

    def action_view_recall(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Recall'),
            'res_model': 'pharma.recall',
            'res_id': self.recall_id.id,
            'view_mode': 'form',
        }

    # ------------------------------------------------------------------
    # Repeated complaints raise a recall
    # ------------------------------------------------------------------
    def _pharma_check_repeat_complaints(self):
        """Enough complaints on one product within the configured days
        raise a draft recall carrying their batches and cause; later ones
        join the open recall."""
        candidates = self.filtered(
            lambda c: c.product_id and c.cause and c.cause != 'other' and not c.recall_id)
        Complaint = self.sudo()
        Recall = self.env['pharma.recall'].sudo()
        for (company, product), _group in candidates.grouped(
                lambda c: (c.company_id, c.product_id)).items():
            threshold = company.pharma_complaint_recall_threshold
            if threshold <= 0:
                continue
            since = fields.Date.today() - timedelta(days=company.pharma_complaint_recall_days or 30)
            complaints = Complaint.search([
                ('company_id', '=', company.id),
                ('product_id', '=', product.id),
                ('cause', 'not in', [False, 'other']),
                ('received_date', '>=', since),
                ('recall_id', '=', False),
            ])
            recall = Recall.search([
                ('company_id', '=', company.id),
                ('state', 'not in', ('closed', 'not_required', 'cancelled')),
                '|', ('complaint_ids.product_id', '=', product.id),
                ('batch_ids.lot_id.product_id', '=', product.id),
            ], limit=1)
            if not recall:
                if len(complaints) < threshold:
                    continue
                recall = Recall.create(complaints._pharma_recall_vals(company, product))
                recall.message_post(body=self.env._(
                    "Raised automatically: %(count)s complaints on %(product)s within "
                    "%(days)s days.", count=len(complaints), product=product.display_name,
                    days=company.pharma_complaint_recall_days or 30))
            else:
                new_lots = complaints.lot_id - recall.batch_ids.lot_id
                if new_lots and recall.state == 'draft':
                    recall.batch_ids = [(0, 0, {'lot_id': lot.id}) for lot in new_lots]
            with internal_write():
                complaints.recall_id = recall
            for complaint in complaints:
                complaint.message_post(body=self.env._(
                    "Linked to recall %s raised for repeated complaints.", recall.name))

    def _pharma_recall_vals(self, company, product):
        """Draft recall for these complaints on ``product``."""
        causes = self.mapped('cause')
        cause = max(set(causes), key=causes.count)
        severity = self.mapped('classification')
        recall_class = 'class_1' if 'critical' in severity \
            else 'class_2' if 'major' in severity else 'class_3'
        return {
            'company_id': company.id,
            'cause': cause,
            'recall_class': recall_class,
            'reason': self.env._(
                "Repeated customer complaints on %(product)s: %(refs)s.",
                product=product.display_name, refs=', '.join(self.mapped('name'))),
            'batch_ids': [(0, 0, {'lot_id': lot.id}) for lot in self.lot_id],
        }
