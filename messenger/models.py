from django.db import models
from django.conf import settings
from django.utils import timezone

class Message(models.Model):
    space = models.CharField(max_length=12, default='private', choices=[('private', '私人助手'), ('room1', '一号房间'), ('room2', '二号房间'), ('room3', '三号房间')], db_index=True)
    message_type = models.CharField(max_length=10, choices=[('text', '文字'), ('file', '附件')])
    text = models.TextField(blank=True)
    sender_device = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    request_id = models.UUIDField(null=True, unique=True, editable=False)

    class Meta:
        ordering = ['-id']
        indexes = [models.Index(fields=['deleted_at', '-id'], name='msg_active_id_idx'),
                   models.Index(fields=['deleted_at', 'created_at'], name='msg_active_date_idx')]

class Attachment(models.Model):
    message = models.ForeignKey(Message, related_name='attachments', on_delete=models.CASCADE)
    original_name = models.CharField(max_length=240)
    stored_relative_path = models.CharField(max_length=120, unique=True)
    mime_type = models.CharField(max_length=120)
    size_bytes = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)
    has_thumbnail = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    @property
    def extension(self):
        return self.original_name.rsplit('.', 1)[-1][:8].upper() if '.' in self.original_name else 'FILE'


class CloudFile(models.Model):
    """Publication references the existing attachment; never copies the uploaded file."""
    attachment = models.OneToOneField(Attachment, related_name='cloud_file', on_delete=models.PROTECT)
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    published_at = models.DateTimeField(default=timezone.now, db_index=True)
    name = models.CharField(max_length=240, blank=True)

    @property
    def display_name(self):
        return self.name or self.attachment.original_name

    class Meta:
        ordering = ['-published_at', '-id']
