# Engineering Drawing Analysis Platform

ForgeSight is a local-first engineering drawing review assistant. It accepts PDF and image drawings, preprocesses them, extracts OCR candidates, uses drawing-space layout to improve matching, and gives a reviewer an auditable surface for accepting, rejecting, or correcting results.

Implemented slices are **Module 1: Document Upload**, **Module 2: Image Processing**, and **Module 3: OCR and drawing-space features**.

## Project At A Glance

| Area | Current implementation |
| --- | --- |
| Product workflow | Upload, preprocess, analyze, inspect overlays, review candidates |
| Backend | FastAPI, SQLAlchemy, OpenCV, OCR pipeline, local file storage |
| Frontend | React, TypeScript, Vite, Fluent-style responsive workspace |
| Distribution | Windows desktop executable that runs the local backend and frontend together |
| Evaluation | Public engineering-drawing fixtures, curated labels, OCR and layout-recovery metrics |

## Review Workflow

The main review surface combines the drawing canvas, candidate overlays, candidate categories, confidence scores, and OCR corrections in one view.

![ForgeSight desktop review workspace](docs/screenshots/forge-sight-review-desktop.png)

The responsive layout also works on smaller screens, although desktop-sized displays are recommended for dense technical drawings.

![ForgeSight responsive review workspace](docs/screenshots/forge-sight-review-mobile.png)

## Measured Results And Limits

The latest local v5 replay against the checked-in public fixtures achieved **82/89 exact OCR matches (92.1%)**. Layout-aware recovery added **2 expected tokens**, reaching **84/89 recovered tokens (94.4%)** on this small fixture set.

These figures are recall measurements, not a claim of 100% accuracy. The system still produces false positives from title blocks, notes, short numeric labels, and visually similar empty regions. Complex multi-view drawings can also miss small or rotated callouts. ForgeSight therefore presents candidates for human review rather than certifying dimensions or reconstructing CAD geometry.

![ForgeSight false-positive review context](docs/screenshots/forge-sight-false-positive-context.png)

Read the complete [accuracy findings and visual evidence](docs/accuracy-findings.md), including known issues, verification results, and next evaluation steps.

## Module 1 Design

The upload workflow is split into focused backend services:

- `UploadFileValidator` checks extensions and file signatures for PDF, PNG, JPG, and TIFF.
- `FileStorageService` creates safe per-upload storage paths.
- `ThumbnailService` generates normalized PNG thumbnails from images and first-page PDFs.
- `DrawingUploadService` streams files to disk, enforces size limits, hashes content, creates thumbnails, and persists metadata.
- `DrawingRepository` isolates SQLAlchemy persistence.
- `uploads` router exposes REST endpoints for upload, listing, metadata lookup, thumbnails, and file download.

The frontend provides a responsive upload workspace with drag-and-drop, upload progress, recent uploads, thumbnails, intake metrics, and a saved-analysis review panel.

## Module 1 Algorithm

1. Receive a multipart drawing upload.
2. Validate filename and allowed extension.
3. Stream the file in chunks while enforcing the configured size limit.
4. Compute a SHA-256 digest during streaming.
5. Validate magic bytes against the claimed extension.
6. Generate a 320 by 240 thumbnail.
7. Store metadata in the `drawings` table.
8. Return URLs for thumbnail preview and file retrieval.

## Why This Approach

Chunked writes avoid loading large drawings into memory. Signature validation catches common disguised-file cases before downstream CV/OCR modules see the file. The services are intentionally small so later modules can reuse the same drawing records and storage paths.

## Run Locally

Backend:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Windows Desktop Build

The backend can serve the production frontend, so a Windows build runs the complete workspace from one local executable:

```powershell
.\desktop\build-windows.ps1
```

The build requires the backend virtual environment and frontend npm dependencies described above. It writes `artifacts/windows/ForgeSight/ForgeSight.exe`; keep the whole `ForgeSight` folder together when moving or distributing it. See [docs/windows-desktop-build.md](docs/windows-desktop-build.md) for runtime storage and first-run OCR model details.

## Tests

```bash
cd backend
pytest
```

Coverage includes upload validation and API ingestion, image preprocessing, PDF page rendering, and processed artifact serving. Real-drawing smoke testing is documented in [docs/module-02-image-processing.md](docs/module-02-image-processing.md); it validates processing behavior, not dimension-recognition accuracy.

Run the public full-page accuracy benchmark with the backend virtual environment:

```powershell
backend\.venv\Scripts\python.exe -X utf8 backend\scripts\evaluate_public_drawings.py
```

It analyzes seven public engineering drawings through the production API path using temporary storage and writes OCR recall and layout recovery for curated labels to `artifacts/benchmarks/public-mechvqa-current.json`. Fixture provenance, license, and label scope are recorded in `test-fixtures/public-engineering-drawings`.

## Next Improvements

- Add antivirus scanning hook before persistence.
- Store files in S3-compatible object storage for production.
- Add resumable uploads for very large drawing packages.
- Build a broader human-reviewed OCR/dimension ground-truth set and report confidence intervals.
- Add dimension association, scale calibration, geometric constraints, and CAD export only after labeled evaluation.

## Module 2

The OpenCV preprocessing pipeline is documented in [docs/module-02-image-processing.md](docs/module-02-image-processing.md). OCR, dimension candidates, geometry primitives, persistence, UI overlays, and the current accuracy boundary are documented in [docs/module-03-drawing-analysis.md](docs/module-03-drawing-analysis.md). See the [accuracy findings and visual evidence](docs/accuracy-findings.md) for the latest measured results and known false-positive cases.
