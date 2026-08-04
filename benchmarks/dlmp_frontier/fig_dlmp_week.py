"""Item 3 — the signature DLMP figure (answers R1), full-year December cold-spell week.
Top: day-ahead price P_DA, full DLMP lambda = P_DA + mu, congestion mu (transformer dual).
Bottom: SIGNED transformer loading (import +, export -) for the day-ahead-price frontier AND the
flat-price frontier over the same week — showing the DA frontier fills the +-100% envelope (arbitrage)
while the flat-price frontier only hits the cap when the December cold spell physically forces it.
Data: results/run_year/series.jsonl (DA) + results/run_year_flat/series.jsonl (flat).
Usage: python benchmarks/dlmp_frontier/fig_dlmp_week.py [start yyyy-mm-dd] [end yyyy-mm-dd]
"""
import os, sys, json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

START = sys.argv[1] if len(sys.argv) > 1 else "2023-12-01"
END = sys.argv[2] if len(sys.argv) > 2 else "2023-12-07"
VOLL_MED = 13.35
EDGE, TXT, GRID = "#2F2F2F", "#2F2F2F", "#C9C9C9"
C_PDA, C_LAM, C_MU = "#1192E8", "#570408", "#9F1853"
C_DA, C_FLAT = "#2F2F2F", "#1192E8"                 # frontier loading: DA (dark), flat (blue)
plt.rcParams.update({"font.size": 13, "axes.edgecolor": EDGE, "axes.labelcolor": TXT,
                     "xtick.color": TXT, "ytick.color": TXT, "text.color": TXT})
_HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(_HERE, "results")
FIGDIR = os.path.join(_HERE, "figures"); os.makedirs(FIGDIR, exist_ok=True)

def load_window(run, keys):
    rows = [json.loads(l) for l in open(os.path.join(DATA, run, "series.jsonl")) if l.strip()]
    sel = sorted([r for r in rows if START <= r["date"] <= END], key=lambda r: r["date"])
    if not sel:
        sys.exit(f"no days in [{START},{END}] for {run}")
    out = {k: np.concatenate([np.asarray(r[k], float) for r in sel]) for k in keys}
    return out, [r["date"] for r in sel]

da, dates = load_window("run_year", ["dlmp_full", "dlmp_cong", "p_da", "flow_kw"])
flat, _ = load_window("run_year_flat", ["flow_kw"])
lam, mu, pda = da["dlmp_full"], da["dlmp_cong"], da["p_da"]
load_da = da["flow_kw"] / 400.0 * 100.0            # signed: import +, export -
load_flat = flat["flow_kw"][:len(load_da)] / 400.0 * 100.0
h = np.arange(len(lam))

fig, (axp, axl) = plt.subplots(2, 1, figsize=(14, 8), height_ratios=[3.0, 1.9],
                               sharex=True, layout="constrained")

# --- top: prices (log y) ---
axp.axhspan(9.38, 16.96, color="#F0E4E4", zorder=0)
axp.axhline(VOLL_MED, color="#8A8A8A", ls="--", lw=1.2, zorder=1)
axp.plot(h, np.clip(lam, 1e-3, None), color=C_LAM, lw=2.2, label=r"DLMP $\lambda_t=P^{DA}_t+\mu_t$", zorder=5)
axp.plot(h, np.clip(mu, 1e-3, None), color=C_MU, lw=1.3, ls=(0, (4, 2)), label=r"congestion $\mu_t$", zorder=4)
axp.plot(h, np.clip(pda, 1e-3, None), color=C_PDA, lw=1.3, label=r"day-ahead $P^{DA}_t$", zorder=3)
axp.set_yscale("log"); axp.set_ylim(0.03, 25)
axp.set_ylabel("Price [€/kWh]")
axp.grid(True, which="both", axis="y", color=GRID, lw=0.8)
axp.text(len(h) - 1, VOLL_MED * 1.1, "VOLL (median 13.35)", ha="right", va="bottom", fontsize=10, color="#6B6B6B")
axp.legend(loc="upper left", ncol=3, fontsize=11, edgecolor=EDGE, framealpha=0.95)

# --- bottom: signed loading, DA vs flat frontier ---
axl.axhline(100, color="#8A8A8A", ls="--", lw=1.2)
axl.axhline(-100, color="#8A8A8A", ls="--", lw=1.2)
axl.axhline(0, color="#BBBBBB", lw=0.8)
axl.plot(h, load_flat, color=C_FLAT, lw=1.4, ls=(0, (5, 2)), alpha=0.9, label="Frontier — flat price")
axl.plot(h, load_da, color=C_DA, lw=1.8, label="Frontier — day-ahead price")
axl.set_ylim(-118, 118)
axl.set_ylabel("Loading [%]\n(import + / export −)")
axl.grid(True, axis="y", color=GRID, lw=0.8)
axl.text(1, 101.5, "Threshold ±100%", fontsize=10, color="#6B6B6B", va="bottom")
axl.legend(loc="lower left", ncol=2, fontsize=10, edgecolor=EDGE, framealpha=0.95)

ticks = np.arange(0, len(h) + 1, 24)
axl.set_xticks(ticks)
axl.set_xticklabels(dates + [""], rotation=0, fontsize=11)
axl.set_xlim(0, len(h) - 1)

for ext in ("pdf", "png"):
    fig.savefig(os.path.join(FIGDIR, f"fig_dlmp_week.{ext}"), dpi=200, bbox_inches="tight")
print(f"week {dates[0]}..{dates[-1]} | lambda max {lam.max():.2f} mu[{mu.min():.2f},{mu.max():.2f}] "
      f"| DA load at +100 {int((load_da>=99.5).sum())}h / -100 {int((load_da<=-99.5).sum())}h "
      f"| flat load at +100 {int((load_flat>=99.5).sum())}h / -100 {int((load_flat<=-99.5).sum())}h")
