import hashlib
import io
import time
import uuid
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image
from .models import Attachment, Message, CloudFile
from .storage import safe_path
from .tests import MessengerTests

HASHES = {scope: make_password(code) for scope, code in {'drive':'888', 'room1':'6666', 'room2':'7777', 'room3':'8888'}.items()}


@override_settings(GATE_HASHES=HASHES)
class AccessIsolationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser('owner', password='Only-for-testing!345')

    tearDown = MessengerTests.tearDown

    def setUp(self):
        MessengerTests.setUp(self)
        cache.clear()
        self.guest = Client()

    def unlock(self, client, scope, code):
        response = client.post(reverse('access_gate', args=[scope]), {'code':code}, HTTP_ACCEPT='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        return response

    def send(self, client, room=None, text='hello', content=None, request_id=None):
        data = {'text':text, 'request_id':str(request_id or uuid.uuid4())}
        if content is not None:
            data['files'] = SimpleUploadedFile('payload.txt', content)
        return client.post(reverse('room_send', args=[room]) if room else reverse('send'), data)

    def test_anonymous_home_is_public_drive_but_private_endpoints_are_locked(self):
        self.assertRedirects(self.guest.get('/'), '/drive/')
        response = self.guest.get('/drive/')
        self.assertEqual(response.status_code,200)
        self.assertContains(response, '管理员登录')
        self.assertNotContains(response, 'id="composer"')
        self.assertEqual(self.guest.get('/messages/').status_code,302)
        self.assertEqual(self.guest.post('/messages/send/',{'text':'no'}).status_code,401)

    def test_each_code_unlocks_only_its_room_and_preserves_other_grants(self):
        for number, code in ((1,'6666'), (2,'7777'), (3,'8888')):
            self.assertEqual(self.guest.get(reverse('room', args=[number])).status_code,302)
            self.unlock(self.guest, f'room{number}', code)
            response = self.guest.get(reverse('room', args=[number]))
            self.assertContains(response, f'action="/rooms/{number}/messages/send/"')
        self.assertEqual(set(self.guest.session['access_grants']), {'room1','room2','room3'})
        self.assertNotIn('drive', self.guest.session['access_grants'])
        self.assertEqual(self.guest.get('/messages/').status_code,302)

    def test_room_contents_search_archives_and_pagination_are_isolated(self):
        Message.objects.create(text='PRIVATE', message_type='text', sender_device='admin')
        Message.objects.create(space='room2',text='ROOM TWO SECRET',message_type='text',sender_device='other')
        self.unlock(self.guest,'room1','6666')
        response = self.send(self.guest, 1, 'room one text')
        self.assertEqual(response.status_code,201)
        for path in ('/rooms/1/','/rooms/1/messages/','/rooms/1/messages/?q=SECRET','/rooms/1/archives/'):
            response = self.guest.get(path)
            self.assertNotContains(response,'ROOM TWO SECRET')
            self.assertNotContains(response,'PRIVATE')
        self.assertEqual(self.guest.get('/rooms/2/messages/').status_code,403)
        self.assertEqual(Message.objects.get(text='room one text').space,'room1')

    def test_room_download_cannot_read_private_or_other_room_attachments(self):
        self.unlock(self.guest,'room1','6666')
        self.unlock(self.guest,'room2','7777')
        first=self.send(self.guest,1,content=b'room-one').json()['id']
        second=self.send(self.guest,2,content=b'room-two').json()['id']
        private=self.send(self.client,content=b'private').json()['id']
        one,two,own=(Attachment.objects.get(message_id=pk) for pk in (first,second,private))
        for attachment in (two,own):
            self.assertEqual(self.guest.get(reverse('room_download',args=[1,attachment.message_id,attachment.pk])).status_code,404)
        response=self.guest.get(reverse('room_download',args=[1,first,one.pk]))
        self.assertEqual(b''.join(response.streaming_content),b'room-one'); response.close()
        self.assertEqual(response['X-Content-SHA256'],hashlib.sha256(b'room-one').hexdigest())
        self.assertEqual(self.guest.get(reverse('download',args=[first,one.pk])).status_code,302)
        # An admin cannot accidentally use a private route to fetch a room file.
        self.assertEqual(self.client.get(reverse('download',args=[first,one.pk])).status_code,404)

    def test_locked_upload_rejected_before_file_parser(self):
        with patch('messenger.uploads.LimitedTemporaryUploadHandler.new_file',side_effect=AssertionError('must not parse')):
            response=self.send(self.guest,1,content=b'locked')
        self.assertEqual(response.status_code,401)
        self.assertFalse(Message.objects.exists())

    def test_room_code_does_not_grant_admin_writes_or_private_access(self):
        self.unlock(self.guest,'room1','6666')
        pk=self.send(self.guest,1,content=b'file').json()['id']
        attachment=Attachment.objects.get(message_id=pk)
        self.assertEqual(self.guest.post(reverse('room_delete',args=[1,pk])).status_code,403)
        self.assertEqual(self.guest.post(reverse('room_forward',args=[1,pk,attachment.pk])).status_code,302)
        self.assertEqual(self.guest.post(reverse('drive_upload'),{'files':SimpleUploadedFile('no.txt',b'x')}).status_code,401)
        self.assertFalse(CloudFile.objects.exists())

    def test_admin_bypasses_all_gates_and_can_manage_room_messages(self):
        for number in (1,2,3):
            self.assertEqual(self.client.get(reverse('room',args=[number])).status_code,200)
        pk=self.send(self.client,3,content=b'publish-one-copy').json()['id']
        attachment=Attachment.objects.get(message_id=pk)
        before=set(self.root.rglob('*'))
        response=self.client.post(reverse('room_forward',args=[3,pk,attachment.pk]))
        self.assertEqual(response.status_code,201)
        self.assertEqual(before,set(self.root.rglob('*')))
        self.assertEqual(self.client.post(reverse('room_delete',args=[3,pk])).status_code,204)
        download=self.client.get(reverse('drive_download',args=[response.json()['id']]))
        self.assertEqual(download.status_code,200)
        download.close()

    def test_download_gate_protects_original_thumbnail_and_direct_url(self):
        image=io.BytesIO(); Image.new('RGB',(10,10),'white').save(image,'PNG')
        response=self.client.post('/drive/upload/',{'files':SimpleUploadedFile('image.png',image.getvalue()),'request_id':str(uuid.uuid4())})
        self.assertEqual(response.status_code,201)
        entry=CloudFile.objects.get()
        download=reverse('drive_download',args=[entry.pk]); preview=reverse('drive_preview',args=[entry.pk])
        self.assertEqual(self.guest.get(download).status_code,302)
        self.assertEqual(self.guest.get(preview).status_code,403)
        self.unlock(self.guest,'room3','8888')
        self.assertEqual(self.guest.get(download).status_code,302)
        self.unlock(self.guest,'drive','888')
        response=self.guest.get(download)
        self.assertEqual(b''.join(response.streaming_content),image.getvalue()); response.close()
        response=self.guest.get(preview); self.assertEqual(response['Content-Type'],'image/jpeg'); response.close()
        self.guest.post('/access/drive/lock/')
        self.assertEqual(self.guest.get(download).status_code,302)
        self.assertEqual(self.guest.get('/rooms/3/').status_code,200)

    def test_code_failures_throttled_per_ip_across_new_sessions(self):
        for _ in range(5):
            self.assertEqual(Client().post('/access/room1/',{'code':'wrong'}).status_code,400)
        response=Client().post('/access/room1/',{'code':'6666'},HTTP_ACCEPT='application/json')
        self.assertEqual(response.status_code,429)
        self.assertEqual(response['Retry-After'],'300')
        self.assertNotIn('access_grants',Client().session)

    def test_grants_expire_and_code_rotation_revokes_them(self):
        self.unlock(self.guest,'room1','6666')
        session=self.guest.session; grants=session['access_grants']; grants['room1']['until']=time.time()-1
        session['access_grants']=grants; session.save()
        self.assertEqual(self.guest.get('/rooms/1/').status_code,302)
        self.unlock(self.guest,'room1','6666')
        with override_settings(GATE_HASHES={**HASHES,'room1':make_password('new-code')}):
            self.assertEqual(self.guest.get('/rooms/1/').status_code,302)

    def test_safe_return_url_and_invalid_room(self):
        response=self.guest.post('/access/room1/',{'code':'6666','next':'https://evil.example/'},HTTP_ACCEPT='application/json')
        self.assertEqual(response.json()['redirect'],'/rooms/1/')
        self.assertEqual(self.guest.get('/rooms/4/').status_code,404)
        self.assertEqual(self.guest.get('/access/unknown/').status_code,404)

    def test_no_cross_room_request_id_reuse_leaks_message_id(self):
        key=uuid.uuid4(); first=self.send(self.client,1,request_id=key)
        self.assertEqual(first.status_code,201)
        self.unlock(self.guest,'room2','7777')
        response=self.send(self.guest,2,request_id=key)
        self.assertEqual(response.status_code,409)
        self.assertNotIn('id',response.json())

    def test_csrf_required_for_gate_room_send_and_cloud_mutations(self):
        strict=Client(enforce_csrf_checks=True)
        self.assertEqual(strict.post('/access/room1/',{'code':'6666'}).status_code,403)
        strict.get('/drive/'); csrf=strict.cookies['csrftoken'].value
        self.assertEqual(strict.post('/access/room1/',{'code':'6666'},HTTP_X_CSRFTOKEN=csrf).status_code,302)
        self.assertEqual(self.send(strict,1).status_code,403)
        self.assertEqual(strict.post('/rooms/1/messages/send/',{'text':'safe','request_id':str(uuid.uuid4())},HTTP_X_CSRFTOKEN=csrf).status_code,201)
        strict.force_login(self.user)
        self.assertEqual(strict.post('/drive/upload/',{'files':SimpleUploadedFile('x',b'x')}).status_code,403)

    def test_admin_cloud_upload_rename_revoke_and_download_filename(self):
        response=self.client.post('/drive/upload/',{'files':[SimpleUploadedFile('same.zip',b'one'),SimpleUploadedFile('same.zip',b'two')],'request_id':str(uuid.uuid4())})
        self.assertEqual(response.status_code,201)
        entries=list(CloudFile.objects.select_related('attachment'))
        self.assertEqual(len(entries),2)
        self.assertNotEqual(entries[0].attachment.stored_relative_path,entries[1].attachment.stored_relative_path)
        entry=entries[0]; original=entry.attachment.original_name
        url=reverse('drive_rename',args=[entry.pk])
        self.assertEqual(self.guest.post(url,{'name':'forbidden.zip'}).status_code,302)
        self.assertEqual(self.client.post(url,{'name':'renamed.zip'}).status_code,200)
        self.assertContains(self.guest.get('/drive/'),'renamed.zip')
        self.unlock(self.guest,'drive','888')
        response=self.guest.get(reverse('drive_download',args=[entry.pk]))
        self.assertIn('renamed.zip',response['Content-Disposition']); response.close()
        entry.attachment.refresh_from_db(); self.assertEqual(entry.attachment.original_name,original)
        for name in ('../outside','bad\nname','a/b'):
            self.assertEqual(self.client.post(url,{'name':name}).status_code,400)
        self.assertEqual(self.client.post(reverse('unpublish',args=[entry.pk])).status_code,204)
        self.assertEqual(self.guest.get(reverse('drive_download',args=[entry.pk])).status_code,404)
        self.assertTrue(safe_path(entry.attachment.stored_relative_path).is_file())

    def test_new_room_fields_preserve_private_history(self):
        message=Message.objects.create(message_type='text',text='legacy',sender_device='owner')
        self.assertEqual(message.space,'private')
        self.assertContains(self.client.get('/'),'legacy')
        self.assertNotContains(self.guest.get('/drive/'),'legacy')
