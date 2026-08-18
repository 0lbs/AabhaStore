from django.db import models


class NotificationTemplate(models.Model):
    class Channel(models.TextChoices):
        EMAIL = 'EMAIL', 'Email'
        SMS = 'SMS', 'SMS'
        PUSH = 'PUSH', 'Push'
        IN_APP = 'IN_APP', 'In-App'

    event = models.CharField(max_length=50)
    channel = models.CharField(max_length=20, choices=Channel.choices)
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'notifications_notification_template'
        constraints = [
            models.UniqueConstraint(fields=['event', 'channel'], name='uq_template_event_channel'),
        ]

    def __str__(self):
        return f"{self.event} - {self.channel}"


class Notification(models.Model):
    class Status(models.TextChoices):
        QUEUED = 'QUEUED', 'Queued'
        SENT = 'SENT', 'Sent'
        FAILED = 'FAILED', 'Failed'

    user = models.ForeignKey('accounts.User', on_delete=models.CASCADE, related_name='notifications')
    event = models.CharField(max_length=50)
    channel = models.CharField(max_length=20)
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    sent_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'notifications_notification'
        indexes = [
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"{self.event} → {self.user.email} ({self.status})"


class NotificationPreference(models.Model):
    user = models.ForeignKey('accounts.User', on_delete=models.CASCADE, related_name='notification_preferences')
    event = models.CharField(max_length=50)
    channel = models.CharField(max_length=20)
    is_enabled = models.BooleanField(default=True)

    class Meta:
        db_table = 'notifications_notification_preference'
        constraints = [
            models.UniqueConstraint(fields=['user', 'event', 'channel'], name='uq_notification_pref'),
        ]

    def __str__(self):
        return f"{self.user.email}: {self.event}/{self.channel} = {'ON' if self.is_enabled else 'OFF'}"