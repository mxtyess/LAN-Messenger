from datetime import timedelta
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

class Command(BaseCommand):
    help = 'Remove only private Django upload temp files older than 24h; stop server first.'

    def add_arguments(self, parser):
        parser.add_argument('--execute', action='store_true')

    def handle(self, *args, **options):
        cutoff = (timezone.now() - timedelta(hours=24)).timestamp()
        for path in (settings.APP_DATA_DIR / 'tmp').glob('*.upload*'):
            if path.is_file() and not path.is_symlink() and path.stat().st_mtime < cutoff:
                self.stdout.write(str(path))
                if options['execute']:
                    path.unlink()
