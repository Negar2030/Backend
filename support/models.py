from django.conf import settings
from django.db import models


class SitePage(models.Model):
    slug = models.SlugField(max_length=64, unique=True)
    title = models.CharField(max_length=150)
    subtitle = models.TextField(blank=True, default='')
    badge = models.CharField(max_length=60, blank=True, default='')
    sections = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['slug']

    def __str__(self):
        return f"{self.title} ({self.slug})"


class FeedbackSubmission(models.Model):
    CATEGORY_FEEDBACK = 'feedback'
    CATEGORY_CONTACT = 'contact'
    CATEGORY_CHOICES = [
        (CATEGORY_FEEDBACK, 'Feedback'),
        (CATEGORY_CONTACT, 'Contact'),
    ]

    category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES,
        default=CATEGORY_FEEDBACK,
    )
    name = models.CharField(max_length=120)
    email = models.EmailField()
    subject = models.CharField(max_length=200, blank=True, default='')
    message = models.TextField(max_length=2000)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='feedback_submissions',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.category}] {self.email} - {self.subject or self.name}"
