import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Category, Order, OrderItem, Product


class AccountAndCheckoutTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='coffee-fan',
            email='coffee@example.com',
            password='strong-test-password-2026',
        )
        self.category = Category.objects.create(name='Кофе', slug='coffee')
        self.product = Product.objects.create(
            category=self.category,
            name='Капучино',
            description='Кофе с молоком',
            price=Decimal('320.00'),
            image='/static/images/cappuccino.jpg',
        )

    def test_registration_creates_user_and_logs_them_in(self):
        response = self.client.post(reverse('register'), {
            'username': 'new-customer',
            'email': 'new@example.com',
            'password1': 'very-strong-password-2026',
            'password2': 'very-strong-password-2026',
        })

        self.assertRedirects(response, reverse('catalog'))
        self.assertTrue(self.client.session.get('_auth_user_id'))
        self.assertTrue(get_user_model().objects.filter(email='new@example.com').exists())

    def test_login_and_logout(self):
        response = self.client.post(reverse('login'), {
            'username': 'coffee-fan',
            'password': 'strong-test-password-2026',
        })
        self.assertRedirects(response, reverse('catalog'))

        response = self.client.post(reverse('logout'))
        self.assertRedirects(response, reverse('catalog'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_checkout_requires_login(self):
        response = self.client.post(
            reverse('checkout'),
            data=json.dumps({'items': [{'product_id': self.product.pk, 'quantity': 1}]}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 401)
        self.assertFalse(Order.objects.exists())

    def test_multiple_orders_can_wait_for_payment(self):
        first = Order.objects.create(user=self.user, total=Decimal('320.00'))
        second = Order.objects.create(user=self.user, total=Decimal('320.00'))

        self.assertNotEqual(first.pk, second.pk)
        self.assertIsNone(first.payment_id)
        self.assertIsNone(second.payment_id)

    def test_catalog_exposes_account_links_and_checkout_endpoint(self):
        response = self.client.get(reverse('catalog'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('register'))
        self.assertContains(response, f'data-checkout-url="{reverse("checkout")}"')

    def test_catalog_product_price_is_rendered_as_javascript_number(self):
        response = self.client.get(reverse('catalog'))

        self.assertContains(response, f'data-price="{self.product.price}"')
        self.assertNotContains(response, 'data-price="320,00"')

    def test_category_filters_return_to_catalog_section(self):
        response = self.client.get(reverse('catalog'))

        self.assertContains(response, 'href="/">Все</a>')
        self.assertContains(response, 'href="/?category=coffee">Кофе</a>')

    @override_settings(YOOKASSA_SHOP_ID='', YOOKASSA_SECRET_KEY='')
    def test_checkout_reports_missing_payment_configuration(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('checkout'),
            data=json.dumps({'items': [{'product_id': self.product.pk, 'quantity': 1}]}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['code'], 'payment_not_configured')
        self.assertFalse(Order.objects.exists())

    @override_settings(YOOKASSA_SHOP_ID='shop-test', YOOKASSA_SECRET_KEY='secret-test')
    @patch('catalog.views.create_payment')
    def test_checkout_uses_server_prices_and_creates_payment(self, create_payment_mock):
        create_payment_mock.return_value = {
            'id': 'payment-test-1',
            'confirmation': {'confirmation_url': 'https://pay.example/confirm'},
        }
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('checkout'),
            data=json.dumps({
                'items': [{
                    'product_id': self.product.pk,
                    'quantity': 1,
                    'price': '0.01',
                    'options': {
                        'size': '300',
                        'milk': 'Овсяное',
                        'syrup': 'Карамельный',
                        'extraShot': True,
                    },
                }],
            }),
            content_type='application/json',
        )

        order = Order.objects.get()
        item = OrderItem.objects.get(order=order)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['redirect_url'], 'https://pay.example/confirm')
        self.assertEqual(order.total, Decimal('540.00'))
        self.assertEqual(item.price, Decimal('540.00'))
        self.assertEqual(order.payment_id, 'payment-test-1')
        create_payment_mock.assert_called_once()

    @override_settings(YOOKASSA_SHOP_ID='shop-test', YOOKASSA_SECRET_KEY='secret-test')
    @patch('catalog.views.fetch_payment')
    def test_return_verifies_payment_before_marking_order_paid(self, fetch_payment_mock):
        order = Order.objects.create(user=self.user, total=Decimal('320.00'), payment_id='payment-test-2')
        fetch_payment_mock.return_value = {
            'id': 'payment-test-2',
            'status': 'succeeded',
            'paid': True,
            'metadata': {'order_id': str(order.pk)},
            'amount': {'value': '320.00', 'currency': 'RUB'},
        }
        self.client.force_login(self.user)

        response = self.client.get(reverse('payment_return', args=[order.pk]))

        order.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertContains(response, 'Оплата прошла успешно')

    @patch('catalog.views.fetch_payment')
    def test_yookassa_webhook_verifies_payment(self, fetch_payment_mock):
        order = Order.objects.create(user=self.user, total=Decimal('320.00'), payment_id='payment-test-3')
        fetch_payment_mock.return_value = {
            'id': 'payment-test-3',
            'status': 'succeeded',
            'paid': True,
            'metadata': {'order_id': str(order.pk)},
            'amount': {'value': '320.00', 'currency': 'RUB'},
        }

        response = self.client.post(
            reverse('yookassa_webhook'),
            data=json.dumps({'event': 'payment.succeeded', 'object': {'id': 'payment-test-3'}}),
            content_type='application/json',
        )

        order.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'ok')
        self.assertEqual(order.status, Order.Status.PAID)
