import io
import tempfile
from datetime import timedelta
from pathlib import Path
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db.models.deletion import ProtectedError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from .models import Attachment, CloudFile, Message
from .storage import safe_path
from .tests import MessengerTests


@override_settings(GATE_HASHES={'drive': make_password('888')})
class DrivePermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser('admin', password='Test-admin-567')
        cls.viewer = get_user_model().objects.create_user('user', password='Test-viewer-567')

    setUp = MessengerTests.setUp
    tearDown = MessengerTests.tearDown
    post = MessengerTests.post
    upload = MessengerTests.upload

    def viewer_client(self):
        client = Client()
        client.force_login(self.viewer)
        self.assertEqual(client.post('/access/drive/', {'code': '888'}).status_code, 302)
        return client

    def publish(self, attachment):
        response = self.client.post(reverse('forward', args=[attachment.message_id, attachment.pk]))
        self.assertEqual(response.status_code, 201)
        return CloudFile.objects.get(pk=response.json()['id'])

    def test_viewer_lands_on_drive_without_chat_or_write_ui(self):
        client = self.viewer_client()
        self.assertRedirects(client.get('/'), reverse('drive'))
        response = client.get('/drive/')
        self.assertContains(response, '公开浏览')
        self.assertNotContains(response, 'id="composer"')
        self.assertNotContains(response, 'id="file-input"')
        self.assertNotContains(response, 'hx-get="/archives/"')
        self.assertContains(response, '管理员专属')

    def test_admin_retains_chat_and_cloud_controls(self):
        self.assertContains(self.client.get('/'), 'id="composer"')
        self.assertContains(self.client.get('/'), 'href="/drive/"')
        attachment = self.upload()
        entry = self.publish(attachment)
        response = self.client.get('/drive/')
        self.assertContains(response, reverse('unpublish', args=[entry.pk]))

    def test_viewer_cannot_read_any_chat_endpoint_even_published(self):
        attachment = self.upload('private-chat.zip')
        entry = self.publish(attachment)
        client = self.viewer_client()
        for url in ('/messages/', '/archives/', reverse('download',args=[attachment.message_id,attachment.pk]), reverse('preview',args=[attachment.message_id,attachment.pk])):
            self.assertEqual(client.get(url).status_code,403,url)
        response = client.get(reverse('drive_download',args=[entry.pk]))
        self.assertEqual(response.status_code,200)
        response.close()

    def test_viewer_cannot_write_with_valid_csrf_token(self):
        attachment = self.upload()
        entry = self.publish(attachment)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.viewer)
        client.get('/drive/')
        headers = {'HTTP_X_CSRFTOKEN':client.cookies['csrftoken'].value}
        before = (Message.objects.count(),Attachment.objects.count(),CloudFile.objects.count())
        for url in ('/messages/send/', reverse('delete',args=[attachment.message_id]), reverse('forward',args=[attachment.message_id,attachment.pk]), reverse('unpublish',args=[entry.pk])):
            self.assertEqual(client.post(url, {'text':'forbidden'}, **headers).status_code,403,url)
        self.assertEqual(client.post('/drive/',**headers).status_code,405)
        self.assertEqual(before,(Message.objects.count(),Attachment.objects.count(),CloudFile.objects.count()))
        attachment.message.refresh_from_db()
        self.assertIsNone(attachment.message.deleted_at)

    def test_unpublished_files_and_chat_text_are_invisible(self):
        self.post('PRIVATE SECRET TEXT')
        private = self.upload('PRIVATE-SECRET-FILE.zip')
        published = self.upload('public-download.zip')
        entry = self.publish(published)
        client = self.viewer_client()
        for url in ('/drive/','/drive/files/','/drive/files/?q=PRIVATE'):
            response = client.get(url)
            self.assertNotContains(response,'PRIVATE SECRET TEXT')
            self.assertNotContains(response,'PRIVATE-SECRET-FILE.zip')
            self.assertNotContains(response,'data-unpublish')
        self.assertContains(client.get('/drive/'),'public-download.zip')
        self.assertEqual(client.get(reverse('drive_download',args=[entry.pk+100])).status_code,404)
        self.assertEqual(client.get(reverse('download',args=[private.message_id,private.pk])).status_code,403)

    def test_forward_reuses_file_and_duplicate_is_idempotent(self):
        attachment = self.upload()
        files = {p for p in self.root.rglob('*') if p.is_file()}
        entry = self.publish(attachment)
        response = self.client.post(reverse('forward',args=[attachment.message_id,attachment.pk]))
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['id'],entry.pk)
        self.assertEqual(CloudFile.objects.count(),1)
        self.assertEqual(Attachment.objects.count(),1)
        self.assertEqual(files,{p for p in self.root.rglob('*') if p.is_file()})
        self.assertContains(self.client.get('/messages/'),'已转发到云盘')

    def test_delete_chat_preserves_cloud_download_and_purge_skips_file(self):
        attachment = self.upload(content=b'cloud-kept')
        entry = self.publish(attachment)
        self.client.post(reverse('delete',args=[attachment.message_id]))
        Message.objects.filter(pk=attachment.message_id).update(deleted_at=timezone.now()-timedelta(days=40))
        call_command('purge_deleted',days=30,execute=True,stdout=io.StringIO())
        self.assertTrue(Message.objects.filter(pk=attachment.message_id).exists())
        self.assertTrue(safe_path(attachment.stored_relative_path).exists())
        response = self.viewer_client().get(reverse('drive_download',args=[entry.pk]))
        self.assertEqual(b''.join(response.streaming_content),b'cloud-kept')
        response.close()
        with self.assertRaises(ProtectedError):
            attachment.delete()

    def test_unpublish_revokes_download_then_chat_can_be_purged(self):
        attachment = self.upload()
        entry = self.publish(attachment)
        self.assertEqual(self.client.post(reverse('unpublish',args=[entry.pk])).status_code,204)
        self.assertEqual(self.viewer_client().get(reverse('drive_download',args=[entry.pk])).status_code,404)
        self.assertTrue(safe_path(attachment.stored_relative_path).exists())
        Message.objects.filter(pk=attachment.message_id).update(deleted_at=timezone.now()-timedelta(days=40))
        call_command('purge_deleted',days=30,execute=True,stdout=io.StringIO())
        self.assertFalse(safe_path(attachment.stored_relative_path).exists())
        self.assertFalse(Message.objects.exists())

    def test_forward_rejects_deleted_mismatched_and_missing_files(self):
        attachment = self.upload()
        self.assertEqual(self.client.post(reverse('forward',args=[attachment.message_id+1,attachment.pk])).status_code,404)
        safe_path(attachment.stored_relative_path).unlink()
        self.assertEqual(self.client.post(reverse('forward',args=[attachment.message_id,attachment.pk])).status_code,404)
        attachment.message.deleted_at=timezone.now()
        attachment.message.save()
        self.assertEqual(self.client.post(reverse('forward',args=[attachment.message_id,attachment.pk])).status_code,404)
        self.assertFalse(CloudFile.objects.exists())

    def test_drive_image_preview_and_revocation(self):
        image=io.BytesIO()
        Image.new('RGB',(30,20),'purple').save(image,'PNG')
        attachment=self.upload('cloud.png',image.getvalue())
        entry=self.publish(attachment)
        url=reverse('drive_preview',args=[entry.pk])
        response=self.viewer_client().get(url)
        self.assertEqual(response['Content-Type'],'image/jpeg')
        self.assertTrue(b''.join(response.streaming_content).startswith(b'\xff\xd8'))
        response.close()
        self.client.post(reverse('unpublish',args=[entry.pk]))
        self.assertEqual(self.viewer_client().get(url).status_code,404)

    def test_public_listing_requires_download_code_and_admin_csrf(self):
        attachment=self.upload()
        entry=self.publish(attachment)
        for url in ('/drive/', '/drive/files/'):
            self.assertEqual(Client().get(url).status_code,200,url)
        self.assertEqual(Client().get(reverse('drive_download',args=[entry.pk])).status_code,302)
        self.assertEqual(Client().get(reverse('drive_preview',args=[entry.pk])).status_code,403)
        strict=Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        for url in (reverse('forward',args=[attachment.message_id,attachment.pk]),reverse('unpublish',args=[entry.pk])):
            self.assertEqual(strict.post(url).status_code,403)

    def test_drive_search_pagination_and_private_etag(self):
        attachments=[]
        for i in range(52):
            message=Message.objects.create(message_type='file',sender_device='test')
            attachments.append(Attachment.objects.create(message=message,original_name=f'file-{i}.zip',stored_relative_path=f'2026-11-04/{i:032x}.zip',size_bytes=0,mime_type='application/zip',sha256='0'*64))
        CloudFile.objects.bulk_create([CloudFile(attachment=a,published_by=self.user) for a in attachments])
        client=self.viewer_client()
        self.assertEqual(len(client.get('/drive/').context['cloud_files']),50)
        self.assertEqual(len(client.get('/drive/',{'page':2}).context['cloud_files']),2)
        response=client.get('/drive/files/',{'q':'file-51.zip'})
        self.assertContains(response,'file-51.zip')
        self.assertNotContains(response,'file-50.zip')
        self.assertIn('no-store',response['Cache-Control'])
        self.assertEqual(client.get('/drive/files/',{'q':'file-51.zip'},HTTP_IF_NONE_MATCH=response['ETag']).status_code,304)

    def test_staff_without_superuser_is_readonly(self):
        self.viewer.is_staff=True
        self.viewer.save()
        self.assertEqual(self.viewer_client().get('/messages/').status_code,403)
