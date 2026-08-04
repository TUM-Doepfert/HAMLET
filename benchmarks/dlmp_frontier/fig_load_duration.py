"""Load-duration curve (sorted transformer loading over the full year) for all 9 scenarios:
the eight market designs + the constrained-optimum frontier (gray). Matches the HAMLET analyzer's
plot_load_duration_curve style. No baked-in title (paper puts it in \\caption{}).

Two modes:
  abs    (default): |loading| sorted descending          -> figures/fig_load_duration.pdf
  signed          : signed loading (import +, export -)   -> figures/fig_load_duration_signed.pdf
Sign convention (verified: res_ext_grid p_mw = -p_lv_mw): POSITIVE = import (winter), NEGATIVE = export
(summer PV). Frontier feeder flow is already net-import-positive.

Designs from results_paper/<n>/.../res_trafo.csv ; frontier from results/<RUN>/series.jsonl (flow_kw).
Usage: python benchmarks/dlmp_frontier/fig_load_duration.py [run_year] [abs|signed]
"""
import os, sys, json, glob
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

S = 0.4                                   # MVA rated
RUN = sys.argv[1] if len(sys.argv) > 1 else "run_year"
MODE = sys.argv[2] if len(sys.argv) > 2 else "abs"
SIGNED = MODE == "signed"
_HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(_HERE, "..", ".."))
DATA = os.path.join(_HERE, "results")
FIGDIR = os.path.join(_HERE, "figures"); os.makedirs(FIGDIR, exist_ok=True)
DCOL = {1: "#6929C4", 2: "#1192E8", 3: "#005D5D", 4: "#9F1853",
        5: "#FA4D56", 6: "#570408", 7: "#198038", 8: "#002D9C"}
FRONT, EDGE, GRID_C, THR_C = "#808080", "#2F2F2F", "#D7D7D7", "#8A8A8A"
LSTYLES = ["-", "--", "-.", ":"]

def prep(vals):                            # magnitude or signed, then sort descending
    v = np.asarray(vals, float)
    return np.sort(v if SIGNED else np.abs(v))[::-1]

# designs: signed loading = -p_lv / S * 100 (import +); abs = |p_lv|/S*100
design_ldc = {}
for n in range(1, 9):
    df = pd.read_csv(glob.glob(os.path.join(REPO, f"results_paper/{n}_*/grids/electricity/res_trafo.csv"))[0])
    design_ldc[n] = prep(-df["p_lv_mw"].to_numpy(float) / S * 100.0)

# frontier: feeder flow_kw is net-import-positive already
flow = []
for l in open(os.path.join(DATA, RUN, "series.jsonl")):
    if l.strip():
        flow += json.loads(l)["flow_kw"]
front_ldc = prep(np.array(flow, float) / 1000.0 / S * 100.0)

fig, ax = plt.subplots(figsize=(14, 9), layout="constrained")
ax.axhline(100, color=THR_C, ls="--", lw=1.2, alpha=0.9, zorder=1)
if SIGNED:
    ax.axhline(-100, color=THR_C, ls="--", lw=1.2, alpha=0.9, zorder=1)
    ax.axhline(0, color="#BBBBBB", lw=0.8, zorder=1)
for n in range(1, 9):
    v = design_ldc[n]
    ax.plot(np.arange(len(v)), v, color=DCOL[n], linestyle=LSTYLES[(n - 1) % 4], lw=1.5, alpha=0.75,
            solid_capstyle="round", dash_capstyle="round", zorder=3, label=f"Design {n}")
ax.plot(np.arange(len(front_ldc)), front_ldc, color=FRONT, lw=3.0, alpha=0.95, zorder=5,
        solid_capstyle="round", label="Frontier (DLMP)")

ax.set_xlabel("Hours per year", fontsize=14)
ax.set_ylabel("Loading Percentage [%]  (import +, export −)" if SIGNED else "Loading Percentage [%]", fontsize=14)
ax.tick_params(labelsize=13)
ax.grid(True, axis="y", color=GRID_C, lw=0.7, alpha=0.7, zorder=0)
ax.grid(True, axis="x", color=GRID_C, lw=0.7, alpha=0.7, zorder=0)
ax.margins(x=0.01)
nmax = max(len(front_ldc), max(len(v) for v in design_ldc.values()))
ax.set_xlim(0, nmax - 1)
hi = max(v.max() for v in design_ldc.values())
lo = min(v.min() for v in design_ldc.values()) if SIGNED else 0
ax.set_ylim(lo * 1.05 if SIGNED else 0, hi * 1.03)
ax.text(nmax * 0.985, 104, "Threshold 100%", ha="right", va="bottom", fontsize=11, color="#6B6B6B")
if SIGNED:
    ax.text(nmax * 0.985, -112, "Threshold −100% (export)", ha="right", va="top", fontsize=11, color="#6B6B6B")

handles = [Line2D([0], [0], color=DCOL[n], linestyle=LSTYLES[(n - 1) % 4], lw=2.4) for n in range(1, 9)]
handles.append(Line2D([0], [0], color=FRONT, lw=3.0))
labels = [f"Design {n}" for n in range(1, 9)] + ["Frontier (DLMP)"]
ax.legend(handles, labels, loc="upper right", ncol=2, frameon=True, framealpha=0.95, edgecolor=EDGE,
          fontsize=13, handlelength=2.8, columnspacing=1.2, labelspacing=0.5)

stem = "fig_load_duration_signed" if SIGNED else "fig_load_duration"
for ext in ("pdf", "png"):
    fig.savefig(os.path.join(FIGDIR, f"{stem}.{ext}"), dpi=200, bbox_inches="tight")
print(f"MODE={MODE} | designs >+100% (import): "
      f"{ {n: int((design_ldc[n] > 100).sum()) for n in range(1,9)} }"
      + (f" | frontier: +100 {int((front_ldc>=99.99).sum())}h, -100 {int((front_ldc<=-99.99).sum())}h" if SIGNED else ""))
print(f"wrote {FIGDIR}/{stem}.pdf / .png")
