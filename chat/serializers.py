from rest_framework import serializers
from django.contrib.auth import get_user_model
from projects.models import Project
from .models import Conversation, Message, UserBlock

User = get_user_model()


class ParticipantSerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()
    avatar_display = serializers.SerializerMethodField()
    public_id = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id',
            'username',
            'email',
            'display_name',
            'avatar_display',
            'public_id',
        ]

    def get_public_id(self, obj):
        profile = getattr(obj, 'profile', None)
        return str(profile.public_id) if profile else None

    def get_display_name(self, obj):
        profile = getattr(obj, 'profile', None)
        if profile and profile.name:
            return profile.name
        first_last = f"{obj.first_name} {obj.last_name}".strip()
        return first_last or obj.username

    def get_avatar_display(self, obj):
        profile = getattr(obj, 'profile', None)
        if profile and profile.avatar:
            request = self.context.get('request')
            return request.build_absolute_uri(profile.avatar.url) if request else profile.avatar.url
        if hasattr(obj, 'google_profile') and obj.google_profile.picture:
            return obj.google_profile.picture
        return None


class ChatProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = ['id', 'title', 'status']


class MessageSerializer(serializers.ModelSerializer):
    sender = ParticipantSerializer(read_only=True)
    is_mine = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = ['id', 'conversation', 'sender', 'content', 'is_read', 'is_mine', 'created_at']
        read_only_fields = ['id', 'conversation', 'sender', 'is_mine', 'created_at']

    def get_is_mine(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            return obj.sender_id == request.user.id
        return False


class ConversationListSerializer(serializers.ModelSerializer):
    other_participant = serializers.SerializerMethodField()
    project = ChatProjectSerializer(read_only=True)
    last_message = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()
    is_blocked_by_me = serializers.SerializerMethodField()
    has_blocked_me = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = [
            'id',
            'other_participant',
            'project',
            'last_message',
            'unread_count',
            'is_blocked_by_me',
            'has_blocked_me',
            'updated_at',
            'created_at',
        ]

    def get_is_blocked_by_me(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return False
        other = obj.participants.exclude(id=request.user.id).first()
        if not other:
            return False
        return UserBlock.objects.filter(blocker=request.user, blocked=other).exists()

    def get_has_blocked_me(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return False
        other = obj.participants.exclude(id=request.user.id).first()
        if not other:
            return False
        return UserBlock.objects.filter(blocker=other, blocked=request.user).exists()

    def get_other_participant(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return None
        other = obj.participants.exclude(id=request.user.id).first()
        if other:
            return ParticipantSerializer(other, context=self.context).data
        current = obj.participants.filter(id=request.user.id).first()
        return ParticipantSerializer(current, context=self.context).data if current else None

    def get_last_message(self, obj):
        last = obj.messages.order_by('-created_at').first()
        if last:
            return {
                'id': last.id,
                'content': last.content,
                'sender_id': last.sender_id,
                'created_at': last.created_at,
                'is_read': last.is_read,
            }
        return None

    def get_unread_count(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return 0
        return obj.messages.filter(is_read=False).exclude(sender=request.user).count()

    def get_last_message(self, obj):
        request = self.context.get('request')
        qs = obj.messages.order_by('-created_at')
        if request and request.user.is_authenticated:
            qs = qs.exclude(deleted_by=request.user)
        last = qs.first()
        if last:
            return {
                'id': last.id,
                'content': last.content,
                'sender_id': last.sender_id,
                'created_at': last.created_at,
                'is_read': last.is_read,
            }
        return None

    def get_unread_count(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return 0
        return (
            obj.messages
            .filter(is_read=False)
            .exclude(sender=request.user)
            .exclude(deleted_by=request.user)
            .count()
        )

class CreateConversationSerializer(serializers.Serializer):
    # The frontend only sees public UUIDs (profile.public_id, project.public_id),
    # so each side can be given either as a numeric id or as a public_id.
    recipient_id = serializers.IntegerField(required=False)
    recipient_public_id = serializers.UUIDField(required=False)
    project_id = serializers.IntegerField(required=False, allow_null=True)
    project_public_id = serializers.UUIDField(required=False, allow_null=True)

    def validate(self, attrs):
        recipient_id = attrs.get('recipient_id')
        recipient_public_id = attrs.get('recipient_public_id')
        if recipient_id is None and recipient_public_id is None:
            raise serializers.ValidationError({"recipient_id": "Give recipient_id or recipient_public_id."})
        if recipient_id is None:
            recipient_id = (
                User.objects.filter(profile__public_id=recipient_public_id, is_active=True)
                .values_list('id', flat=True).first()
            )
        if recipient_id is None or not User.objects.filter(id=recipient_id, is_active=True).exists():
            raise serializers.ValidationError({"recipient_id": "Recipient user does not exist or is inactive."})

        project_id = attrs.get('project_id')
        project_public_id = attrs.get('project_public_id')
        if project_id is None and project_public_id is not None:
            project_id = Project.objects.filter(public_id=project_public_id).values_list('id', flat=True).first()
            if project_id is None:
                raise serializers.ValidationError({"project_id": "Project does not exist."})
        elif project_id is not None and not Project.objects.filter(id=project_id).exists():
            raise serializers.ValidationError({"project_id": "Project does not exist."})

        return {'recipient_id': recipient_id, 'project_id': project_id}


class SendMessageSerializer(serializers.Serializer):
    content = serializers.CharField(required=True, allow_blank=False, max_length=5000)

    def validate_content(self, value):
        clean = value.strip()
        if not clean:
            raise serializers.ValidationError("Message content cannot be blank.")
        return clean
