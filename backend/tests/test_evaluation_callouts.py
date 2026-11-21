from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

from evaluate_public_drawings import normalize_callout


def test_callout_normalization_preserves_dimension_meaning() -> None:
    assert normalize_callout("Ø12 × 1,5") == normalize_callout("φ12x1.5")
    assert normalize_callout("85±0.07") == normalize_callout("85 +/- 0.07")
    assert normalize_callout("□12 H10") != normalize_callout("□2 H10")
    assert normalize_callout("85±0.07") != normalize_callout("850.07")
    assert normalize_callout("Ø46H7") != normalize_callout("46H7")
