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
from odoo import fields, models


class SittingSchedule(models.Model):
    """ Sitting Schedule for pets """
    _name = 'sitting.schedule'
    _description = 'Sitting Schedule'

    name = fields.Char(string='Name', required=True, default='Pet Sitting Schedule',
                       help="Name of the schedule")
    number_id = fields.Many2one('sale.order', string='Sale Order',
                                help='Sale order reference')
    date_start = fields.Datetime(string='Start Date', required=True,
                                 help='Start date and time of sitting schedule')
    end_date = fields.Datetime(string='End Date', required=True,
                               help='End date and time of sitting schedule')
    attendees_ids = fields.Many2many('hr.employee',
                                     domain="[('is_walker_sitters', '=', True)]",
                                     string='Attendees',
                                     help="The attendees of the sitting schedule")
    pet_info_ids = fields.One2many('pet.info',
                                   'info_pet_id', string='Pet Information',
                                   help='Information regarding the pets')
    service_ids = fields.One2many('pet.service',
                                  'service_pet_id',
                                  string='Services', help='Service information')
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company,
                                 help='Company of the schedule')


class PetInfo(models.Model):
    """ Information of pets in sitting schedule """
    _name = 'pet.info'
    _description = 'Pet Information'

    info_pet_id = fields.Many2one('sitting.schedule', string='Sitting Schedule',
                                  ondelete='cascade',
                                  help='Pet Sitting schedule')
    num = fields.Many2one('product.product', domain="[('is_pet', '=', True)]",
                          string='Pet', help='Pet name')
    pet_num = fields.Char(related='num.pet_seq', string='Reference',
                          help='Pet reference')
    name = fields.Char(related='num.name', string='Name', help='Name of the Pet')
    age = fields.Float(related='num.age', string='Age', help='Pet age')
    sex = fields.Selection(related='num.sex', string='Sex', help='Sex of the pet')
    pet_type_id = fields.Many2one('pet.type', related='num.pet_type_id',
                                  string='Pet Type', help='Type of the pet')
    color = fields.Char(related='num.color', string='Color', help='Pets color')
    stay = fields.Char(related='num.stay', string='Stay', help='Pet stay')
    customer = fields.Many2one('res.partner', string='Customer',
                               help='Owner of the pet')


class PetService(models.Model):
    """ Pet Services in sitting schedule """
    _name = 'pet.service'
    _description = 'Pet Service'

    service_pet_id = fields.Many2one('sitting.schedule', string='Service Pet',
                                     ondelete='cascade',
                                     help='Pet service schedule')
    name = fields.Many2one('product.product',
                           domain="[('is_pet_service', '=', True)]",
                           string='Name', help='Pet service name')
    cost = fields.Float(related='name.standard_price', string='Cost',
                        help='Cost of the service')
    sale_price = fields.Float(related='name.list_price', string='Price',
                              help='Price of service')
