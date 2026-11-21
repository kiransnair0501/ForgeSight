from __future__ import annotations

import re
from pathlib import Path, PurePath

from app.core.config import Settings


class FileStorageService:
    def __init__(self, settings: Settings) -> None:
        self._upload_root = settings.upload_storage_root

    def ensure_root(self) -> None:
        self._upload_root.mkdir(parents=True, exist_ok=True)

    def target_path(self, drawing_id: str, original_filename: str, extension: str) -> Path:
        self.ensure_root()
        drawing_dir = self._upload_root / drawing_id
        drawing_dir.mkdir(parents=True, exist_ok=True)
        stem = PurePath(original_filename).stem or "drawing"
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "drawing"
        safe_stem = safe_stem[:80]
        return drawing_dir / f"{safe_stem}.{extension}"

    def delete_file(self, path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        finally:
            parent = path.parent
            try:
                if parent.exists() and not any(parent.iterdir()):
                    parent.rmdir()
            except OSError:
                pass
