#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regenerate the synthetic demo inputs (EXAMPLE ONLY).

Needs: PyMuPDF (fitz), matplotlib, python-pptx. Writes into ./demo-input relative to this
file: paper.pdf, template.pptx, figures/fig1.png, plus case.json and slide_plan.json.
"""

from __future__ import annotations

import json
from pathlib import Path

INPUT = Path(__file__).resolve().parent / "demo-input"

PAGE1 = """Porous Carbon Electrodes for High-Rate Sodium Storage

Abstract
Sodium-ion batteries need electrodes that store sodium quickly. We report a porous carbon with
a specific capacity of 312 mAh g-1 at 2 C and a capacity retention of 91% after 500 cycles.

1. Introduction
Fast charging requires short diffusion paths. Porous carbons offer high surface area and
open channels, but the relationship between pore size and rate capability is not settled.

2. Methods
The carbon was synthesised from a resorcinol-formaldehyde resin. Pore size was measured by
nitrogen sorption; the mean pore size was 12 nm. Cells were tested between 0.01 and 2.0 V.

Figure 1. Rate capability of the porous carbon electrode. Specific capacity (mAh g-1) versus C-rate.
"""

PAGE2 = """3. Results
At 2 C the electrode delivered 312 mAh g-1, and it retained 91% of its capacity after 500
cycles. The capacity at 0.2 C was 418 mAh g-1.

Table 1. Comparison of cycling stability of reported carbon anodes.

4. Discussion
The 12 nm pores shorten the sodium diffusion length. The rate capability is therefore limited
by the surface kinetics rather than by bulk diffusion.

5. Conclusion
Porous carbon electrodes with 12 nm pores combine fast kinetics with stable cycling.
"""


def main() -> int:
    import fitz  # type: ignore
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # type: ignore
    from pptx import Presentation  # type: ignore

    INPUT.mkdir(parents=True, exist_ok=True)
    (INPUT / "figures").mkdir(exist_ok=True)
    fig, ax = plt.subplots(figsize=(5.0, 3.2))
    ax.plot([0.2, 0.5, 1, 2, 5], [418, 380, 345, 312, 250], "o-", color="#0072B2")
    ax.set_xscale("log")
    ax.set_xlabel("C-rate")
    ax.set_ylabel("Specific capacity (mAh g$^{-1}$)")
    ax.set_title("Rate capability")
    fig.tight_layout()
    fig.savefig(INPUT / "figures" / "fig1.png", dpi=200)
    plt.close(fig)
    document = fitz.open()
    for text in (PAGE1, PAGE2):
        page = document.new_page(width=595, height=842)
        page.insert_textbox(fitz.Rect(50, 50, 545, 800), text, fontsize=9.5)
    document.save(INPUT / "paper.pdf")
    document.close()
    Presentation().save(INPUT / "template.pptx")
    (INPUT / "case.json").write_text(json.dumps({
        "case_id": "demo-ppt-001", "language": "en",
        "output_contract": {"deck": "editable pptx", "evidence": "evidence mapping",
                            "render": "rendered preview"},
        "note": "EXAMPLE ONLY synthetic demo, not an official case",
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print("demo inputs written to", INPUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
