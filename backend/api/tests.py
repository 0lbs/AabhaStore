from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from api.accounts.models import User


class HealthCheckTests(TestCase):
    def test_health_check_confirms_database_connectivity(self):
        response = APIClient().get('/api/v1/health/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {'status': 'ok', 'database': 'available'})


class AuthenticationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email='customer@example.com',
            password='StrongPass123!',
            first_name='Customer',
            role=User.Role.CUSTOMER,
        )

    def test_login_returns_access_and_refresh_tokens(self):
        response = self.client.post('/api/v1/auth/login/', {
            'email': 'customer@example.com',
            'password': 'StrongPass123!',
        }, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertIn('access_token', response.data)
        self.assertIn('refresh_token', response.data)

    def test_refresh_returns_a_new_access_token(self):
        refresh = RefreshToken.for_user(self.user)

        response = self.client.post('/api/v1/auth/token/refresh/', {
            'refresh': str(refresh),
        }, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)

    def test_invalid_token_is_rejected_without_html_or_server_error(self):
        self.client.credentials(HTTP_AUTHORIZATION='Bearer invalid-token')

        response = self.client.get('/api/v1/me/')

        self.assertEqual(response.status_code, 401)
        self.assertIn('detail', response.data)

    def test_password_change_requires_authentication_and_valid_current_password(self):
        response = self.client.post('/api/v1/auth/password/change/', {
            'current_password': 'wrong-password',
            'new_password': 'NewStrongPass123!',
        }, format='json')

        self.assertEqual(response.status_code, 401)

        self.client.force_authenticate(self.user)
        response = self.client.post('/api/v1/auth/password/change/', {
            'current_password': 'wrong-password',
            'new_password': 'NewStrongPass123!',
        }, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'INVALID_CURRENT_PASSWORD')

    def test_password_change_updates_password(self):
        self.client.force_authenticate(self.user)

        response = self.client.post('/api/v1/auth/password/change/', {
            'current_password': 'StrongPass123!',
            'new_password': 'NewStrongPass123!',
        }, format='json')

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewStrongPass123!'))

    def test_customer_can_access_orders(self):
        self.client.force_authenticate(self.user)

        response = self.client.get('/api/v1/orders/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['results'], [])

    def test_non_customer_cannot_access_orders(self):
        vendor = User.objects.create_user(
            email='vendor@example.com',
            password='StrongPass123!',
            first_name='Vendor',
            role=User.Role.VENDOR,
        )
        self.client.force_authenticate(vendor)

        response = self.client.get('/api/v1/orders/')

        self.assertEqual(response.status_code, 403)
