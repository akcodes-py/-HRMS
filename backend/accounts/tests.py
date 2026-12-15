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


class ForgotPasswordOTPTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="otpuser",
            email="otp@example.com",
            password="OldPass@12345",
            role=User.Role.EMPLOYEE,
        )

    def _request_otp(self):
        response = self.client.post(
            reverse("forgot-password-request-otp"),
            {"email": "otp@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        from .models import PasswordResetOTP

        record = PasswordResetOTP.objects.filter(email="otp@example.com").order_by("-created_at").first()
        return record

    def test_full_otp_reset_flow(self):
        from .otp import hash_otp

        record = self._request_otp()
        self.assertIsNotNone(record)
        self.assertEqual(len(record.otp_hash), 64)
        self.assertNotEqual(record.otp_hash, "123456")
        otp = "000000"
        record.otp_hash = hash_otp(otp)
        record.save()
        verify = self.client.post(
            reverse("forgot-password-verify-otp"),
            {"email": "otp@example.com", "otp": otp},
            format="json",
        )
        self.assertEqual(verify.status_code, status.HTTP_200_OK)
        token = verify.data["reset_token"]
        reset = self.client.post(
            reverse("forgot-password-reset"),
            {
                "email": "otp@example.com",
                "reset_token": token,
                "new_password": "NewStrong@12345",
            },
            format="json",
        )
        self.assertEqual(reset.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewStrong@12345"))

    def test_otp_expiry_and_max_attempts(self):
        from datetime import timedelta

        from django.utils import timezone

        from .models import PasswordResetOTP
        from .otp import hash_otp

        record = self._request_otp()
        record.otp_hash = hash_otp("111111")
        record.expires_at = timezone.now() - timedelta(minutes=1)
        record.save()
        expired = self.client.post(
            reverse("forgot-password-verify-otp"),
            {"email": "otp@example.com", "otp": "111111"},
            format="json",
        )
        self.assertEqual(expired.status_code, status.HTTP_400_BAD_REQUEST)

        record2 = self._request_otp()
        record2.otp_hash = hash_otp("222222")
        record2.attempts = 5
        record2.save()
        locked = self.client.post(
            reverse("forgot-password-verify-otp"),
            {"email": "otp@example.com", "otp": "222222"},
            format="json",
        )
        self.assertEqual(locked.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Too many", locked.data["detail"])

    def test_unknown_email_returns_generic_success(self):
        response = self.client.post(
            reverse("forgot-password-request-otp"),
            {"email": "nobody@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
