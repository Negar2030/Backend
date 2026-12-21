from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from django.contrib.auth import get_user_model
from django.db.models import Exists, OuterRef, Q
from projects.models import Project
from .models import Conversation, Message, UserBlock
from .serializers import (
    ConversationListSerializer,
    MessageSerializer,
    CreateConversationSerializer,
    SendMessageSerializer,
)

User = get_user_model()


class ConversationListView(APIView):
    """
    List user's conversations or start/retrieve an existing negotiation thread.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        has_visible_messages = Message.objects.filter(
            conversation=OuterRef('pk')
        ).exclude(deleted_by=request.user)

        conversations = (
            Conversation.objects
            .filter(participants=request.user)
            .exclude(hidden_by=request.user)
            .annotate(has_messages=Exists(has_visible_messages))
            .filter(has_messages=True)
            .prefetch_related('participants', 'messages', 'project')
            .order_by('-updated_at')
        )
        serializer = ConversationListSerializer(conversations, many=True, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = CreateConversationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        recipient_id = serializer.validated_data['recipient_id']
        project_id = serializer.validated_data.get('project_id')

        recipient = User.objects.get(id=recipient_id)
        project = Project.objects.filter(id=project_id).first() if project_id else None

        is_blocked = UserBlock.objects.filter(
            Q(blocker=request.user, blocked=recipient) |
            Q(blocker=recipient, blocked=request.user)
        ).exists()
        if is_blocked:
            return Response(
                {"detail": "امکان شروع مکالمه با این کاربر وجود ندارد."},
                status=status.HTTP_403_FORBIDDEN,
            )

        qs = Conversation.objects.filter(participants=request.user).filter(participants=recipient)
        if project:
            conversation = qs.filter(project=project).first()
        else:
            conversation = qs.first()

        created = False
        if not conversation:
            conversation = Conversation.objects.create(project=project)
            conversation.participants.add(request.user, recipient)
            created = True

        data = ConversationListSerializer(conversation, context={'request': request}).data
        return Response(data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class ConversationDetailView(APIView):
    """
    Retrieve single conversation metadata or delete conversation.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        conversation = get_object_or_404(
            Conversation.objects.prefetch_related('participants', 'messages', 'project'),
            id=pk,
            participants=request.user,
        )
        serializer = ConversationListSerializer(conversation, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        conversation = get_object_or_404(
            Conversation,
            id=pk,
            participants=request.user,
        )
        scope = request.query_params.get('scope', 'me')

        if scope == 'everyone':
            conversation.delete()
            return Response({"status": "deleted_for_everyone"}, status=status.HTTP_200_OK)

        message_ids = conversation.messages.values_list('id', flat=True)
        request.user.deleted_messages.add(*message_ids)
        conversation.hidden_by.add(request.user)
        return Response({"status": "deleted_for_me"}, status=status.HTTP_200_OK)


class MessageListCreateView(APIView):
    """
    List messages in a conversation and send a new message.
    Automatically marks incoming messages as read when listed.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, conversation_id):
        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user,
        )

        conversation.messages.filter(is_read=False).exclude(sender=request.user).update(is_read=True)

        messages = (
            conversation.messages
            .exclude(deleted_by=request.user)
            .select_related('sender')
            .order_by('created_at')
        )
        serializer = MessageSerializer(messages, many=True, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, conversation_id):
        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user,
        )

        other_user = conversation.participants.exclude(id=request.user.id).first()
        if other_user:
            is_blocked = UserBlock.objects.filter(
                Q(blocker=request.user, blocked=other_user) |
                Q(blocker=other_user, blocked=request.user)
            ).exists()
            if is_blocked:
                return Response(
                    {"detail": "امکان ارسال پیام وجود ندارد. یکی از طرفین مسدود شده است."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        serializer = SendMessageSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        message = Message.objects.create(
            conversation=conversation,
            sender=request.user,
            content=serializer.validated_data['content'],
        )

        conversation.hidden_by.clear()
        conversation.save()

        msg_data = MessageSerializer(message, context={'request': request}).data
        return Response(msg_data, status=status.HTTP_201_CREATED)


class MessageDeleteView(APIView):
    """
    Delete a message for current user (?scope=me) or both participants (?scope=everyone).
    """
    permission_classes = [IsAuthenticated]

    def delete(self, request, conversation_id, message_id):
        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user,
        )
        message = get_object_or_404(
            Message,
            id=message_id,
            conversation=conversation,
        )
        scope = request.query_params.get('scope', 'me')

        if scope == 'everyone':
            if message.sender_id != request.user.id:
                return Response(
                    {"detail": "فقط فرستنده می‌تواند پیام را برای همه حذف کند."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            msg_id = message.id
            message.delete()
            return Response({"status": "deleted_for_everyone", "id": msg_id}, status=status.HTTP_200_OK)

        message.deleted_by.add(request.user)
        return Response({"status": "deleted_for_me", "id": message.id}, status=status.HTTP_200_OK)


class MarkMessagesReadView(APIView):
    """
    Mark all unread messages in a conversation as read.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, conversation_id):
        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            participants=request.user,
        )
        updated_count = conversation.messages.filter(is_read=False).exclude(sender=request.user).update(is_read=True)
        return Response({"status": "success", "marked_read": updated_count}, status=status.HTTP_200_OK)


class TotalUnreadCountView(APIView):
    """
    Get total unread messages count for navbar / tab badge.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        unread_count = (
            Message.objects
            .filter(conversation__participants=request.user, is_read=False)
            .exclude(sender=request.user)
            .exclude(deleted_by=request.user)
            .exclude(conversation__hidden_by=request.user)
            .count()
        )
        return Response({"unread_count": unread_count}, status=status.HTTP_200_OK)


class BlockUserView(APIView):
    """
    Block or unblock a user.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, user_id):
        target = get_object_or_404(User, id=user_id, is_active=True)
        if target.id == request.user.id:
            return Response(
                {"detail": "نمی‌توانید خودتان را مسدود کنید."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        UserBlock.objects.get_or_create(blocker=request.user, blocked=target)
        return Response({"status": "blocked", "user_id": target.id}, status=status.HTTP_200_OK)

    def delete(self, request, user_id):
        target = get_object_or_404(User, id=user_id)
        UserBlock.objects.filter(blocker=request.user, blocked=target).delete()
        return Response({"status": "unblocked", "user_id": target.id}, status=status.HTTP_200_OK)
   