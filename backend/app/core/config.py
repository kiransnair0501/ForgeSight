from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


DEFAULT_ALLOWED_EXTENSIONS = ("pdf", "png", "jpg", "jpeg", "tif", "tiff")


def desktop_compute_threads() -> int | None:
    value = os.getenv("FORGESIGHT_COMPUTE_THREADS")
    if value is None:
        return None
    try:
        requested = int(value)
    except ValueError:
        requested = 2
    return max(1, min(requested, os.cpu_count() or 1))


def _csv_tuple(value: str | None, default: tuple[str, ...]) -> tuple[str, ...]:
    if not value:
        return default
    items = tuple(item.strip().lower() for item in value.split(",") if item.strip())
    return items or default


def _path_env(name: str, default: str | Path) -> Path:
    return Path(os.getenv(name, str(default))).expanduser()


@dataclass(frozen=True)
class Settings:
    app_name: str
    environment: str
    api_prefix: str
    database_url: str
    upload_storage_root: Path
    thumbnail_storage_root: Path
    processed_storage_root: Path
    max_upload_size_bytes: int
    allowed_upload_extensions: tuple[str, ...]
    preprocessing_target_long_edge: int
    preprocessing_max_pages: int
    cors_origins: tuple[str, ...]


@lru_cache
def get_settings() -> Settings:
    storage_root = _path_env("STORAGE_ROOT", "./storage")
    max_upload_mb = int(os.getenv("MAX_UPLOAD_MB", "100"))

    return Settings(
        app_name=os.getenv("APP_NAME", "Engineering Drawing Analysis Platform"),
        environment=os.getenv("APP_ENV", "development"),
        api_prefix=os.getenv("API_PREFIX", "/api/v1"),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./storage/app.db"),
        upload_storage_root=_path_env("UPLOAD_STORAGE_ROOT", storage_root / "uploads"),
        thumbnail_storage_root=_path_env("THUMBNAIL_STORAGE_ROOT", storage_root / "thumbnails"),
        processed_storage_root=_path_env("PROCESSED_STORAGE_ROOT", storage_root / "processed"),
        max_upload_size_bytes=max_upload_mb * 1024 * 1024,
        allowed_upload_extensions=_csv_tuple(
            os.getenv("ALLOWED_UPLOAD_EXTENSIONS"),
            DEFAULT_ALLOWED_EXTENSIONS,
        ),
        preprocessing_target_long_edge=int(os.getenv("PREPROCESSING_TARGET_LONG_EDGE", "3200")),
        preprocessing_max_pages=int(os.getenv("PREPROCESSING_MAX_PAGES", "20")),
        cors_origins=_csv_tuple(
            os.getenv("CORS_ORIGINS"),
            ("http://localhost:5173", "http://127.0.0.1:5173"),
        ),
    )
