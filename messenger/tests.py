import hashlib
import io
import tempfile
import uuid
from datetime import datetime, timezone as dt_timezone
from pathlib import Path
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image
from .models import Attachment, Message
from .storage import safe_path, write_upload

class MessengerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser('tester', password='Test-only!password-597')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / 'LAN-Messenger-Uploads'
        self.root.mkdir()
        self.private_temp = Path(self.temp.name) / 'tmp'
        self.private_temp.mkdir()
        self.override = override_settings(FILE_STORAGE_ROOT=self.root, FILE_UPLOAD_TEMP_DIR=self.private_temp)
        self.override.enable()
        self.client.force_login(self.user)

    def tearDown(self):
        self.override.disable()
        self.temp.cleanup()

    def post(self, text='', files=None, request_id=None):
        data = {'text': text, 'request_id': request_id or str(uuid.uuid4())}
        if files:
            data['files'] = files
        return self.client.post(reverse('send'), data, HTTP_X_DEVICE_ID=str(uuid.uuid4()), HTTP_USER_AGENT='Windows')

    def upload(self, name='same.zip', content=b'example\x00binary'):
        self.assertEqual(self.post(files=[SimpleUploadedFile(name, content)]).status_code, 201)
        return Attachment.objects.latest('id')

    def test_text_persistence_and_other_session(self):
        text = '中文 English\nhttps://example.com\nprint("hello")'
        self.assertEqual(self.post(text).status_code, 201)
        other = Client()
        other.force_login(self.user)
        self.assertContains(other.get(reverse('feed')), '中文 English')
        self.assertEqual(Message.objects.get().text, text)

    def test_authentication_on_every_private_endpoint(self):
        attachment = self.upload()
        client = Client()
        urls = ['/', '/messages/', '/archives/', reverse('download', args=[attachment.message_id, attachment.pk]), reverse('preview', args=[attachment.message_id, attachment.pk])]
        for url in urls:
            self.assertEqual(client.get(url).status_code, 302, url)
        self.assertEqual(client.post(reverse('send'), {'text': 'x'}).status_code, 401)
        self.assertEqual(client.post(reverse('delete', args=[attachment.message_id])).status_code, 302)

    def test_csrf_required(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        self.assertEqual(strict.post(reverse('send'), {'text': 'attack'}).status_code, 403)
        self.assertEqual(strict.post(reverse('delete', args=[123])).status_code, 403)

    def test_text_xss_escaped(self):
        self.post('<script>alert(1)</script><img src=x onerror=alert(1)>')
        response = self.client.get(reverse('feed'))
        self.assertNotContains(response, '<script>alert')
        self.assertContains(response, '&lt;script&gt;')
        self.assertIn("object-src 'none'", response['Content-Security-Policy'])

    def test_multi_file_integrity_and_uuid_names(self):
        contents = [b'first-data', b'second-data']
        response = self.post(files=[SimpleUploadedFile('same.zip', c) for c in contents])
        self.assertEqual(response.status_code, 201)
        attachments = list(Attachment.objects.order_by('id'))
        self.assertEqual(len(attachments), 2)
        self.assertNotEqual(attachments[0].stored_relative_path, attachments[1].stored_relative_path)
        for attachment, content in zip(attachments, contents):
            self.assertRegex(attachment.stored_relative_path, r'^\d{4}-\d{2}-\d{2}/[a-f0-9]{32}\.zip$')
            self.assertEqual(safe_path(attachment.stored_relative_path).read_bytes(), content)
            response = self.client.get(reverse('download', args=[attachment.message_id, attachment.pk]))
            self.assertEqual(b''.join(response.streaming_content), content)
            self.assertEqual(response['X-Content-SHA256'], hashlib.sha256(content).hexdigest())
            self.assertTrue(response['Content-Disposition'].startswith('attachment;'))
            self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
            response.close()

    def test_attachment_message_ownership(self):
        attachment = self.upload()
        self.assertEqual(self.client.get(reverse('download', args=[attachment.message_id + 1, attachment.pk])).status_code, 404)

    def test_path_traversal_and_windows_paths(self):
        for value in ('../secret', '2026-11-04/../../db.sqlite3', 'C:/Windows/win.ini', '/etc/passwd', '2026-11-04\\file.zip', '2026-11-04/foo:bar'):
            with self.assertRaises(SuspiciousFileOperation, msg=value):
                safe_path(value)
        attachment = self.upload()
        attachment.stored_relative_path = '../secret'
        attachment.save()
        self.assertEqual(self.client.get(reverse('download', args=[attachment.message_id, attachment.pk])).status_code, 400)

    def test_private_files_not_public(self):
        for url in ('/.env', '/db.sqlite3', '/logs/app.log', '/static/../config/settings.py', '/media/test.zip', '/static/vendor/HTMX-LICENSE.txt'):
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_date_timezone_boundary_and_archive(self):
        self.post('before local midnight')
        before = Message.objects.latest('id')
        self.post('after local midnight')
        after = Message.objects.latest('id')
        Message.objects.filter(pk=before.pk).update(created_at=datetime(2026, 11, 4, 15, 59, tzinfo=dt_timezone.utc))
        Message.objects.filter(pk=after.pk).update(created_at=datetime(2026, 11, 4, 16, 1, tzinfo=dt_timezone.utc))
        response = self.client.get('/messages/', {'date': '2026-11-05'})
        self.assertContains(response, 'after local midnight')
        self.assertNotContains(response, 'before local midnight')
        self.assertContains(self.client.get('/archives/'), '2026-11-04')
        self.assertContains(self.client.get('/archives/'), '2026-11-05')
        self.assertNotContains(self.client.get('/messages/', {'date': '../../'}), 'after local midnight')

    def test_upload_date_directory(self):
        with patch('messenger.storage.timezone.localdate', return_value=datetime(2026, 11, 5).date()):
            attachment = self.upload()
        self.assertTrue(attachment.stored_relative_path.startswith('2026-11-05/'))

    def test_search_text_and_filename(self):
        self.post('find unique-word')
        self.upload('report-unique.pdf')
        self.assertContains(self.client.get('/messages/', {'q': 'unique-word'}), 'find unique-word')
        self.assertContains(self.client.get('/messages/', {'q': 'report-unique'}), 'report-unique.pdf')
        self.assertNotContains(self.client.get('/messages/', {'q': 'missing'}), 'report-unique.pdf')

    def test_pagination(self):
        Message.objects.bulk_create([Message(message_type='text', text=f'entry-{i}', sender_device='test') for i in range(65)])
        response = self.client.get('/messages/')
        self.assertEqual(len(response.context['messages_list']), 50)
        response = self.client.get('/messages/', {'page': 2})
        self.assertEqual(len(response.context['messages_list']), 15)

    def test_disk_upload_handler_and_failure_cleanup(self):
        self.assertEqual(settings.FILE_UPLOAD_HANDLERS, ['messenger.uploads.LimitedTemporaryUploadHandler'])
        attachment = self.upload(content=b'x' * (3 * 1024 * 1024))
        self.assertEqual(attachment.size_bytes, 3 * 1024 * 1024)
        self.assertEqual(list(self.private_temp.iterdir()), [])
        class BrokenUpload:
            name = 'broken.zip'
            def chunks(self, size):
                yield b'partial'
                raise OSError('simulated disk/network failure')
        count = len(list(self.root.rglob('*')))
        with self.assertRaises(OSError):
            write_upload(BrokenUpload())
        self.assertEqual(len(list(self.root.rglob('*'))), count)

    @override_settings(MAX_UPLOAD_SIZE=1024, MAX_REQUEST_SIZE=4096)
    def test_reject_oversize_and_cleanup(self):
        response = self.post(files=[SimpleUploadedFile('too-big.zip', b'x' * 1100)])
        self.assertEqual(response.status_code, 413)
        self.assertFalse(Message.objects.exists())
        self.assertEqual(list(self.private_temp.iterdir()), [])
        self.assertEqual(list(self.root.iterdir()), [])

    @override_settings(MAX_REQUEST_SIZE=32)
    def test_gate_rejects_before_parsing(self):
        self.assertEqual(self.post('x' * 100).status_code, 413)

    def test_idempotent_retry(self):
        key = str(uuid.uuid4())
        self.assertEqual(self.post('once', request_id=key).status_code, 201)
        self.assertEqual(self.post('once', request_id=key).status_code, 200)
        self.assertEqual(Message.objects.count(), 1)

    def test_soft_delete_blocks_files(self):
        attachment = self.upload()
        self.assertEqual(self.client.post(reverse('delete', args=[attachment.message_id])).status_code, 204)
        self.assertEqual(self.client.get(reverse('download', args=[attachment.message_id, attachment.pk])).status_code, 404)
        self.assertTrue(safe_path(attachment.stored_relative_path).exists())
        self.assertNotContains(self.client.get('/messages/'), attachment.original_name)

    def test_preview_decodes_raster_never_serves_svg(self):
        content = io.BytesIO()
        Image.new('RGB', (80, 60), 'purple').save(content, 'PNG')
        attachment = self.upload('image.png', content.getvalue())
        self.assertTrue(attachment.has_thumbnail)
        response = self.client.get(reverse('preview', args=[attachment.message_id, attachment.pk]))
        self.assertEqual(response['Content-Type'], 'image/jpeg')
        self.assertTrue(b''.join(response.streaming_content).startswith(b'\xff\xd8'))
        response.close()
        attachment = self.upload('evil.svg', b'<svg onload="alert(1)"></svg>')
        self.assertFalse(attachment.has_thumbnail)
        self.assertEqual(self.client.get(reverse('preview', args=[attachment.message_id, attachment.pk])).status_code, 404)

    def test_existing_shared_sibling_untouched(self):
        sibling = self.root.parent / 'existing.txt'
        sibling.write_bytes(b'original')
        self.upload()
        self.assertEqual(sibling.read_bytes(), b'original')

    def test_database_failure_removes_uncommitted_files(self):
        with patch('messenger.views.Attachment.objects.bulk_create', side_effect=OSError('database failed')):
            self.assertEqual(self.post(files=[SimpleUploadedFile('rollback.zip',b'rollback')]).status_code,400)
        self.assertFalse(Message.objects.exists())
        self.assertEqual(list(self.root.rglob('*.*')),[])

    def test_uuid_collision_does_not_overwrite_existing_file(self):
        fixed = uuid.uuid4()
        with patch('messenger.storage.uuid4', return_value=fixed):
            attachment = self.upload('collision.zip',b'keep-original')
            self.assertEqual(self.post(files=[SimpleUploadedFile('collision.zip',b'new-data')]).status_code,400)
        self.assertEqual(safe_path(attachment.stored_relative_path).read_bytes(),b'keep-original')
        self.assertEqual(Attachment.objects.count(),1)

    def test_etag_and_private_cache(self):
        response = self.client.get('/messages/')
        again = self.client.get('/messages/', HTTP_IF_NONE_MATCH=response['ETag'])
        self.assertEqual(again.status_code, 304)
        self.assertIn('no-store', again['Cache-Control'])

    def test_real_database_and_storage_configuration(self):
        from config.environment import APP_DATA_DIR, FILE_STORAGE_ROOT
        self.assertEqual(APP_DATA_DIR, Path('D:/LAN-Messenger-Data'))
        self.assertEqual(FILE_STORAGE_ROOT, Path('D:/share/LAN-Messenger-Uploads'))
        self.assertFalse(APP_DATA_DIR.is_relative_to(FILE_STORAGE_ROOT.parent))
