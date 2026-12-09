from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

User = get_user_model()


class AuthenticationTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin",
            email="admin@example.com",
            password="AdminPass@123",
            first_name="Ada",
            last_name="Admin",
            role=User.Role.ADMIN,
        )
        self.employee = User.objects.create_user(
            username="employee",
            email="employee@example.com",
            password="Employee@123",
            first_name="Eve",
            last_name="Employee",
            role=User.Role.EMPLOYEE,
        )

    def test_login_returns_tokens_and_profile(self):
        response = self.client.post(
            reverse("login"),
            {"email": "admin@example.com", "password": "AdminPass@123"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["role"], "ADMIN")

    def test_login_rejects_wrong_password(self):
        response = self.client.post(
            reverse("login"),
            {"email": "admin@example.com", "password": "nope"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_requires_authentication(self):
        response = self.client.get(reverse("me"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_returns_current_user(self):
        self.client.force_authenticate(self.employee)
        response = self.client.get(reverse("me"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "employee@example.com")

    def test_public_registration_creates_employee_role(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "newuser",
                "email": "new@example.com",
                "password": "StrongPass@123",
                "password_confirm": "StrongPass@123",
                "first_name": "New",
                "last_name": "User",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created = User.objects.get(email="new@example.com")
        self.assertEqual(created.role, User.Role.EMPLOYEE)
        self.assertTrue(hasattr(created, "employee"))

    def test_password_mismatch_is_rejected(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "mismatch",
                "email": "mismatch@example.com",
                "password": "StrongPass@123",
                "password_confirm": "DifferentPass@123",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_change_password(self):
        self.client.force_authenticate(self.employee)
        response = self.client.post(
            reverse("change-password"),
            {"current_password": "Employee@123", "new_password": "NewStrong@123"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.employee.refresh_from_db()
        self.assertTrue(self.employee.check_password("NewStrong@123"))

    def test_logout_blacklists_refresh_token(self):
        login = self.client.post(
            reverse("login"),
            {"email": "employee@example.com", "password": "Employee@123"},
            format="json",
        )
        refresh = login.data["refresh"]
        self.client.force_authenticate(self.employee)
        response = self.client.post(reverse("logout"), {"refresh": refresh}, format="json")
        self.assertEqual(response.status_code, status.HTTP_205_RESET_CONTENT)

        self.client.force_authenticate()
        response = self.client.post(reverse("token-refresh"), {"refresh": refresh}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_only_admin_can_list_users(self):
        self.client.force_authenticate(self.employee)
        response = self.client.get(reverse("user-list"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.admin)
        response = self.client.get(reverse("user-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
