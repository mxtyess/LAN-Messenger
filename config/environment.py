"""All filesystem and environment defaults live here, never in views/models."""
import os
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = Path('D:/LAN-Messenger-Data')
DEFAULT_STORAGE_ROOT = Path('D:/share/LAN-Messenger-Uploads')
APP_DATA_DIR = Path(os.environ.get('APP_DATA_DIR', DEFAULT_DATA_DIR)).resolve()
load_dotenv(APP_DATA_DIR / '.env', override=False)
# The location of .env is selected by the process environment, not by .env itself.
if Path(os.environ.get('APP_DATA_DIR', APP_DATA_DIR)).resolve() != APP_DATA_DIR:
    raise RuntimeError('APP_DATA_DIR in .env must match the directory containing .env')
FILE_STORAGE_ROOT = Path(os.environ.get('FILE_STORAGE_ROOT', DEFAULT_STORAGE_ROOT)).absolute()
TIME_ZONE = os.environ.get('TIME_ZONE', 'Asia/Shanghai')
ZoneInfo(TIME_ZONE)
MAX_UPLOAD_SIZE = int(os.environ.get('MAX_UPLOAD_SIZE', '524288000'))
SERVER_HOST = os.environ.get('SERVER_HOST', '127.0.0.1')
SERVER_PORT = int(os.environ.get('SERVER_PORT', '8000'))


def flag(name):
    return os.environ.get(name, 'False').lower() in ('true', '1', 'yes')


def prepare_directories():
    # Enforce isolation from the entire shared parent, not just the upload folder.
    shared_parent = FILE_STORAGE_ROOT.parent
    if FILE_STORAGE_ROOT.name != 'LAN-Messenger-Uploads':
        raise RuntimeError('Storage must be the dedicated LAN-Messenger-Uploads directory')
    if not shared_parent.is_dir():
        raise RuntimeError('Existing SMB root is missing; this application will not create it')
    if APP_DATA_DIR == shared_parent or APP_DATA_DIR.is_relative_to(shared_parent):
        raise RuntimeError('Private data cannot be placed inside the shared root')
    if FILE_STORAGE_ROOT.is_relative_to(APP_DATA_DIR) or APP_DATA_DIR.is_relative_to(BASE_DIR):
        raise RuntimeError('Keep code, private data and shared uploads separate')
    for directory in (APP_DATA_DIR, FILE_STORAGE_ROOT, APP_DATA_DIR / 'logs',
                      APP_DATA_DIR / 'backups', APP_DATA_DIR / 'tmp'):
        directory.mkdir(parents=False, exist_ok=True)
        if directory.is_symlink() or directory.is_junction():
            raise RuntimeError(f'Reparse points are not allowed: {directory}')
        with tempfile.TemporaryFile(dir=directory) as probe:
            probe.write(b'check')
            probe.seek(0)
            if probe.read() != b'check':
                raise RuntimeError(f'Directory is not readable/writable: {directory}')


prepare_directories()
