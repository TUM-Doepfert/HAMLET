import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

# Data
df = pd.read_csv('kpi.csv', index_col=0)

# Normalize row-wise, lower = better
norm = df.copy().astype(float)
for idx in norm.index:
    row = norm.loc[idx]
    rmin, rmax = row.min(), row.max()
    norm.loc[idx] = (rmax - row) / (rmax - rmin)

cmap = LinearSegmentedColormap.from_list(
    "paper_heat",
    ["#c7362e", "#f4e7b1", "#cfe8cf", "#2b9e5f"],
    N=256
)

fig = plt.figure(figsize=(7.6, 6.0), dpi=300, facecolor="white")
ax = fig.add_axes([0.14, 0.15, 0.76, 0.68])

# Heatmap
ax.imshow(norm.values, cmap=cmap, vmin=0, vmax=1, aspect="equal")

# Axis labels
ax.set_yticks(np.arange(norm.shape[0]))
ax.set_yticklabels(norm.index, fontsize=12)
ax.set_xticks(np.arange(norm.shape[1]))
ax.set_xticklabels([""] * norm.shape[1])

# Grid lines
ax.set_xticks(np.arange(-.5, norm.shape[1], 1), minor=True)
ax.set_yticks(np.arange(-.5, norm.shape[0], 1), minor=True)
ax.grid(which="minor", color="white", linewidth=2.0)
ax.tick_params(which="minor", bottom=False, left=False)
ax.tick_params(axis="both", length=0)

# Group dividers
for x in [1.5, 3.5, 5.5]:
    ax.axvline(x, color="#8c8c8c", linewidth=1.2)

# Outer border
ax.add_patch(plt.Rectangle(
    (-0.5, -0.5), 8, 4, fill=False, linewidth=1.3, edgecolor="#9a9a9a"
))

# Design numbers below
for j, label in enumerate(norm.columns):
    ax.text(j, 3.72, label, ha="center", va="bottom", fontsize=11, color="#444444")

# Group labels directly above heatmap, not bold
group_centers = [0.5, 2.5, 4.5, 6.5]
group_labels = ["Baseline", "Dynamic Pricing", "Grid-Fee Designs", "Local Markets"]

for xc, label in zip(group_centers, group_labels):
    ax.text(
        xc, -0.60, label,
        ha="center", va="bottom",
        fontsize=11.5, color="#444444", fontweight="normal",
        clip_on=False
    )

# Clean spines
for s in ax.spines.values():
    s.set_visible(False)

png_path = "./figures/graphical_abstract_heatmap.png"
pdf_path = "./figures/graphical_abstract_heatmap.pdf"
fig.savefig(png_path, dpi=300, bbox_inches="tight", facecolor="white")
fig.savefig(pdf_path, bbox_inches="tight", facecolor="white")
plt.show()
plt.close(fig)

print(f"Saved:\n{png_path}\n{pdf_path}")
