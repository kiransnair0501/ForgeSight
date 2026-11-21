# Module 2: Image Processing

## Scope

Module 2 converts uploaded engineering drawings into stable, OCR-ready page images. It supports raster drawings and PDF pages, and stores one preprocessing artifact per page.

## Pipeline

1. Load each page, with a configurable page limit.
2. Normalize raster pages to a configured long edge, capped at three-times upscaling.
3. Detect large quadrilateral page boundaries and apply perspective correction when appropriate.
4. Convert to grayscale.
5. Apply mild non-local-means denoising to avoid erasing faint technical strokes.
6. Estimate skew with Hough lines and a foreground fallback.
7. Deskew when the estimated angle is meaningful.
8. Apply adaptive Gaussian thresholding tuned for thin and low-contrast linework.
9. Close small contour gaps and remove isolated speckle noise.
10. Save a PNG artifact and record dimensions, angle, contour count, and processing steps.

## API

- `POST /api/v1/drawings/{drawing_id}/preprocessing` runs or replaces preprocessing artifacts.
- `GET /api/v1/drawings/{drawing_id}/preprocessing` lists stored page artifacts.
- `GET /api/v1/drawings/preprocessing-artifacts/{artifact_id}/image` serves a processed page PNG.

## Design Choices

OpenCV is used for the deterministic image operations because it is fast, inspectable, and directly supports the future geometry and OCR stages. The pipeline emits binary, high-contrast PNGs while retaining enough metadata to diagnose preprocessing decisions. PDF rendering is isolated behind the page loader so a future renderer can be substituted without changing the preprocessing algorithm.

Perspective correction is applied only when the candidate quadrilateral contains other substantial drawing content. This avoids treating an internal part frame as the sheet boundary and cropping title blocks outside that frame. Reprocessing writes to a temporary run directory and switches database records only after all pages finish, so a failed retry leaves the previous artifacts available.

PDF pages are rendered close to the configured target resolution (with a bounded render scale) and yielded one at a time to keep multi-page, high-resolution jobs from retaining every decoded page in memory. The raster path uses lighter denoising and a less aggressive adaptive threshold than the initial version; this preserves faint dimensions and fine geometry found in scanned drawings.

## Configuration

- `PREPROCESSING_TARGET_LONG_EDGE` defaults to `3200` pixels.
- `PREPROCESSING_MAX_PAGES` defaults to `20` pages.
- `PROCESSED_STORAGE_ROOT` defaults to `./storage/processed`.

## Test Coverage

Synthetic tests cover faint linework, resolution normalization, title-block preservation, known-angle skew estimation, PDF target rendering, successful artifact replacement, and preservation of the previous artifact when a retry fails. A visual smoke test processed 18 raster drawings from the public [MechVQA benchmark](https://github.com/xiaofengShi/MechVQA): all 18 completed without exceptions, passed basic nonblank/ink-density checks, and retained their drawing frames and annotations on visual inspection. On this machine the batch took 65.5 seconds at the 3200-pixel target; timing is hardware-dependent. A benchmark drawing also passed full PDF upload, PDFium rendering, preprocessing, and artifact download as a 3200x2261 image. The images and outputs were kept outside the repository under the system temporary directory.

These checks validate upload, rendering, preprocessing, and artifact delivery, not semantic recognition accuracy. The current repository implements upload and image preprocessing, not OCR, dimension extraction, tolerance interpretation, part segmentation, or CAD reconstruction. A labeled set with ground-truth dimensions and geometry is required before reporting recognition accuracy.

## Future Improvements

- Add a confidence score for skew and perspective detection.
- Preserve an optional grayscale intermediate for OCR diagnostics.
- Add page-level job status for Celery/Redis execution.
- Add document orientation detection for rotated title blocks.
- Add visual diff tooling for tuning preprocessing parameters against a labeled corpus.
