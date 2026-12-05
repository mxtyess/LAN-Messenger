from django.conf import settings
from django.core.files.uploadhandler import StopUpload, TemporaryFileUploadHandler

class LimitedTemporaryUploadHandler(TemporaryFileUploadHandler):
    """Disk-only multipart parser; reject oversized streams even without Content-Length."""
    chunk_size = 64 * 1024

    def new_file(self, *args, **kwargs):
        self.received = 0
        super().new_file(*args, **kwargs)

    def receive_data_chunk(self, raw_data, start):
        self.received += len(raw_data)
        self.request._upload_total = getattr(self.request, '_upload_total', 0) + len(raw_data)
        if self.received > settings.MAX_UPLOAD_SIZE or self.request._upload_total > settings.MAX_UPLOAD_SIZE:
            self.request.upload_too_large = True
            self.file.close()
            raise StopUpload(connection_reset=False)
        return super().receive_data_chunk(raw_data, start)
