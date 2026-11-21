# Public Drawing Benchmark

**Run date:** 2026-11-21  
**Pipeline:** `rapidocr-3.10-clahe-binary-opencv-primitives-v4`  
**Result:** 81 / 89 curated callouts found; **91.0% exact recall**

| Drawing | Exact recall | Missed labels |
| --- | ---: | --- |
| `mechvqa_val_20ce525c.png` | 9 / 11 | `36+0.020/0`, `26+0.020/0` |
| `mechvqa_val_2688d234.jpg` | 11 / 11 | None |
| `mechvqa_val_2a93729e.png` | 12 / 12 | None |
| `mechvqa_val_4fbc8cfb.png` | 15 / 19 | `Ø70`, `Ø30`, `Ø16.5`, `Ø12.5` |
| `mechvqa_val_876e552a.jpg` | 12 / 12 | None |
| `mechvqa_val_e6bc9f27.png` | 16 / 18 | `Ø75H7`, `2xØ4` |
| `mechvqa_val_f100337a.png` | 6 / 6 | None |

This is exact recall against manually curated dimension labels, not exhaustive OCR ground truth. OCR precision, box localization accuracy, geometry accuracy, and performance on unseen drawings are not established by this run. See the [machine-readable report](public-mechvqa-accuracy.json) and [fixture documentation](../test-fixtures/public-engineering-drawings/README.md).
