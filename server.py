"""One owned server process, OS lock, PID metadata and constrained Waitress buffers."""
import json
import msvcrt
import os
import sys
from pathlib import Path
import time
import logging
from waitress import serve
from config.environment import APP_DATA_DIR
from config.network import local_lan_ipv4

if '--scheduled' in sys.argv:
    # Task Scheduler owns this long-running process, rather than a short launcher.
    # Keep diagnostics when no console is attached and preserve previous starts.
    sys.stdout = (APP_DATA_DIR / 'logs' / 'server.out.log').open(
        'a', encoding='utf-8', buffering=1)
    sys.stderr = (APP_DATA_DIR / 'logs' / 'server.err.log').open(
        'a', encoding='utf-8', buffering=1)
    logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')

if '--wait-network' in sys.argv:
    # A boot task may run before DHCP is ready. Load Django's exact Host list only afterwards.
    from config.environment import SERVER_HOST, flag
    logging.basicConfig(filename=str(APP_DATA_DIR / 'logs' / 'autostart.log'),
                        level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    if SERVER_HOST == '0.0.0.0' and flag('AUTO_ALLOWED_HOSTS'):
        deadline = time.monotonic() + 180
        while not local_lan_ipv4():
            if time.monotonic() >= deadline:
                logging.error('No LAN address after waiting three minutes at boot')
                raise SystemExit(1)
            time.sleep(5)
from config.wsgi import application
from config import settings
from config.network import access_urls

def main():
    lock_path = settings.APP_DATA_DIR / 'server.lock'
    lock = lock_path.open('a+b')
    lock.seek(0)
    lock.write(b'0')
    lock.flush()
    lock.seek(0)
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        print('LAN Messenger is already running.', file=sys.stderr)
        return 1
    pid_path = settings.APP_DATA_DIR / 'server.pid.json'
    pid_path.write_text(json.dumps({'pid': os.getpid(), 'script': str(Path(__file__).resolve()),
                                    'python': sys.executable,
                                    'base_python': sys._base_executable}), encoding='utf-8')
    # Waitress spools request bodies too; keep all temp files in the private data directory.
    import tempfile
    tempfile.tempdir = str(settings.APP_DATA_DIR / 'tmp')
    try:
        print(f'MXT NB! listening on {settings.SERVER_HOST}:{settings.SERVER_PORT}', flush=True)
        for url in access_urls(settings.SERVER_HOST, settings.SERVER_PORT):
            print(f'Open {url}', flush=True)
        serve(application, host=settings.SERVER_HOST, port=settings.SERVER_PORT,
              threads=int(os.environ.get('WAITRESS_THREADS', '4')), connection_limit=32,
              inbuf_overflow=512 * 1024, outbuf_overflow=1024 * 1024,
              outbuf_high_watermark=2 * 1024 * 1024,
              max_request_body_size=settings.MAX_REQUEST_SIZE, channel_timeout=300,
              expose_tracebacks=False, ident='LAN Messenger')
    finally:
        pid_path.unlink(missing_ok=True)
        lock.close()
    return 0

if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception:
        logging.exception('MXT server failed')
        raise
