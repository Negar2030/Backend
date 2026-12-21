from django.db import models
from django.conf import settings


class Conversation(models.Model):
    """
    Direct negotiation thread between participants, optionally linked to a project.
    """
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='conversations',
        verbose_name="Participants",
    )
    project = models.ForeignKey(
        'projects.Project',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='conversations',
        verbose_name="Associated Project",
    )
    hidden_by = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name='hidden_conversations',
        verbose_name="Hidden By Users",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        verbose_name = "Conversation"
        verbose_name_plural = "Conversations"

    def __str__(self):
        user_names = ", ".join(self.participants.values_list('username', flat=True))
        if self.project:
            return f"Negotiation: {self.project.title} ({user_names})"
        return f"Chat: {user_names}"


class Message(models.Model):
    """
    Message inside a conversation thread.
    """
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='messages',
        verbose_name="Conversation",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sent_messages',
        verbose_name="Sender",
    )
    deleted_by = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name='deleted_messages',
        verbose_name="Deleted For Users",
    )
    content = models.TextField(verbose_name="Message Content")
    is_read = models.BooleanField(default=False, verbose_name="Read Status")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        verbose_name = "Message"
        verbose_name_plural = "Messages"

    def __str__(self):
        return f"{self.sender.username}: {self.content[:30]}"

class UserBlock(models.Model):
    blocker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='blocked_users',
        verbose_name="Blocker",
    )
    blocked = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='blocked_by_users',
        verbose_name="Blocked User",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('blocker', 'blocked')
        verbose_name = "User Block"
        verbose_name_plural = "User Blocks"

    def __str__(self):
        return f"{self.blocker.username} blocked {self.blocked.username}"

