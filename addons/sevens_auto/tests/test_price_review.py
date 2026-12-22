# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

REVIEW = ["sevens_auto.activity_type_price_review"]


@tagged("post_install", "-at_install")
class TestPriceReview(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.context_today(cls.env["sevens.vehicle"])
        cls.make = cls.env["sevens.vehicle.make"].create({"name": "Test Make"})
        cls.model = cls.env["sevens.vehicle.model"].create({"name": "Test Model", "make_id": cls.make.id})
        cls.env["sevens.market.benchmark"].create({
            "model_id": cls.model.id, "yearly_loss": 12.0,
            "price_ids": [
                fields.Command.create({"condition": "used", "age": 2, "price": 100000, "ads": 9}),
                fields.Command.create({"condition": "new", "age": 2, "price": 140000, "ads": 4}),
            ],
        })
        cls.manager = new_test_user(cls.env, "t_manager", "base.group_user,sevens_auto.group_sevens_manager")
        cls.agent = new_test_user(cls.env, "t_agent", "base.group_user,sevens_auto.group_sevens_agent")
        cls.branch = cls.env["sevens.branch"].create(
            {"name": "Test Branch", "code": "TST", "manager_id": cls.manager.id})

    def car(self, days=10, asking=100000, cost=80000, **vals):
        self.count = getattr(self, "count", 0) + 1
        return self.env["sevens.vehicle"].create({
            "name": "TEST/%s" % self.count, "vin": "TESTVN%011d" % self.count,
            "make_id": self.make.id, "model_id": self.model.id, "model_year": self.today.year - 2,
            "branch_id": self.branch.id, "purchase_date": self.today - timedelta(days=days),
            "purchase_cost": cost, "asking_price": asking, "state": "in_stock", **vals,
        })

    def check(self, car, price, advice):
        self.assertEqual((car.suggested_price, car.price_advice), (price, advice))

    def test_suggestion_follows_days_in_stock(self):
        self.check(self.car(days=60, asking=110000), 100000, "lower")
        self.check(self.car(days=61, asking=110000), 97000, "lower")
        self.check(self.car(days=120, asking=110000), 97000, "lower")
        self.check(self.car(days=121, asking=110000), 94000, "lower")

    def test_fresh_car_can_go_up_but_old_car_cannot(self):
        self.check(self.car(days=10, asking=85000), 100000, "raise")
        self.check(self.car(days=90, asking=85000), 85000, "fine")

    def test_never_below_cost(self):
        self.check(self.car(days=130, asking=120000, cost=98450), 98500, "cost")

    def test_condition_and_missing_market(self):
        self.assertEqual(self.car(condition="certified").market_price, 100000)
        self.assertEqual(self.car(condition="new").market_price, 140000)
        self.check(self.car(model_year=self.today.year - 9), 0, "none")

    def test_apply_is_stable_and_for_managers_only(self):
        car = self.car(days=70, asking=110000)
        with self.assertRaises(AccessError):
            car.with_user(self.agent).action_apply_suggested_price()
        car.with_user(self.manager).action_apply_suggested_price()
        self.assertEqual(car.asking_price, 97000)
        self.check(car, 97000, "fine")   # a second look does not cut the price again

    def test_reminder_once_per_limit(self):
        cron = self.env["sevens.vehicle"]._cron_price_review
        young, old = self.car(days=60), self.car(days=61, asking=110000)
        reserved = self.car(days=200, state="reserved")
        cron()
        cron()
        self.assertFalse(young.activity_search(REVIEW) or reserved.activity_search(REVIEW))
        reminder = old.activity_search(REVIEW)
        self.assertEqual(len(reminder), 1)
        self.assertEqual(reminder.user_id, self.manager)
        self.assertIn("97,000", reminder.note)
        # done at 60 days, asked again at 120
        old.with_user(self.manager).asking_price = 99000
        self.assertFalse(old.activity_search(REVIEW))
        cron()
        self.assertFalse(old.activity_search(REVIEW))
        old.purchase_date = self.today - timedelta(days=121)
        cron()
        self.assertEqual(len(old.activity_search(REVIEW)), 1)

    def test_reservation_closes_the_reminder(self):
        car = self.car(days=80)
        self.env["sevens.vehicle"]._cron_price_review()
        car.with_user(self.agent).action_reserve()
        self.assertFalse(car.activity_search(REVIEW))
        car.action_back_to_stock()
        self.env["sevens.vehicle"]._cron_price_review()
        self.assertEqual(len(car.activity_search(REVIEW)), 1)
