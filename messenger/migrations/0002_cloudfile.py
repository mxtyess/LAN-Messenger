import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


def update_roles(apps, schema_editor):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split('.'))
    User.objects.filter(username='admin').update(is_staff=True, is_superuser=True, is_active=True)
    User.objects.filter(username='user').update(is_staff=False, is_superuser=False)
    viewer = User.objects.filter(username='user').first()
    if viewer:
        viewer.groups.clear()
        viewer.user_permissions.clear()


class Migration(migrations.Migration):
    dependencies = [('messenger', '0001_initial'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name='CloudFile', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('published_at', models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
            ('attachment', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='cloud_file', to='messenger.attachment')),
            ('published_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
        ], options={'ordering': ['-published_at', '-id']}),
        migrations.RunPython(update_roles, migrations.RunPython.noop),
    ]
