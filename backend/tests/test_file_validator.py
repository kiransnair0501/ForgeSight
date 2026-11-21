from __future__ import annotations

import pytest

from app.core.exceptions import UploadValidationError
from app.services.file_validator import UploadFileValidator


def test_validator_accepts_configured_drawing_extensions(test_settings) -> None:
    validator = UploadFileValidator(test_settings)

    assert validator.validate_filename("bracket.PDF") == "pdf"
    assert validator.validate_filename("housing drawing.tiff") == "tiff"


def test_validator_rejects_unsupported_extension(test_settings) -> None:
    validator = UploadFileValidator(test_settings)

    with pytest.raises(UploadValidationError):
        validator.validate_filename("part.step")


def test_validator_rejects_signature_mismatch(test_settings) -> None:
    validator = UploadFileValidator(test_settings)

    with pytest.raises(UploadValidationError):
        validator.validate_signature("png", b"%PDF-1.7")
