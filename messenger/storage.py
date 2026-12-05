import hashlib
import logging
import re
import warnings
from pathlib import Path, PurePosixPath
from uuid import uuid4
from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError

logger = logging.getLogger(__name__)
PATH_PATTERN = re.compile(r'^\d{4}-\d{2}-\d{2}/[0-9a-f]{32}(?:\.[a-z0-9]{1,12})?$')
Image.MAX_IMAGE_PIXELS = 20_000_000


def safe_path(relative):
    if not PATH_PATTERN.fullmatch(relative):
        raise SuspiciousFileOperation('Invalid attachment path')
    configured_root = Path(settings.FILE_STORAGE_ROOT)
    if configured_root.is_symlink() or configured_root.is_junction():
        raise SuspiciousFileOperation('Storage reparse point')
    root = configured_root.resolve()
    path = root.joinpath(*PurePosixPath(relative).parts)
    for part in (root, path.parent, path):
        if part.is_symlink() or part.is_junction():
            raise SuspiciousFileOperation('Reparse points are forbidden')
    if not path.resolve().is_relative_to(root):
        raise SuspiciousFileOperation('Path outside upload storage')
    return path


def thumbnail_path(relative):
    path = safe_path(relative)
    return path.with_name(path.name + '.thumb.jpg')


def write_upload(upload):
    name = re.sub(r'[\x00-\x1f\x7f]', '', upload.name.replace('\\', '/').rsplit('/', 1)[-1])[:240] or 'file'
    suffix = Path(name).suffix.lower()
    if not re.fullmatch(r'\.[a-z0-9]{1,12}', suffix):
        suffix = ''
    relative = f'{timezone.localdate().isoformat()}/{uuid4().hex}{suffix}'
    target = safe_path(relative)
    target.parent.mkdir(exist_ok=True)
    # Recheck after mkdir; never overwrite even if a UUID were to collide.
    target = safe_path(relative)
    digest = hashlib.sha256()
    size = 0
    created = False
    try:
        with target.open('xb') as stream:
            created = True
            for chunk in upload.chunks(64 * 1024):
                size += len(chunk)
                if size > settings.MAX_UPLOAD_SIZE:
                    raise ValueError('附件超出大小限制')
                digest.update(chunk)
                stream.write(chunk)
        mime, thumbnail = make_thumbnail(target, relative)
        return dict(original_name=name, stored_relative_path=relative,
                    mime_type=mime, size_bytes=size, sha256=digest.hexdigest(), has_thumbnail=thumbnail)
    except BaseException:
        if created:
            target.unlink(missing_ok=True)
            thumbnail_path(relative).unlink(missing_ok=True)
        raise


def make_thumbnail(target, relative):
    # MIME for inline content is determined by decoding, never supplied by the browser.
    import mimetypes
    mime = mimetypes.guess_type(target.name)[0] or 'application/octet-stream'
    created_thumbnail = False
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(target) as original:
                if original.format not in ('PNG', 'JPEG', 'GIF', 'WEBP', 'BMP'):
                    return mime, False
                mime = Image.MIME.get(original.format, mime)
                thumb = ImageOps.exif_transpose(original)
                thumb.thumbnail((1280, 1280))
                with thumbnail_path(relative).open('xb') as output:
                    created_thumbnail = True
                    thumb.convert('RGB').save(output, 'JPEG', quality=82)
                return mime, True
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        if created_thumbnail:
            thumbnail_path(relative).unlink(missing_ok=True)
        return mime, False


def remove_owned_files(attachment):
    """Only derived UUID paths, never an original filename or the shared root."""
    for path in (safe_path(attachment.stored_relative_path), thumbnail_path(attachment.stored_relative_path)):
        if path.is_symlink() or path.is_junction():
            raise SuspiciousFileOperation('Reparse point')
        path.unlink(missing_ok=True)
