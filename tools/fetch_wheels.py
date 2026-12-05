"""Fetch official PyPI wheels through Python's existing system connection settings."""
import concurrent.futures
import hashlib
import json
import urllib.request
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1] / '.wheels-verified'
root.mkdir(exist_ok=True)
packages = {'Django':'5.2.19', 'waitress':'3.0.2', 'python-dotenv':'1.2.1',
            'Pillow':'12.1.1', 'asgiref':None, 'sqlparse':None, 'tzdata':None}
if len(sys.argv) > 1:
    packages = {name:version for name,version in packages.items() if name.lower() in [x.lower() for x in sys.argv[1:]]}

def fetch(pair):
    name, version = pair
    url = f'https://pypi.org/pypi/{name}/' + (f'{version}/' if version else '') + 'json'
    with urllib.request.urlopen(url,timeout=30) as response:
        data = json.load(response)
    candidates = [item for item in data['urls'] if item['filename'].endswith('.whl') and
                  ('py3-none-any' in item['filename'] or 'cp313-cp313-win_amd64' in item['filename'])]
    assert len(candidates) == 1, (name, [x['filename'] for x in candidates])
    wheel = candidates[0]
    path = root / wheel['filename']
    size = wheel['size']
    if size > 1024 * 1024:
        # Short range requests avoid long-lived CDN connections stalling on this network.
        with path.open('wb') as output:
            output.truncate(size)
        def segment(start):
            end = min(start + 256 * 1024, size) - 1
            for attempt in range(4):
                url = wheel['url'] if attempt % 2 == 0 else wheel['url'].replace('https://files.pythonhosted.org','https://pypi.tuna.tsinghua.edu.cn')
                request = urllib.request.Request(url,headers={'Range':f'bytes={start}-{end}'})
                try:
                    with urllib.request.urlopen(request,timeout=20) as source:
                        assert source.status == 206
                        content = source.read()
                    break
                except Exception:
                    if attempt == 3:
                        raise
            assert len(content) == end-start+1
            with path.open('r+b') as output:
                output.seek(start)
                output.write(content)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as segments:
            list(segments.map(segment,range(0,size,256*1024)))
    else:
        with urllib.request.urlopen(wheel['url'],timeout=120) as source, path.open('wb') as output:
            while chunk := source.read(1024*256):
                output.write(chunk)
    with path.open('rb') as source:
        assert hashlib.file_digest(source,'sha256').hexdigest() == wheel['digests']['sha256']
    print(wheel['filename'], 'SHA256 verified', flush=True)

with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(fetch,packages.items()))
