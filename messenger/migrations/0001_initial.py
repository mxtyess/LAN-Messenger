import django.db.models.deletion
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name='Message',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('message_type', models.CharField(choices=[('text','文字'),('file','附件')],max_length=10)),
                ('text', models.TextField(blank=True)),
                ('sender_device', models.CharField(max_length=100)),
                ('created_at', models.DateTimeField(auto_now_add=True,db_index=True)),
                ('deleted_at', models.DateTimeField(blank=True,db_index=True,null=True)),
                ('request_id', models.UUIDField(editable=False,null=True,unique=True)),
            ],
            options={'ordering':['-id'], 'indexes':[
                models.Index(fields=['deleted_at','-id'],name='msg_active_id_idx'),
                models.Index(fields=['deleted_at','created_at'],name='msg_active_date_idx')]},
        ),
        migrations.CreateModel(
            name='Attachment',
            fields=[
                ('id', models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
                ('original_name', models.CharField(max_length=240)),
                ('stored_relative_path', models.CharField(max_length=120,unique=True)),
                ('mime_type', models.CharField(max_length=120)),
                ('size_bytes', models.PositiveBigIntegerField()),
                ('sha256', models.CharField(max_length=64)),
                ('has_thumbnail', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True,db_index=True)),
                ('message', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='attachments',to='messenger.message')),
            ],
        ),
    ]
