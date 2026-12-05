from config import environment
from config.network import access_urls
from django.core.management import execute_from_command_line
import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
for url in access_urls(environment.SERVER_HOST, environment.SERVER_PORT):
    print(f'Open {url}', flush=True)
execute_from_command_line(['manage.py', 'runserver', f'{environment.SERVER_HOST}:{environment.SERVER_PORT}', '--noreload'])
