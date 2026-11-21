# Public Engineering Drawing Validation Set

Seven full-page raster drawings from the validation split of [MechVQA](https://huggingface.co/datasets/XiaofengAlg/MechVQA), downloaded for local testing. The upstream dataset card declares Apache-2.0; its license text is included here. Filenames contain the first eight hex characters of each source image's SHA-256 digest, and the benchmark verifies those prefixes before analysis.

`ground_truth.json` contains manually transcribed, curated dimension callouts for recall checks. It is not exhaustive OCR or bounding-box ground truth; unrelated title blocks, notes, and bill-of-materials text are intentionally not labeled. MechVQA's question/answer annotations are not used as OCR labels.

Run the full upload, preprocessing, OCR, and geometry pipeline from the repository root:

```powershell
backend\.venv\Scripts\python.exe -X utf8 backend\scripts\evaluate_public_drawings.py
```

The benchmark uses temporary database and file storage. It writes the per-image matches, misses, exact recall, and pipeline version to `reports/public-mechvqa-accuracy.json`.
