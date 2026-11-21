# Module 1: Document Upload

## Scope

This module accepts engineering drawings in PDF, PNG, JPG, and TIFF formats. It stores each upload, generates a thumbnail, and records metadata for future OCR, CV, costing, DFM, search, and assistant modules.

## API

- `POST /api/v1/uploads` uploads one drawing through multipart form field `file`.
- `GET /api/v1/uploads` returns recent drawings.
- `GET /api/v1/uploads/{drawing_id}` returns drawing metadata.
- `GET /api/v1/uploads/{drawing_id}/thumbnail` returns the generated thumbnail.
- `GET /api/v1/uploads/{drawing_id}/file` returns the original drawing.

## Data Captured

- Drawing ID
- Original filename
- Stored filename
- Content type
- Extension
- File size
- SHA-256 digest
- Storage path
- Thumbnail path
- Upload status
- Creation timestamp

## Failure Handling

Invalid extensions, empty files, disguised files, oversize payloads, and thumbnail failures return explicit HTTP errors. Partially written upload files are deleted before the error is returned.

## Future Module Hooks

The persisted drawing ID becomes the stable foreign key for preprocessing, OCR results, geometry extraction, recognized features, inspection reports, DFM warnings, cost estimates, and chat history.
