import getpass
from datetime import datetime
from shutil import copy2
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Set a room/download code interactively; saves only its hash in the private .env.'

    def add_arguments(self, parser):
        parser.add_argument('scope', choices=['drive', 'room1', 'room2', 'room3'])

    def handle(self, *args, **options):
        value = getpass.getpass('New security code (hidden): ')
        if not value or len(value) > 128 or value != getpass.getpass('Confirm code: '):
            raise CommandError('Codes must match and contain 1–128 characters.')
        variable = {'drive': 'DRIVE_DOWNLOAD_CODE_HASH', 'room1': 'ROOM_1_CODE_HASH',
                    'room2': 'ROOM_2_CODE_HASH', 'room3': 'ROOM_3_CODE_HASH'}[options['scope']]
        env = settings.APP_DATA_DIR / '.env'
        copy2(env, settings.APP_DATA_DIR / 'backups' / ('env-before-code-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f')))
        lines = env.read_text(encoding='utf-8-sig').splitlines()
        lines = [line for line in lines if not line.startswith(variable + '=')]
        lines.append(variable + '=' + make_password(value))
        env.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        self.stdout.write('Saved hash in private .env. Restart the server to apply and revoke old grants.')
