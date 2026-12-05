from datetime import timedelta
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.db import transaction
from django.db.models import F
from messenger.models import Message
from messenger.storage import remove_owned_files

class Command(BaseCommand):
    help = 'Preview or purge files belonging to messages deleted at least N days ago.'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=30)
        parser.add_argument('--execute', action='store_true')

    def handle(self, *args, **options):
        if options['days'] < 0:
            raise CommandError('days must be nonnegative')
        messages = Message.objects.filter(deleted_at__lte=timezone.now() - timedelta(days=options['days']))
        protected = messages.filter(attachments__cloud_file__isnull=False).values_list('pk', flat=True)
        self.stdout.write(f'Skipping cloud-referenced messages: {protected.distinct().count()}')
        messages = messages.exclude(pk__in=protected)
        self.stdout.write(f'Eligible messages: {messages.count()}. Execute: {options["execute"]}')
        if options['execute']:
            for pk in list(messages.values_list('pk', flat=True)):
                with transaction.atomic():
                    Message.objects.filter(pk=pk).update(deleted_at=F('deleted_at'))
                    message = Message.objects.get(pk=pk)
                    if message.attachments.filter(cloud_file__isnull=False).exists():
                        continue
                    for attachment in message.attachments.all():
                        remove_owned_files(attachment)
                    message.delete()
