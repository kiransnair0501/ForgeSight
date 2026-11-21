from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.core.config import Settings
from app.core.exceptions import ThumbnailGenerationError, UploadValidationError
from app.models.drawing import Drawing
from app.repositories.drawing_repository import DrawingRepository
from app.services.file_validator import UploadFileValidator
from app.services.storage_service import FileStorageService
from app.services.thumbnail_service import ThumbnailService


class DrawingUploadService:
    CHUNK_SIZE_BYTES = 1024 * 1024

    def __init__(
        self,
        settings: Settings,
        repository: DrawingRepository,
        storage: FileStorageService,
        thumbnails: ThumbnailService,
        validator: UploadFileValidator,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._storage = storage
        self._thumbnails = thumbnails
        self._validator = validator

    async def ingest(self, upload: UploadFile) -> Drawing:
        extension = self._validator.validate_filename(upload.filename)
        drawing_id = str(uuid.uuid4())
        target_path = self._storage.target_path(
            drawing_id=drawing_id,
            original_filename=upload.filename or "drawing",
            extension=extension,
        )

        try:
            file_size, sha256, header = await self._stream_to_disk(upload, target_path)
            if file_size == 0:
                raise UploadValidationError("Uploaded drawing is empty.")
            self._validator.validate_signature(extension, header)
            thumbnail_path = self._thumbnails.create_thumbnail(target_path, drawing_id, extension)
        except UploadValidationError:
            self._storage.delete_file(target_path)
            raise
        except ThumbnailGenerationError as exc:
            self._storage.delete_file(target_path)
            raise UploadValidationError(str(exc), status_code=422) from exc

        drawing = Drawing(
            id=drawing_id,
            original_filename=upload.filename or target_path.name,
            stored_filename=target_path.name,
            content_type=upload.content_type or "application/octet-stream",
            file_extension=extension,
            file_size_bytes=file_size,
            sha256=sha256,
            storage_path=str(target_path),
            thumbnail_path=str(thumbnail_path),
            upload_status="stored",
        )
        return self._repository.add(drawing)

    async def _stream_to_disk(self, upload: UploadFile, target_path: Path) -> tuple[int, str, bytes]:
        digest = hashlib.sha256()
        total_size = 0
        header = b""

        with target_path.open("wb") as target_file:
            while True:
                chunk = await upload.read(self.CHUNK_SIZE_BYTES)
                if not chunk:
                    break
                if not header:
                    header = chunk[:16]
                total_size += len(chunk)
                if total_size > self._settings.max_upload_size_bytes:
                    raise UploadValidationError("Uploaded drawing exceeds the configured size limit.", 413)
                digest.update(chunk)
                target_file.write(chunk)

        return total_size, digest.hexdigest(), header
