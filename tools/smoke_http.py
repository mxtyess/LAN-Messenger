"""Local live-Waitress tests. Test records are removed only after restart verification."""
import argparse
import ctypes
import hashlib
import http.client
import io
import json
import os
import re
import sys
import threading
import time
import uuid
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from config import settings
from django.contrib.auth import get_user_model
from messenger.models import Message
from messenger.storage import remove_owned_files, safe_path
from PIL import Image

STATE = settings.APP_DATA_DIR / 'http-smoke-state.json'
REPORT = settings.APP_DATA_DIR / 'logs' / 'http-smoke-results.json'

class Browser:
    def __init__(self):
        self.cookies = {}

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection(settings.SERVER_HOST, settings.SERVER_PORT, timeout=600)
        combined = {'Cookie': '; '.join(f'{k}={v}' for k, v in self.cookies.items())}
        combined.update(headers or {})
        connection.request(method, path, body, combined)
        response = connection.getresponse()
        for name, value in response.getheaders():
            if name.lower() == 'set-cookie':
                cookie = SimpleCookie(value)
                self.cookies.update({k: v.value for k, v in cookie.items()})
        content = response.read()
        status, response_headers = response.status, dict(response.getheaders())
        connection.close()
        return status, content, response_headers

    def login(self, username=None, password=None):
        credentials = ({'username': username, 'password': password} if username is not None else
                       json.loads((settings.APP_DATA_DIR / 'initial-admin.json').read_text(encoding='utf-8')))
        status, content, _ = self.request('GET', '/accounts/login/')
        assert status == 200
        token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', content).group(1).decode()
        status, _, _ = self.request('POST', '/accounts/login/', urlencode({**{k: credentials[k] for k in ('username','password')}, 'csrfmiddlewaretoken': token}), {'Content-Type': 'application/x-www-form-urlencoded'})
        assert status == 302, status

    def text(self, content):
        data = urlencode({'text': content, 'request_id': str(uuid.uuid4())})
        status, body, _ = self.request('POST', '/messages/send/', data,
            {'Content-Type': 'application/x-www-form-urlencoded', 'X-CSRFToken': self.cookies['csrftoken'], 'User-Agent': 'Windows live verification'})
        assert status == 201, (status, body[:200])
        return json.loads(body)['id']

    def file(self, filename, size, pattern):
        boundary = '----lan-smoke-' + uuid.uuid4().hex
        request_id = str(uuid.uuid4())
        start = (f'--{boundary}\r\nContent-Disposition: form-data; name="request_id"\r\n\r\n{request_id}\r\n'
                 f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{filename}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()
        end = f'\r\n--{boundary}--\r\n'.encode()
        connection = http.client.HTTPConnection(settings.SERVER_HOST, settings.SERVER_PORT, timeout=600)
        connection.putrequest('POST', '/messages/send/')
        for key, value in {'Content-Type': f'multipart/form-data; boundary={boundary}', 'Content-Length': str(len(start)+size+len(end)), 'Cookie': '; '.join(f'{k}={v}' for k,v in self.cookies.items()), 'X-CSRFToken': self.cookies['csrftoken'], 'User-Agent': 'Windows streaming verification'}.items():
            connection.putheader(key, value)
        connection.endheaders()
        connection.send(start)
        digest = hashlib.sha256()
        remaining = size
        while remaining:
            chunk = pattern[:min(remaining, len(pattern))]
            connection.send(chunk)
            digest.update(chunk)
            remaining -= len(chunk)
        connection.send(end)
        response = connection.getresponse()
        data = response.read()
        assert response.status == 201, (response.status, data[:200])
        connection.close()
        message_id = json.loads(data)['id']
        attachment = Message.objects.get(pk=message_id).attachments.get()
        assert attachment.size_bytes == size
        assert attachment.sha256 == digest.hexdigest()
        assert safe_path(attachment.stored_relative_path).is_relative_to(settings.FILE_STORAGE_ROOT)
        connection = http.client.HTTPConnection(settings.SERVER_HOST, settings.SERVER_PORT, timeout=600)
        connection.request('GET', f'/files/{message_id}/{attachment.pk}/download/', headers={'Cookie': '; '.join(f'{k}={v}' for k,v in self.cookies.items())})
        response = connection.getresponse()
        assert response.status == 200
        downloaded = hashlib.sha256()
        total = 0
        while chunk := response.read(64 * 1024):
            downloaded.update(chunk)
            total += len(chunk)
        connection.close()
        assert downloaded.hexdigest() == digest.hexdigest() and total == size
        return message_id, attachment.stored_relative_path


class Counters(ctypes.Structure):
    _fields_ = [('cb', ctypes.c_ulong), ('PageFaultCount', ctypes.c_ulong)] + [(name, ctypes.c_size_t) for name in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage','PrivateUsage')]

def sample_memory(pid, stop, values):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_bool, ctypes.c_ulong]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    handle = kernel.OpenProcess(0x410, False, pid)
    assert handle
    try:
        while not stop.is_set():
            counters = Counters()
            counters.cb = ctypes.sizeof(counters)
            assert psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
            values.append(counters.WorkingSetSize)
            stop.wait(.05)
    finally:
        kernel.CloseHandle(handle)


def verify_existing_share():
    baseline = json.loads((settings.APP_DATA_DIR / 'existing-share-baseline.json').read_text(encoding='utf-8-sig'))
    if isinstance(baseline, dict):
        baseline = [baseline]
    for entry in baseline:
        path = settings.FILE_STORAGE_ROOT.parent / entry['Name']
        assert path.stat().st_size == entry['Length']
        with path.open('rb') as stream:
            assert hashlib.file_digest(stream, 'sha256').hexdigest().upper() == entry['Hash']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--verify-restart', action='store_true')
    args = parser.parse_args()
    browser = Browser()
    browser.login()
    if args.verify_restart:
        state = json.loads(STATE.read_text(encoding='utf-8'))
        pid = json.loads((settings.APP_DATA_DIR / 'server.pid.json').read_text())['pid']
        assert pid != state['pid'], 'Server has not restarted'
        assert Message.objects.filter(pk__in=state['ids']).count() == len(state['ids'])
        assert state['text'].encode() in browser.request('GET','/messages/')[1]
        for message in Message.objects.filter(pk__in=state['ids']):
            for attachment in message.attachments.all():
                path = safe_path(attachment.stored_relative_path)
                with path.open('rb') as stream:
                    assert hashlib.file_digest(stream,'sha256').hexdigest() == attachment.sha256
        verify_existing_share()
        results = json.loads(REPORT.read_text())
        results['restart_persistence'] = 'PASS: fresh process, existing authenticated history and file hashes'
        for message in Message.objects.filter(pk__in=state['ids']):
            for attachment in message.attachments.all():
                remove_owned_files(attachment)
            message.delete()
        STATE.unlink()
        REPORT.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(results,ensure_ascii=False,indent=2))
        return
    assert not STATE.exists(), 'Previous smoke run state exists; verify restart first'
    ids = []
    marker = '验证记录 · 设备接力 ' + str(uuid.uuid4())[:8]
    ids.append(browser.text(marker))
    pid = json.loads((settings.APP_DATA_DIR / 'server.pid.json').read_text())['pid']
    state = {'pid': pid, 'ids': ids, 'text': marker}
    def checkpoint():
        STATE.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8')
    checkpoint()
    other = Browser(); other.login()
    assert marker.encode() in other.request('GET', '/messages/')[1]
    first_id, first_path = browser.file('same-name.zip', 123456, b'lan-data' * 8192)
    ids.append(first_id); checkpoint()
    next_id, next_path = browser.file('same-name.zip', 123457, b'different' * 8192)
    ids.append(next_id); checkpoint()
    assert first_path != next_path
    image = io.BytesIO(); Image.new('RGB',(1200,800),'#7775db').save(image,'PNG')
    image_id, _ = browser.file('verification-image.png',len(image.getvalue()),image.getvalue())
    ids.append(image_id); checkpoint()
    attachment = Message.objects.get(pk=image_id).attachments.get()
    assert browser.request('GET',f'/files/{image_id}/{attachment.pk}/preview/')[0] == 200
    assert Browser().request('GET',f'/files/{image_id}/{attachment.pk}/download/')[0] == 302
    values, stop = [], threading.Event()
    sampler = threading.Thread(target=sample_memory,args=(pid,stop,values)); sampler.start()
    started = time.perf_counter()
    try:
        big_id, _ = browser.file('streaming-500MiB.bin', 524288000, b'LAN-Messenger-integrity\x00' * 2700)
        ids.append(big_id); checkpoint()
    finally:
        stop.set(); sampler.join()
    assert values
    growth = max(values) - values[0]
    assert growth < 100 * 1024 * 1024, f'Unexpected resident growth: {growth}'
    verify_existing_share()
    assert Path(settings.DATABASES['default']['NAME']) == settings.APP_DATA_DIR / 'db.sqlite3'
    assert not list(settings.FILE_STORAGE_ROOT.parent.glob('*.sqlite3*'))
    results = {'multi_session_text': 'PASS', 'same_name_no_overwrite': 'PASS',
               'authenticated_download_preview': 'PASS', 'sha256_all_files': 'PASS',
               'streamed_file_bytes': 524288000, 'upload_download_seconds': round(time.perf_counter()-started,2),
               'server_baseline_MiB': round(values[0]/1048576,2), 'server_peak_MiB': round(max(values)/1048576,2),
               'server_growth_MiB': round(growth/1048576,2), 'memory_samples': len(values),
               'upload_root': str(settings.FILE_STORAGE_ROOT), 'db_path': str(settings.DATABASES['default']['NAME']),
               'existing_share_hashes': 'PASS', 'restart_persistence': 'PENDING'}
    REPORT.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(results,ensure_ascii=False,indent=2))

if __name__ == '__main__':
    main()
