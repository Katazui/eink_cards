#!/usr/bin/env python3
"""Save the test card as every panel would show it: out/<panel>-<dither>.png"""

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pokemon_card import sample  # noqa: E402
from pokemon_card.panels import PANELS  # noqa: E402
from pokemon_card.render import render  # noqa: E402

methods = sys.argv[1:] or ["floyd"]
(ROOT / "out").mkdir(exist_ok=True)
for panel in PANELS.values():
    for method in methods:
        start = time.monotonic()
        frame = render(sample.sample_card(), sample.LINES, panel, method)
        path = ROOT / "out" / f"{panel.name}-{method}.png"
        frame.preview().save(path)
        print(f"{path.relative_to(ROOT)}  {time.monotonic() - start:.1f}s")
