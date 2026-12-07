# Module 3: OCR and Drawing-Space Features

Module 3 analyzes each page locally. RapidOCR reads a CLAHE-enhanced grayscale companion to retain faint dimension marks; OpenCV geometry runs against the high-contrast binary page. RapidOCR returns text polygons and confidence scores. The parser emits reviewable dimension-like callouts (diameter, radius, angle, thread, linear, and numeric candidates). OpenCV adds probabilistic line segments and circular-feature candidates, all in processed-image pixels.

The workspace starts analysis with `POST /api/v1/drawings/{drawing_id}/analysis-jobs` (HTTP 202), polls `GET /api/v1/drawings/analysis-jobs/current`, and can request a stop with `POST /api/v1/drawings/analysis-jobs/{job_id}/cancel`. One drawing can be analyzed or preprocessed at a time in the local service. A stop takes effect at the next page boundary; once saving begins, the new result is committed as one run. Job state survives a browser refresh but is not stored across application restarts.

Retrieve saved pages with `GET /api/v1/drawings/{drawing_id}/analysis`. The synchronous POST to the same endpoint remains available for scripts. Successful reruns replace a drawing's previous analysis; stopped and failed reruns leave it intact. An analysis or preprocessing request that would discard manual reviews requires `?replace_reviewed=true`. Reprocessing invalidates saved analysis because the old overlays refer to a different page artifact. Model files are cached in the Python environment (or bundled in the EXE); they are not stored in the repository.

The web workspace overlays OCR polygons and geometry candidates over the processed raster, lists confidence-bearing dimension candidates, supports multi-page navigation, and exports the stored result as JSON. OCR blocks can be marked verified, corrected, or rejected; missed text can be added by drawing a box on the page. These human decisions persist with the page and update the dimension candidates. A drawing can be opened directly with `?drawing=<drawing_id>`.

Overlapping detections with identical normalized text are deduplicated. Conflicting reads at the same location are retained instead of silently discarding a lower-confidence alternative; square-fit callouts such as `□12 H10` are exposed as square dimension candidates for review.

The candidate parser matches complete callouts so numbers inside standard references, revision labels, and drawing IDs are not extracted in isolation. It preserves visible fractions, fit suffixes, angles with counts, ranges, and written tolerances. A bounded binary crop re-read proposes a missing diameter symbol on a bare fit only when two crops agree and the rest of the callout is unchanged. The original OCR read remains available.

For stacked tolerances, the layout check can join an OCR-read nominal value, upper deviation, and lower deviation when the three boxes align. These candidates include `component_ocr_ids` and do not replace OCR text. The check cannot fill in an unreadable number or recover a missing fragment. A standalone metadata number can still resemble a legitimate numeric callout.

## Accuracy Boundary

These outputs are candidates, not verified dimensions or reconstructed CAD. The service reads visible tolerance text but does not infer missing tolerances, drawing scale, units, datums, topology, or 3D geometry. OCR confidence is a model score, not a probability that a parsed engineering dimension is correct. Long linework can produce duplicate segments; circular detections are heuristic.

The repository includes seven public MechVQA validation drawings with manually transcribed critical dimension labels under `test-fixtures/public-engineering-drawings`. The dataset card identifies the source and Apache-2.0 license; the fixture folder contains the license text, source-hash prefixes in filenames, and the label manifest. These are full drawing pages and span bilingual GD&T, multi-view/assembly drawings, parameter tables, and a simple orthographic drawing. The labels are a curated subset, not exhaustive text-box ground truth.

Run the complete upload → preprocessing → OCR → candidate/geometry path in an isolated temporary database and storage directory:

```powershell
backend\.venv\Scripts\python.exe -X utf8 backend\scripts\evaluate_public_drawings.py
```

The report defaults to `artifacts/benchmarks/public-mechvqa-current.json`. It reports normalized exact OCR recall and additional callouts assembled from layout evidence. The metadata spot check counts candidates from known standard-reference text on one drawing. Neither check measures overall precision because the rest of each page has not been exhaustively transcribed. The MechVQA question-answer benchmark is not bounding-box OCR or geometry ground truth.

### End-to-End Check

The [v5 regression report](../reports/public-mechvqa-accuracy-v5.md) found 82 of 89 curated callouts by OCR alone and 84 of 89 with layout recovery, versus 81 of 89 in the [v4 baseline](../reports/public-mechvqa-accuracy.md). A finite public sample cannot establish 100% general accuracy. For safety-critical use, every extracted callout needs independent verification against the source drawing and the applicable engineering standard.

## Runtime and Tests

Install backend dependencies with `pip install -r requirements.txt`. The first analysis needs network access for RapidOCR model weights unless they are already cached. The deterministic test suite mocks OCR at the API boundary and separately tests parsing and OpenCV primitives:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

The desktop launcher limits OpenCV and ONNX Runtime's per-operation CPU parallelism to two threads by default. OCR remains CPU-bound and a dense page can still take time. This does not skip passes or replace model weights.
