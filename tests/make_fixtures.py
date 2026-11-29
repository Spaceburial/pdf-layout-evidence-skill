#!/usr/bin/env python3
"""Create explicitly synthetic PDF fixtures for local parser tests only."""

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / "fixtures"
FIXTURES.mkdir(parents=True, exist_ok=True)


def paragraph(figure, x, y, marker, width=34):
    words = (f"{marker} synthetic controlled reading-order text with reproducible tokens "
             "and no scientific claim. ").split()
    lines, current = [], ""
    for word in words:
        if len(current) + len(word) + 1 > width:
            lines.append(current)
            current = word
        else:
            current = (current + " " + word).strip()
    if current:
        lines.append(current)
    figure.text(x, y, "\n".join(lines), fontsize=9, va="top", family="DejaVu Sans")


def make_two_column():
    fig = plt.figure(figsize=(8.27, 11.69))
    fig.text(0.5, 0.975, "SYNTHETIC RUNNING HEADER", ha="center", fontsize=8)
    fig.text(0.5, 0.92, "SYNTH TITLE: Layout parser verification", ha="center", fontsize=16)
    fig.text(0.5, 0.865, "SYNTH ABSTRACT — synthetic input; no research result is represented.", ha="center", fontsize=10)
    fig.text(0.08, 0.79, "1 Introduction", fontsize=12, weight="bold")
    paragraph(fig, 0.08, 0.75, "L1")
    paragraph(fig, 0.08, 0.65, "L2")
    paragraph(fig, 0.55, 0.79, "R1")
    paragraph(fig, 0.55, 0.69, "R2")
    fig.text(0.08, 0.49, "2 Methods", fontsize=12, weight="bold")
    paragraph(fig, 0.08, 0.45, "L3")
    paragraph(fig, 0.55, 0.49, "R3")
    fig.text(0.08, 0.31, "Table 1 Synthetic values", fontsize=10, weight="bold")
    rows = [("Sample", "Alpha", "Beta"), ("Group A", "", ""), ("S1", "1.0", "2.0"), ("S2", "3.0", "4.0")]
    for row_index, row in enumerate(rows):
        for x, value in zip((0.08, 0.24, 0.39), row):
            if value:
                fig.text(x, 0.27 - row_index * 0.035, value, fontsize=9)
    fig.text(0.55, 0.31, "α + β = γ (1)", fontsize=11)
    fig.text(0.08, 0.09, "1 Synthetic footnote retained outside the main narrative.", fontsize=8)
    fig.text(0.5, 0.025, "1", ha="center", fontsize=8)
    fig.savefig(FIXTURES / "synthetic-two-column.pdf")
    plt.close(fig)


if __name__ == "__main__":
    make_two_column()
    print(FIXTURES / "synthetic-two-column.pdf")
