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
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
from odoo import fields, models, _


class PetSittingSchedule(models.TransientModel):
    """ Scheduling pet sittings wizard """
    _name = 'pet.sitting.schedule'
    _description = 'Pet Sitting Schedule Wizard'

    walker_sitting_id = fields.Many2one('hr.employee',
                                        domain="[('is_walker_sitters', '=', True)]",
                                        required=True, string="Walker",
                                        help='Walker/sitter of pets')
    schedule_description = fields.Char(string='Schedule Description',
                                       help='Description for schedule')
    attendees_ids = fields.One2many('attendees.pet',
                                    'attendee_id', string='Attendees',
                                    help='Attendees for the pet sitting schedules')
    date_start = fields.Datetime(string='Start Date', required=True,
                                 help='Starting date of scheduling')
    end_date = fields.Datetime(string='End Date', required=True,
                               help='Ending date of scheduling')
    reference_id = fields.Many2one('sale.order', string='Reference',
                                   help='Reference of the pet')
    pet_info_ids = fields.One2many('pet.sitting.schedule.pet', 'wizard_id',
                                   string='Pet Information',
                                   help='Information of the pet')
    service_ids = fields.One2many('pet.sitting.schedule.service', 'wizard_id',
                                  string='Service', help='Pet services')

    def assign_sittings(self):
        """ Assigning pet sittings from sale order """
        sale_order = self.reference_id
        description = self.schedule_description or (
            _('Pet Sitting - %s', sale_order.name) if sale_order else _('Pet Sitting')
        )
        attendees = [(4, self.walker_sitting_id.id)] if self.walker_sitting_id else []

        schedule_vals = {
            'name': description,
            'number_id': sale_order.id if sale_order else False,
            'date_start': self.date_start,
            'end_date': self.end_date,
            'attendees_ids': attendees,
            'pet_info_ids': [(0, 0, {
                'num': line.num.id,
                'customer': line.customer.id or (sale_order.partner_id.id if sale_order else False),
            }) for line in self.pet_info_ids],
            'service_ids': [(0, 0, {
                'name': line.name.id,
            }) for line in self.service_ids],
        }
        schedule = self.env['sitting.schedule'].create(schedule_vals)
        return {
            'name': _('Pet Sitting Schedule'),
            'type': 'ir.actions.act_window',
            'res_model': 'sitting.schedule',
            'res_id': schedule.id,
            'view_mode': 'form',
            'target': 'current',
        }


class PetSittingSchedulePet(models.TransientModel):
    """ Pet lines in the sitting wizard """
    _name = 'pet.sitting.schedule.pet'
    _description = 'Pet Sitting Schedule Wizard Pet Line'

    wizard_id = fields.Many2one('pet.sitting.schedule', string='Wizard', ondelete='cascade')
    num = fields.Many2one('product.product', domain="[('is_pet', '=', True)]",
                          string='Pet', help='Pet name')
    pet_num = fields.Char(related='num.pet_seq', string='Reference', help='Pet reference')
    name = fields.Char(related='num.name', string='Name', help='Name of the Pet')
    age = fields.Float(related='num.age', string='Age', help='Pet age')
    sex = fields.Selection(related='num.sex', string='Sex', help='Sex of the pet')
    pet_type_id = fields.Many2one('pet.type', related='num.pet_type_id',
                                  string='Pet Type', help='Type of the pet')
    color = fields.Char(related='num.color', string='Color', help='Pets color')
    stay = fields.Char(related='num.stay', string='Stay', help='Pet stay')
    customer = fields.Many2one('res.partner', string='Customer', help='Owner of the pet')


class PetSittingScheduleService(models.TransientModel):
    """ Service lines in the sitting wizard """
    _name = 'pet.sitting.schedule.service'
    _description = 'Pet Sitting Schedule Wizard Service Line'

    wizard_id = fields.Many2one('pet.sitting.schedule', string='Wizard', ondelete='cascade')
    name = fields.Many2one('product.product', domain="[('is_pet_service', '=', True)]",
                           string='Name', help='Pet service name')
    cost = fields.Float(related='name.standard_price', string='Cost', help='Cost of the service')
    sale_price = fields.Float(related='name.list_price', string='Price', help='Price of service')


class AttendeesPet(models.TransientModel):
    """ Attendees of pet sittings """
    _name = 'attendees.pet'
    _description = 'Attendees Pet'

    attendee_id = fields.Many2one('pet.sitting.schedule',
                                  string='Sitting Schedule',
                                  help='Pet Sitting Schedule')
    attendees_id = fields.Many2one('res.partner', required=True,
                                   string='Attendees',
                                   help='Attendees of the schedule')
    phone = fields.Char(related='attendees_id.phone', string='Phone',
                        help='Phone number of attendees')
    email = fields.Char(related='attendees_id.email', string='Email',
                        help='Email of attendees')
