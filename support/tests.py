from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import FeedbackSubmission, SitePage

User = get_user_model()


class SupportPagesAndFeedbackTests(TestCase):
    def test_seeded_pages_exist_after_migrations(self):
        for slug in ("our-story", "user-guide", "help-center", "privacy"):
            response = self.client.get(f"/api/site/pages/{slug}/")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["slug"], slug)
            self.assertTrue(len(data["title"]) > 0)
            self.assertTrue(len(data["sections"]) >= 1)

    def test_unknown_page_returns_404(self):
        response = self.client.get("/api/site/pages/does-not-exist/")
        self.assertEqual(response.status_code, 404)

    def test_feedback_submission_saves_to_db(self):
        response = self.client.post(
            "/api/site/feedback/",
            {
                "category": "feedback",
                "name": "Test Reviewer",
                "email": "reviewer@example.com",
                "subject": "Great workflow",
                "message": "Tested the feedback endpoint against real DB.",
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(FeedbackSubmission.objects.count(), 1)
        saved = FeedbackSubmission.objects.first()
        self.assertEqual(saved.email, "reviewer@example.com")
        self.assertEqual(saved.category, "feedback")

    def test_feedback_rejects_short_message(self):
        response = self.client.post(
            "/api/site/feedback/",
            {
                "category": "contact",
                "name": "Test",
                "email": "test@example.com",
                "message": "hi",
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
