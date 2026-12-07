# Public Drawing Benchmark: v5

**Run date:** 2026-11-24
**Pipeline:** `rapidocr-3.10-clahe-binary-opencv-primitives-v5`

The seven-fixture benchmark uses the production upload, preprocessing, and analysis API. It checks 89 manually transcribed callouts. The [v4 baseline](public-mechvqa-accuracy.md) found 81 (91.0%). v5 found 82 by normalized exact OCR match (92.1%), and assembled another two from layout evidence for a combined 84 (94.4%). No previously matched labels were lost.

| Drawing | OCR | Added by layout | Remaining misses |
| --- | ---: | ---: | --- |
| `20ce525c` | 9 / 11 | 2 | None |
| `2688d234` | 11 / 11 | 0 | None |
| `2a93729e` | 12 / 12 | 0 | None |
| `4fbc8cfb` | 15 / 19 | 0 | `Ø70`, `Ø30`, `Ø16.5`, `Ø12.5` |
| `876e552a` | 12 / 12 | 0 | None |
| `e6bc9f27` | 17 / 18 | 0 | `2xØ4` |
| `f100337a` | 6 / 6 | 0 | None |

The fit re-read recovered `Ø75H7`. The layout matcher recovered `36+0.020/0` and `26+0.020/0` from their visible fragments; the Windows EXE also produced both with source-box IDs.

On the rivet sheet (`2a93729e`), a v4 output replay had 20 dimension candidates from seven OCR reads of known ANSI reference text. v5 kept the seven reference OCR reads and emitted zero dimension candidates from them. This is a targeted false-positive check, not an estimate of whole-page precision.

This is a development regression set, not a new held-out test. Recall is not overall OCR accuracy, and the combined result counts both OCR text and layout-assembled dimensions. The 3,371-image corpus was not run. See the [per-drawing results](public-mechvqa-accuracy-v5.json) and the [label manifest](../test-fixtures/public-engineering-drawings/ground_truth.json).
