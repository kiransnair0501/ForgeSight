from __future__ import annotations

from pathlib import PurePath

from app.core.config import Settings
from app.core.exceptions import UploadValidationError


FILE_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "pdf": (b"%PDF",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "tif": (b"II*\x00", b"MM\x00*"),
    "tiff": (b"II*\x00", b"MM\x00*"),
}


class UploadFileValidator:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def validate_filename(self, filename: str | None) -> str:
        clean_name = PurePath(filename or "").name
        if not clean_name:
            raise UploadValidationError("A filename is required.")

        suffix = PurePath(clean_name).suffix.lower().lstrip(".")
        if suffix not in self._settings.allowed_upload_extensions:
            allowed = ", ".join(sorted(self._settings.allowed_upload_extensions))
            raise UploadValidationError(f"Unsupported drawing type. Allowed types: {allowed}.")
        return suffix

    def validate_signature(self, extension: str, header: bytes) -> None:
        signatures = FILE_SIGNATURES.get(extension)
        if not signatures:
            raise UploadValidationError("Unsupported drawing type.")
        if not any(header.startswith(signature) for signature in signatures):
            raise UploadValidationError("The uploaded file does not match its extension.")
