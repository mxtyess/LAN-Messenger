import json
import sqlite3
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

class Command(BaseCommand):
    help = 'Create a consistent SQLite online backup and attachment manifest (not attachment content).'

    def handle(self, *args, **options):
        stamp = timezone.localtime().strftime('%Y%m%d-%H%M%S-%f')
        output = settings.APP_DATA_DIR / 'backups' / f'db-{stamp}.sqlite3'
        with sqlite3.connect(settings.DATABASES['default']['NAME']) as source:
            with sqlite3.connect(output) as destination:
                source.backup(destination)
                records = destination.execute('SELECT stored_relative_path, sha256, size_bytes FROM messenger_attachment').fetchall()
        output.with_suffix('.manifest.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
        self.stdout.write(f'Created database backup: {output}')
        self.stdout.write('Attachments are separate. Stop the server before making a full data + upload directory backup.')
