# ForgeSight Accuracy Findings

This report records the current state of the drawing-analysis pipeline and the issues visible in the shipped UI. ForgeSight is a review assistant, not an automatic approval system.

## What is working

- Windows desktop packaging and the local API/frontend launch together.
- Engineering drawings can be uploaded, preprocessed, analyzed, and reviewed in the Fluent-style desktop UI.
- OCR candidates are normalized into dimension, tolerance, hole/thread, title-block, and numeric-callout categories.
- Layout-aware tolerance matching recovers dimension and tolerance text that OCR returns as separate regions.
- Reviewers can accept, reject, or correct candidates before treating them as usable output.

## Accuracy snapshot

The latest local v5 replay against the checked-in public engineering-drawing fixtures reports **82/89 exact OCR matches (92.1%)**. Layout-aware recovery adds **2 additional expected tokens**, giving **84/89 recovered tokens (94.4%)** for this small fixture set.

These are fixture-level recall measurements, not a claim of production accuracy. Precision is lower when the page contains title blocks, notes, labels, or dense multi-view geometry. The full results are in [`reports/public-mechvqa-accuracy-v5.md`](../reports/public-mechvqa-accuracy-v5.md) and [`reports/public-mechvqa-accuracy-v5.json`](../reports/public-mechvqa-accuracy-v5.json).

## Known issues found during review

1. **False positives remain.** Empty-looking orange boxes and short numeric labels can be promoted as candidates even when they are not dimensions. Title-block values and drawing metadata are the main source.
2. **Complex sheets still produce misses.** Multi-view drawings with overlapping leaders, rotated text, section hatching, or small callouts can split or hide values from OCR. Examples in the latest review include `2xØ4`, `Ø70`, `Ø30`, `Ø16.5`, and `Ø12.5`.
3. **Units are not inferred reliably.** Candidates may be correct textually while still showing `Unit unknown`; unit inference needs drawing-level context and standards-aware rules.
4. **Geometry is assistive only.** Detected boxes and primitives help with review and layout matching, but ForgeSight does not yet reconstruct a CAD model or certify manufacturability.
5. **Human review is required.** The application exposes confidence and review controls because OCR confidence alone cannot distinguish a real dimension from a visually similar label.

## Visual evidence

### Desktop review surface

![Desktop review surface](screenshots/forge-sight-review-desktop.png)

The desktop view shows the drawing canvas, overlay candidates, candidate categories, and OCR review queue in one workflow.

### Responsive mobile review

![Mobile review surface](screenshots/forge-sight-review-mobile.png)

The mobile capture documents the responsive behavior of the review surface. Dense engineering drawings remain best reviewed on a desktop-sized viewport.

### False-positive context

![False-positive context](screenshots/forge-sight-false-positive-context.png)

This capture shows why orange boxes must be treated as review candidates rather than confirmed dimensions: short labels and empty regions can look dimension-like to the current detector.

## Verification completed

- Backend test suite: **37 passed**.
- Frontend production build: **passed**.
- Packaged Windows EXE smoke test: **passed**.
- Responsive visual checks completed at 1440px, 768px, 390px, and 320px widths.

The next accuracy step is a labeled evaluation set with explicit negatives for title blocks, notes, symbols, and geometry edges, followed by precision/recall reporting per candidate class.
