from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import FeedbackSubmission, SitePage
from .serializers import FeedbackSubmissionSerializer, SitePageSerializer


class SitePageDetailView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, slug):
        page = get_object_or_404(SitePage, slug=slug)
        return Response(SitePageSerializer(page).data, status=status.HTTP_200_OK)


class FeedbackCreateView(generics.CreateAPIView):
    queryset = FeedbackSubmission.objects.all()
    serializer_class = FeedbackSubmissionSerializer
    permission_classes = [AllowAny]

    def perform_create(self, serializer):
        user = self.request.user if self.request.user.is_authenticated else None
        serializer.save(user=user)
