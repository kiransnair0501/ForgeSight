# Module 3: OCR and Drawing-Space Features

Module 3 analyzes each page locally. RapidOCR reads a CLAHE-enhanced grayscale companion to retain faint dimension marks; OpenCV geometry runs against the high-contrast binary page. RapidOCR returns text polygons and confidence scores. The parser emits reviewable dimension-like callouts (diameter, radius, angle, thread, linear, and numeric candidates). OpenCV adds probabilistic line segments and circular-feature candidates, all in processed-image pixels.

Run analysis with `POST /api/v1/drawings/{drawing_id}/analysis`; retrieve the persisted pages with `GET /api/v1/drawings/{drawing_id}/analysis`. A new analysis replaces the previous run for that drawing. Reprocessing invalidates saved analysis because its image coordinates refer to the old page artifact. Model files are fetched by RapidOCR on first use and cached in the Python environment; they are not stored in the repository.

The web workspace overlays OCR polygons and geometry candidates over the processed raster, lists confidence-bearing dimension candidates, supports multi-page navigation, and exports the stored result as JSON. OCR blocks can be marked verified, corrected, or rejected; missed text can be added by drawing a box on the page. These human decisions persist with the page and update the dimension candidates. A drawing can be opened directly with `?drawing=<drawing_id>`.

Overlapping detections with identical normalized text are deduplicated. Conflicting reads at the same location are retained instead of silently discarding a lower-confidence alternative; square-fit callouts such as `□12 H10` are exposed as square dimension candidates for review.

## Accuracy Boundary

These outputs are candidates, not verified dimensions or reconstructed CAD. The service does not infer drawing scale, units, datums, topology, tolerances, or 3D geometry. OCR confidence is the OCR model's score and is not a probability that a parsed engineering dimension is correct. Long linework can produce duplicate segments; circular detections are heuristic.

The repository includes seven public MechVQA validation drawings with manually transcribed critical dimension labels under `test-fixtures/public-engineering-drawings`. The dataset card identifies the source and Apache-2.0 license; the fixture folder contains the license text, source-hash prefixes in filenames, and the label manifest. These are full drawing pages and span bilingual GD&T, multi-view/assembly drawings, parameter tables, and a simple orthographic drawing. The labels are a curated subset, not exhaustive text-box ground truth.

Run the complete upload → preprocessing → OCR → candidate/geometry path in an isolated temporary database and storage directory:

```powershell
backend\.venv\Scripts\python.exe -X utf8 backend\scripts\evaluate_public_drawings.py
```

The report is written to `reports/public-mechvqa-accuracy.json`. It reports exact recall only for the curated dimension labels; it does not claim OCR precision because the rest of each page has not been exhaustively transcribed. The MechVQA question-answer benchmark is not bounding-box OCR or geometry ground truth. Expand independently reviewed labels across drawings, orientations, scan quality, languages, and dimension conventions before using aggregate accuracy claims.

### Current End-to-End Check

The seven-image, 89-label batch currently finds 81 callouts (91.0% exact recall). Four pages scored 100% on their curated labels; the complex linkage, gearbox, and multi-part sheets retain misses. Remaining labeled misses include stacked tolerance strings (`36+0.020/0`, `26+0.020/0`), diameter symbols, and callouts `Ø75H7` and `2xØ4`. The label subset is not exhaustive and does not support precision or a general accuracy claim. The evaluation exposed and fixed two sources of undercounting: lossy symbol normalization and text-agnostic overlap suppression. A separate binary full-page OCR pass recovered additional symbol-bearing labels. A finite public sample still cannot establish 100% general accuracy. For safety-critical use, every extracted callout needs independent verification against the source drawing and the applicable engineering standard.

## Runtime and Tests

Install backend dependencies with `pip install -r requirements.txt`. The first analysis needs network access for RapidOCR model weights unless they are already cached. The deterministic test suite mocks OCR at the API boundary and separately tests parsing and OpenCV primitives:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

For deployment, multi-page OCR should run as a background job with progress and resource limits; the current request is synchronous and CPU-bound.
