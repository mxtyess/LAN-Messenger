"""CLI-only, once: create initial admin with a random private bootstrap password."""
import json
import os
import secrets
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command

if get_user_model().objects.exists():
    raise SystemExit('Users already exist; use create-admin.bat or manage.py changepassword.')
output = settings.APP_DATA_DIR / 'initial-admin.json'
if output.exists():
    raise SystemExit('Initial credential file exists; refusing to overwrite.')
password = secrets.token_urlsafe(24)
os.environ['DJANGO_SUPERUSER_PASSWORD'] = password
call_command('createsuperuser', username='admin', email='', interactive=False)
with output.open('x', encoding='utf-8') as stream:
    json.dump({'username': 'admin', 'password': password,
               'instruction': 'Change with .venv\\Scripts\\python.exe manage.py changepassword admin; then delete this file.'}, stream, indent=2)
print(f'Initial credentials saved privately to {output}; password was not printed.')
