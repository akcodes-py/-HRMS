from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Conversation

User = get_user_model()


class AssistantTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="aisha", email="aisha@example.com", password="Pass@12345", role=User.Role.EMPLOYEE
        )
        self.other = User.objects.create_user(
            username="ravi", email="ravi@example.com", password="Pass@12345", role=User.Role.EMPLOYEE
        )

    def test_status_requires_auth(self):
        response = self.client.get(reverse("natt-ai-status"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    @override_settings(GROQ_API_KEY="")
    def test_status_reports_unconfigured_without_key(self):
        self.client.force_authenticate(self.user)
        response = self.client.get(reverse("natt-ai-status"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["configured"])

    def test_chat_without_groq_key_returns_503(self):
        self.client.force_authenticate(self.user)
        with override_settings(GROQ_API_KEY=""):
            response = self.client.post(
                reverse("natt-ai-chat"), {"message": "hello"}, format="json"
            )
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)

    def test_conversations_are_private_to_owner(self):
        mine = Conversation.objects.create(user=self.user, title="Mine")
        Conversation.objects.create(user=self.other, title="Theirs")
        self.client.force_authenticate(self.user)
        response = self.client.get(reverse("ai-conversation-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = [row["title"] for row in response.data["results"]]
        self.assertEqual(titles, ["Mine"])
        self.assertEqual(mine.user, self.user)

    def test_create_conversation(self):
        # Title is read-only (auto-generated); the frontend creates with no body.
        self.client.force_authenticate(self.user)
        response = self.client.post(reverse("ai-conversation-list"), {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        conversation = Conversation.objects.get(user=self.user)
        self.assertEqual(conversation.title, Conversation.DEFAULT_TITLE)
