from django.urls import path

from .views import FeedbackCreateView, SitePageDetailView

urlpatterns = [
    path('pages/<slug:slug>/', SitePageDetailView.as_view(), name='site-page-detail'),
    path('feedback/', FeedbackCreateView.as_view(), name='site-feedback-create'),
]
