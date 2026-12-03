from __future__ import annotations

from io import BytesIO
import textwrap

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib import font_manager


def news_infographic(headline: str, summary: str, publisher: str, published_at: str | None) -> bytes:
    font = font_manager.FontProperties(family="DejaVu Sans")
    figure = plt.figure(figsize=(12, 6.75), facecolor="#111111")
    axis = figure.add_axes((0, 0, 1, 1))
    axis.set_facecolor("#111111")
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1)
    axis.axis("off")

    axis.text(0.07, 0.88, "XAU_SCALELAB  |  GOLD NEWS BRIEF",
              color="#D4AF37", fontsize=17, fontproperties=font, weight="bold")
    axis.plot((0.07, 0.93), (0.82, 0.82), color="#D4AF37", linewidth=1.5)
    axis.text(0.07, 0.72, "\n".join(textwrap.wrap(headline, width=48)[:3]),
              color="#F1F1F1", fontsize=25, fontproperties=font, weight="bold", va="top")
    axis.text(0.07, 0.46, "\n".join(textwrap.wrap(summary, width=76)[:5]),
              color="#D0D0D0", fontsize=15, fontproperties=font, va="top", linespacing=1.5)
    axis.text(0.07, 0.16, f"Source: {publisher or 'Verified source'}",
              color="#D4AF37", fontsize=13, fontproperties=font)
    axis.text(0.07, 0.10, f"Source publication time: {published_at or 'Not provided'}",
              color="#B5B5B5", fontsize=11, fontproperties=font)
    axis.text(0.07, 0.035, "Source-attributed information; not a depiction of the reported event.",
              color="#888888", fontsize=9, fontproperties=font)

    output = BytesIO()
    figure.savefig(output, format="png", dpi=150, facecolor=figure.get_facecolor())
    plt.close(figure)
    return output.getvalue()
