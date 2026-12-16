from django.contrib import admin

from .models import FeedbackSubmission, SitePage


@admin.register(SitePage)
class SitePageAdmin(admin.ModelAdmin):
    list_display = ('slug', 'title', 'badge', 'updated_at')
    search_fields = ('slug', 'title')


@admin.register(FeedbackSubmission)
class FeedbackSubmissionAdmin(admin.ModelAdmin):
    list_display = ('category', 'email', 'name', 'subject', 'created_at')
    list_filter = ('category', 'created_at')
    search_fields = ('name', 'email', 'subject', 'message')
