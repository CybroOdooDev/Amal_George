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
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class PharmaRecall(models.Model):
    """Pharmaceutical product recall governance."""
    _name = 'pharma.recall'
    _description = 'Pharma Product Recall'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'pharma.workflow.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='Recall Reference',
        default='New',
        copy=False,
        readonly=True,
        index=True,
        tracking=True,
        help='Unique sequence identifier for the product recall operation.',
    )
    reason = fields.Text(
        string='Recall Reason / Justification',
        required=True,
        tracking=True,
        help='Technical or medical rationale for initiating the product recall.',
    )
    recall_class = fields.Selection(
        selection=[
            ('class_1', 'Class I (Life-Threatening / Serious)'),
            ('class_2', 'Class II (Temporary / Medically Reversible)'),
            ('class_3', 'Class III (Unlikely to Cause Adverse Health Consequences)'),
        ],
        string='Recall Classification',
        default='class_2',
        required=True,
        index=True,
        tracking=True,
        help='Regulatory severity classification of the recall.',
    )
    recall_level = fields.Selection(
        selection=[
            ('distributor', 'Wholesale / Distributor Level'),
            ('retailer', 'Hospital / Pharmacy / Retailer Level'),
            ('patient', 'Consumer / Patient Level'),
        ],
        string='Recall Depth / Level',
        default='distributor',
        required=True,
        index=True,
        tracking=True,
        help='Depth of supply chain to which the recall notice extends.',
    )
    regulator_notification_date = fields.Date(
        string='Regulatory Notification Date',
        tracking=True,
        help='Date health authority was officially notified.',
    )
    regulator_reference = fields.Char(
        string='Regulatory Dossier / Reference',
        tracking=True,
        help='Official case or reference number issued by the regulatory health authority.',
    )
    regulator_attachment = fields.Binary(
        string='Regulator Notice Attachment',
        attachment=True,
        help='Official notification letter or directive received from the health authority.',
    )
    regulator_filename = fields.Char(
        string='Regulator Notice Filename',
        help='Filename of the regulatory directive attachment.',
    )
    mock_reconciled_percentage = fields.Float(
        string='Reconciled (%)',
        digits=(12, 2),
        compute='_compute_mock_reconciled_percentage',
        store=True,
        help='Percentage of delivered quantity accounted for or recovered.',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('initiated', 'Initiated'),
            ('notifying', 'Notifying Customers'),
            ('recovering', 'Stock Recovery'),
            ('reconciling', 'Reconciliation'),
            ('completed', 'Completed & QA Closed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
        index=True,
        tracking=True,
        help='Current operational stage of the recall procedure.',
    )
    batch_ids = fields.One2many(
        comodel_name='pharma.recall.batch',
        inverse_name='recall_id',
        string='Batches in Scope',
        copy=True,
        help='Batches and products targeted for recall.',
    )
    customer_ids = fields.One2many(
        comodel_name='pharma.recall.customer',
        inverse_name='recall_id',
        string='Customer Traceability & Reconciliation',
        copy=True,
        help='List of customers who received the recalled batches with their recovery progress.',
    )
    deviation_id = fields.Many2one(
        comodel_name='pharma.deviation',
        string='Linked Deviation',
        readonly=True,
        copy=False,
        ondelete='set null',
        tracking=True,
        help='Quality deviation opened to investigate root cause of this recall.',
    )
    withdrawal_id = fields.Many2one(
        comodel_name='pharma.retention.withdrawal',
        string='Retention Sample Withdrawal',
        readonly=True,
        copy=False,
        ondelete='set null',
        tracking=True,
        help='Reserve sample withdrawn for testing/investigation.',
    )
    qa_closed_by = fields.Many2one(
        comodel_name='res.users',
        string='QA Closure By',
        readonly=True,
        copy=False,
        ondelete='set null',
        tracking=True,
        help='QA officer who reviewed reconciliation and signed off on recall closure.',
    )
    qa_closed_on = fields.Datetime(
        string='QA Closure Date',
        readonly=True,
        copy=False,
        tracking=True,
        help='Timestamp of QA sign-off and closure.',
    )
    suggested_batches_note = fields.Text(
        string='Genealogy Suggestions',
        readonly=True,
        copy=False,
        help='Sibling batches sharing common raw material lots identified via batch genealogy.',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
        help='Company conducting the recall operation.',
    )

    @api.depends(
        'customer_ids.delivered_qty',
        'customer_ids.recovered_qty',
        'customer_ids.unaccounted_qty',
    )
    def _compute_mock_reconciled_percentage(self):
        """Compute reconciliation percentage across customers."""
        for rec in self:
            total_delivered = sum(rec.customer_ids.mapped('delivered_qty'))
            total_recovered = sum(rec.customer_ids.mapped('recovered_qty'))
            if total_delivered > 0:
                rec.mock_reconciled_percentage = min(
                    100.0, (total_recovered / total_delivered) * 100.0
                )
            else:
                rec.mock_reconciled_percentage = 100.0 if rec.customer_ids else 0.0

    @api.model_create_multi
    def create(self, vals_list):
        """Assign sequential reference number."""
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('pharma.recall') or 'New'
        return super().create(vals_list)

    def action_populate_customer_list(self):
        """Build the customer list from batch delivery history (done outgoing move lines),
        accounting for stock already reconciled in prior completed recalls or returns.
        """
        self.ensure_one()
        if not self.batch_ids:
            raise UserError(self.env._("Define at least one batch in scope first."))

        lots = self.batch_ids.mapped('lot_id')
        outgoing_lines = self.env['stock.move.line'].search([
            ('lot_id', 'in', lots.ids),
            ('state', '=', 'done'),
            ('location_dest_id.usage', '=', 'customer'),
            ('location_id.usage', '!=', 'customer'),
        ])
        if not outgoing_lines:
            self.message_post(body=self.env._(
                "No done delivery shipments found for the specified batches."
            ))
            return

        # Group gross delivered quantities by partner and lot
        customer_map = {}
        for sml in outgoing_lines:
            partner = sml.picking_id.partner_id
            if not partner:
                continue
            key = (partner.id, sml.lot_id.id)
            customer_map[key] = customer_map.get(key, 0.0) + (sml.quantity or 0.0)

        # Query previously reconciled quantities across completed recalls.
        # A batch is reconciled if recovered or unaccounted with QA explanation.
        prior_recall_lines = self.env['pharma.recall.customer'].search([
            ('recall_id.state', '=', 'completed'),
            ('recall_id', '!=', self.id),
            ('lot_id', 'in', lots.ids),
        ])
        prior_reconciled_map = {}
        for prl in prior_recall_lines:
            key = (prl.partner_id.id, prl.lot_id.id)
            # Recovered stock + justified unaccounted stock
            reconciled_amount = (prl.recovered_qty or 0.0)
            if prl.unaccounted_explanation:
                reconciled_amount += (prl.unaccounted_qty or 0.0)
            prior_reconciled_map[key] = prior_reconciled_map.get(key, 0.0) + reconciled_amount

        # Subtract completed customer returns from delivered quantities per partner and lot
        prior_return_lines = self.env['stock.move.line'].search([
            ('lot_id', 'in', lots.ids),
            ('state', '=', 'done'),
            ('location_id.usage', '=', 'customer'),
            ('location_dest_id.usage', '!=', 'customer'),
        ])
        for prt in prior_return_lines:
            partner = prt.picking_id.partner_id
            if not partner:
                continue
            key = (partner.id, prt.lot_id.id)
            if key in customer_map:
                customer_map[key] = max(0.0, customer_map[key] - (prt.quantity or 0.0))

        existing_keys = {(c.partner_id.id, c.lot_id.id) for c in self.customer_ids}
        new_lines = []
        for (partner_id, lot_id), gross_qty in customer_map.items():
            if (partner_id, lot_id) not in existing_keys:
                prior_reconciled = prior_reconciled_map.get((partner_id, lot_id), 0.0)
                net_in_market = max(0.0, gross_qty - prior_reconciled)

                line_vals = {
                    'partner_id': partner_id,
                    'lot_id': lot_id,
                    'gross_delivered_qty': gross_qty,
                    'previously_recovered_qty': prior_reconciled,
                    'delivered_qty': net_in_market,
                }

                if net_in_market <= 0.0:
                    line_vals.update({
                        'acknowledgement_status': 'already_reconciled',
                        'unaccounted_explanation': self.env._(
                            "Fully reconciled in prior completed recall(s) or return(s) "
                            "(Gross: %s, Prior Reconciled: %s).",
                            gross_qty, prior_reconciled
                        ),
                    })
                else:
                    line_vals.update({
                        'acknowledgement_status': 'pending',
                    })

                new_lines.append((0, 0, line_vals))

        if new_lines:
            self.write({'customer_ids': new_lines})
            self.message_post(body=self.env._(
                "Auto-populated %d customer distribution lines from batch delivery history.",
                len(new_lines),
            ))

    def action_suggest_related_batches(self):
        """Use batch genealogy to find sibling batches sharing raw materials."""
        self.ensure_one()
        lots = self.batch_ids.mapped('lot_id')
        if not lots:
            raise UserError(self.env._(
                "Add at least one batch in scope before searching genealogy."
            ))

        # Find raw material lots consumed in producing these lots
        consumed_lots = lots.mapped('consumed_lot_ids')
        if not consumed_lots:
            # Query stock move lines of production if genealogy compute was not run
            mo_lines = self.env['stock.move.line'].search([
                ('lot_id', 'in', lots.ids),
                '|', ('production_id', '!=', False), ('move_id.production_id', '!=', False)
            ])
            productions = (
                mo_lines.mapped('production_id')
                | mo_lines.mapped('move_id.production_id')
            )
            raw_lines = self.env['stock.move.line'].search([
                ('move_id.raw_material_production_id', 'in', productions.ids),
                ('lot_id', '!=', False)
            ])
            consumed_lots = raw_lines.mapped('lot_id')

        if not consumed_lots:
            self.suggested_batches_note = self.env._(
                "No common raw material lots identified for the selected batches."
            )
            return

        # Find other productions consuming these raw material lots
        other_raw_sml = self.env['stock.move.line'].search([
            ('lot_id', 'in', consumed_lots.ids),
            '|', ('production_id', '!=', False), ('move_id.production_id', '!=', False)
        ])
        other_productions = (
            other_raw_sml.mapped('production_id')
            | other_raw_sml.mapped('move_id.production_id')
        )
        sibling_lots = other_productions.mapped('lot_producing_ids') - lots

        if sibling_lots:
            names = ', '.join(f"[{l.name}] {l.product_id.display_name}" for l in sibling_lots)
            self.suggested_batches_note = self.env._(
                "Genealogy Search: The following finished batches share raw material lots (%s) "
                "with the recalled batches. QA may review and add them:\n%s",
                ', '.join(consumed_lots.mapped('name')), names
            )
        else:
            self.suggested_batches_note = self.env._(
                "No sibling finished batches found sharing raw materials %s.",
                ', '.join(consumed_lots.mapped('name')),
            )

    def action_initiate(self):
        """Initiate product recall."""
        self.ensure_one()
        self._check_pharma_group(
            'pharmaceutical_base.group_pharma_role_qa',
            self.env._("Only QA can initiate a product recall."),
        )
        if not self.batch_ids:
            raise UserError(self.env._(
                "Specify at least one batch in scope before initiating recall."
            ))

        # Build customer distribution list if empty
        if not self.customer_ids:
            self.action_populate_customer_list()

        # 1. Update every batch lot_status to 'recalled' via the QA-only method
        for batch_line in self.batch_ids:
            batch_line.lot_id.sudo().action_recall_lot()

        # 2. Raise Deviation with stage 'recall'
        first_lot = self.batch_ids[:1].lot_id
        deviation = self.env['pharma.deviation'].sudo().create({
            'stage': 'recall',
            'classification': 'critical',
            'lot_id': first_lot.id if first_lot else False,
            'description': self.env._(
                "PRODUCT RECALL INITIATED (%s): %s", self.name, self.reason
            ),
        })
        self.deviation_id = deviation
        self.state = 'initiated'
        self.message_post(body=self.env._(
            "PRODUCT RECALL INITIATED: Batches moved to RECALLED status. "
            "Quality Deviation %s opened.",
            deviation.name,
        ))

    def action_send_notifications(self):
        """Dispatch recall communication to affected customers via email."""
        self.ensure_one()
        now = fields.Datetime.now()
        template = self.env.ref(
            'pharma_returns_recall.mail_template_recall_notification',
            raise_if_not_found=False,
        )

        for cust in self.customer_ids:
            if not cust.notified_date:
                cust.notified_date = now
            if template and cust.partner_id.email:
                try:
                    template.send_mail(cust.id, force_send=True)
                except Exception:  # pylint: disable=broad-exception-caught
                    _logger.warning(
                        "Failed to send recall notification to %s for %s",
                        cust.partner_id.email,
                        self.name,
                        exc_info=True,
                    )

        self.state = 'notifying'
        self.message_post(body=self.env._(
            "Recall notifications dispatched by email to all %d affected customers.",
            len(self.customer_ids),
        ))

    def action_start_recovery(self):
        """Move recall to Stock Recovery phase."""
        for rec in self:
            rec.state = 'recovering'

    def action_start_reconciliation(self):
        """Move recall to Reconciliation phase."""
        for rec in self:
            rec.state = 'reconciling'

    def action_close_recall(self):
        """Formal QA completion gate for product recall."""
        self.ensure_one()
        self._check_pharma_group(
            'pharmaceutical_base.group_pharma_role_qa',
            self.env._("Only QA can complete and close a product recall."),
        )

        # 1. Check all customer notifications are acknowledged
        unacknowledged = self.customer_ids.filtered(lambda c: c.acknowledgement_status == 'pending')
        if unacknowledged:
            raise ValidationError(self.env._(
                "Completion Gate: %d customer(s) have not acknowledged the recall notice. "
                "All customer communications must be acknowledged before closure.",
                len(unacknowledged)
            ))

        # 2. Check reconciliation: unaccounted qty must be explained
        unexplained = self.customer_ids.filtered(
            lambda c: c.unaccounted_qty > 0
            and not (c.unaccounted_explanation and c.unaccounted_explanation.strip())
        )
        if unexplained:
            names = ', '.join(unexplained.mapped('partner_id.name'))
            raise ValidationError(self.env._(
                "Completion Gate: Unaccounted stock remains for customers (%s) without a "
                "mandatory written explanation. Every discrepancy must be justified.",
                names
            ))

        self.write({
            'qa_closed_by': self.env.user.id,
            'qa_closed_on': fields.Datetime.now(),
            'state': 'completed',
        })
        self.message_post(body=self.env._(
            "Product Recall successfully completed and closed with QA sign-off by %s.",
            self.env.user.name,
        ))

    def action_withdraw_retention_sample(self):
        """Withdraw retention reserve sample with purpose Recall."""
        self.ensure_one()
        lots = self.batch_ids.mapped('lot_id')
        if not lots:
            raise UserError(self.env._("No batches in scope."))
        samples = self.env['pharma.retention.sample'].search([
            ('lot_id', 'in', lots.ids),
            ('state', '=', 'retained'),
        ], limit=1)
        if not samples:
            raise UserError(self.env._("No retained reserve sample found for recalled batches."))

        withdrawal = self.env['pharma.retention.withdrawal'].sudo().create({
            'sample_id': samples.id,
            'purpose': 'recall',
            'quantity': 1.0,
            'date': fields.Date.today(),
            'reason': self.env._("Withdrawn for Product Recall %s investigation.", self.name),
            'reference': self.name,
            'owner_id': self.env.user.id,
        })
        self.withdrawal_id = withdrawal
        self.message_post(body=self.env._(
            'Retention sample withdrawn from %s for recall retesting.', samples.name
        ))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Retention Withdrawal'),
            'res_model': 'pharma.retention.withdrawal',
            'res_id': withdrawal.id,
            'view_mode': 'form',
        }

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

    def action_view_withdrawal(self):
        """Open the linked retention withdrawal record."""
        self.ensure_one()
        if not self.withdrawal_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Sample Withdrawal'),
            'res_model': 'pharma.retention.withdrawal',
            'res_id': self.withdrawal_id.id,
            'view_mode': 'form',
        }

