#!/usr/bin/env python3
"""Save the test card as every panel would show it: out/<panel>-<dither>.png"""

import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eink_cards import sample  # noqa: E402
from eink_cards.panels import PANELS  # noqa: E402
from eink_cards.render import render  # noqa: E402

methods = sys.argv[1:]  # such as: floyd atkinson
(ROOT / "out").mkdir(exist_ok=True)
for panel in PANELS.values():
    for method in methods or [panel.look.dither]:
        start = time.monotonic()
        frame = render(sample.sample_card(), sample.LINES, panel, replace(panel.look, dither=method))
        path = ROOT / "out" / f"{panel.name}-{method}.png"
        frame.preview().save(path)
        print(f"{path.relative_to(ROOT)}  {time.monotonic() - start:.1f}s")
