from __future__ import annotations


class UploadValidationError(ValueError):
    """Raised when an uploaded drawing fails validation."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ThumbnailGenerationError(RuntimeError):
    """Raised when a thumbnail cannot be generated from a drawing file."""


class DrawingNotFoundError(LookupError):
    """Raised when a drawing ID does not exist."""


class PreprocessingError(RuntimeError):
    """Raised when image preprocessing cannot be completed."""


class ReviewedAnalysisError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("This drawing has saved reviews. Confirm replacement before running again.")
