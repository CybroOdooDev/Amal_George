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
#############################################################################
from datetime import date, datetime, timedelta
from unittest.mock import patch
from odoo.tests import common, tagged, new_test_user
from odoo.exceptions import UserError


@tagged('post_install', '-at_install')
class TestPetShopWorkflow(common.TransactionCase):
    """ Test case covering the entire pet shop management workflow """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Pet Customer Test',
            'email': 'petcustomer@test.com',
        })
        cls.pet_type = cls.env['pet.type'].create({
            'name': 'Golden Retriever',
        })
        cls.walker = cls.env['hr.employee'].create({
            'name': 'Walker Alice',
            'is_walker_sitters': True,
        })
        cls.vet = cls.env['hr.employee'].create({
            'name': 'Dr. Bob Veterinarian',
            'is_veterinarian': True,
        })

    def test_01_pet_creation_and_age_computation(self):
        """ Test pet creation, sequence generation, age calculation, and vaccines """
        dob = date.today() - timedelta(days=735)  # approx 2 years
        pet = self.env['product.product'].create({
            'name': 'Max',
            'is_pet': True,
            'dob': dob,
            'pet_type_id': self.pet_type.id,
            'partner_id': self.partner.id,
            'color': 'Golden',
            'stay': 'Permanent',
        })
        self.assertNotEqual(pet.pet_seq, 'New')
        self.assertEqual(pet.age, 2.0)
        self.assertGreaterEqual(pet.month, 24)

        # Add vaccination
        vaccine = self.env['pet.vaccines'].create({
            'pet_vaccine_id': pet.id,
            'vaccine_name': 'Rabies Vaccine',
            'date': date.today(),
            'date_exp': date.today() + timedelta(days=365),
            'veterinarian_id': self.vet.id,
        })
        self.assertIn(vaccine, pet.pet_vaccines_ids)

    def test_02_sale_order_from_pet_and_service(self):
        """ Test creating sale orders from pet product and service product """
        pet = self.env['product.product'].create({
            'name': 'Bella',
            'is_pet': True,
            'partner_id': self.partner.id,
            'list_price': 500.0,
        })
        # Stock is 0 -> UserError
        with self.assertRaises(UserError):
            pet.create_sale_order()

        # Simulate available stock
        with patch.object(type(pet), 'qty_available', new=5.0):
            action = pet.create_sale_order()
            self.assertEqual(action.get('res_model'), 'sale.order')
            sale_order = self.env['sale.order'].browse(action['res_id'])
            self.assertEqual(sale_order.partner_id, self.partner)
            self.assertEqual(len(sale_order.order_line), 1)
            self.assertEqual(sale_order.order_line.product_id, pet)
            self.assertEqual(sale_order.order_line.product_uom_qty, 1.0)
            self.assertEqual(sale_order.order_line.price_unit, 500.0)

        # Service product
        service = self.env['product.product'].create({
            'name': 'Pet Grooming',
            'is_pet_service': True,
            'type': 'service',
            'partner_id': self.partner.id,
            'list_price': 80.0,
        })
        svc_action = service.create_sale_order()
        svc_order = self.env['sale.order'].browse(svc_action['res_id'])
        self.assertEqual(svc_order.partner_id, self.partner)
        self.assertEqual(svc_order.order_line.product_id, service)
        self.assertEqual(svc_order.order_line.price_unit, 80.0)

    def test_03_sitting_schedule_wizard_and_assignment(self):
        """ Test the wizard workflow from sale order to persistent sitting schedule """
        pet = self.env['product.product'].create({
            'name': 'Rocky',
            'is_pet': True,
            'partner_id': self.partner.id,
            'list_price': 300.0,
        })
        service = self.env['product.product'].create({
            'name': 'Dog Sitting Full Day',
            'is_pet_service': True,
            'type': 'service',
            'partner_id': self.partner.id,
            'list_price': 120.0,
        })

        sale_order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': service.id,
                'name': service.name,
                'walker_sitting': self.walker.id,
                'product_uom_qty': 1.0,
                'price_unit': 120.0,
            })]
        })

        # Test wizard action context
        res = sale_order.pet_sitting()
        ctx = res.get('context', {})
        self.assertEqual(ctx.get('default_reference_id'), sale_order.id)
        self.assertEqual(ctx.get('default_walker_sitting_id'), self.walker.id)

        # Launch wizard and assign schedule
        start_time = datetime.now() + timedelta(days=1)
        end_time = start_time + timedelta(hours=3)
        wizard = self.env['pet.sitting.schedule'].create({
            'walker_sitting_id': self.walker.id,
            'schedule_description': 'Rocky Vacation Sitting',
            'reference_id': sale_order.id,
            'date_start': start_time,
            'end_date': end_time,
            'pet_info_ids': [(0, 0, {
                'num': pet.id,
                'customer': self.partner.id,
            })],
            'service_ids': [(0, 0, {
                'name': service.id,
            })],
        })

        assign_res = wizard.assign_sittings()
        self.assertEqual(assign_res.get('res_model'), 'sitting.schedule')
        schedule = self.env['sitting.schedule'].browse(assign_res['res_id'])

        # Verify persistent schedule properties
        self.assertEqual(schedule.name, 'Rocky Vacation Sitting')
        self.assertEqual(schedule.number_id, sale_order)
        self.assertIn(self.walker, schedule.attendees_ids)
        self.assertEqual(len(schedule.pet_info_ids), 1)
        self.assertEqual(schedule.pet_info_ids[0].num, pet)
        self.assertEqual(schedule.pet_info_ids[0].customer, self.partner)
        self.assertEqual(len(schedule.service_ids), 1)
        self.assertEqual(schedule.service_ids[0].name, service)

        # Verify sale order stat button action
        meetings_action = sale_order.action_return_meetings()
        self.assertEqual(meetings_action.get('res_model'), 'sitting.schedule')
        self.assertIn(('number_id', '=', sale_order.id), meetings_action.get('domain', []))


@tagged('post_install', '-at_install')
class TestPetShopPortalWorkflow(common.HttpCase):
    """ Test portal views for pets and sitting schedules """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.portal_user = new_test_user(
            cls.env,
            name='Portal User Tester',
            login='portal_pet_tester',
            email='portal_pet_tester@example.com',
            groups='base.group_portal',
        )
        cls.partner = cls.portal_user.partner_id
        cls.pet = cls.env['product.product'].create({
            'name': 'Portal Pup',
            'is_pet': True,
            'partner_id': cls.partner.id,
            'customer_id': cls.partner.id,
        })
        cls.schedule = cls.env['sitting.schedule'].create({
            'name': 'Portal Schedule',
            'date_start': datetime.now() + timedelta(days=2),
            'end_date': datetime.now() + timedelta(days=2, hours=2),
            'pet_info_ids': [(0, 0, {
                'num': cls.pet.id,
                'customer': cls.partner.id,
            })],
        })

    def test_00_portal_home(self):
        """ Test accessing portal home """
        self.authenticate('portal_pet_tester', 'portal_pet_tester')
        res = self.url_open('/my')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'/my/pets', res.content)
        self.assertIn(b'/my/sittings', res.content)

        # Test portal counters
        counters_res = self.make_jsonrpc_request(
            '/my/counters',
            {'counters': {'pets_count': 'client_category', 'sittings_count': 'client_category'}}
        )
        self.assertEqual(counters_res.get('pets_count'), 1)
        self.assertEqual(counters_res.get('sittings_count'), 1)

    def test_01_portal_my_pets_views(self):
        """ Test accessing portal pets list, detail page, and PDF report """
        self.authenticate('portal_pet_tester', 'portal_pet_tester')

        # Portal pets list
        res = self.url_open('/my/pets')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Portal Pup', res.content)

        # Portal pet detail
        detail_res = self.url_open(f'/my/pets/{self.pet.id}')
        self.assertEqual(detail_res.status_code, 200)
        self.assertIn(b'Portal Pup', detail_res.content)

        # Download report
        pdf_res = self.url_open(f'/my/pets/{self.pet.id}?report_type=pdf&download=true')
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res.headers.get('Content-Type'), 'application/pdf')

    def test_02_portal_my_sittings_views(self):
        """ Test accessing portal sittings list """
        self.authenticate('portal_pet_tester', 'portal_pet_tester')
        res = self.url_open('/my/sittings')
        self.assertEqual(res.status_code, 200)
        # Ensure breadcrumb is rendered exactly once (no duplicate breadcrumbs)
        self.assertEqual(res.content.count(b'Pet Sittings and Schedules'), 1)
