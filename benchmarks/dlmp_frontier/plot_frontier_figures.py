"""Items 1, 2, 4 — extend the paper's design figures with the frontier (gray), + frontier KPI table.
Reproduces the HAMLET analyzer style (GridPlotter.plot_power_boxplot_paper / plot_redispatch_paper) and
appends a 9th 'Frontier' element in gray (#808080), which is not used by any design or structural element.

 1 -> figures/fig_power_flow_frontier.pdf/png   (loading box-plot + embedded table, 9th = frontier)
 2 -> figures/fig_redispatch_frontier.pdf/png   (stacked redispatch bars, 9th = frontier)
 4 -> figures/frontier_kpi_table.tex + .png     (frontier KPI table: peak/time>100/EENS/LOLE/redisp/€)

Design data: results_paper/<n>_*/grids/electricity/res_trafo.csv (full year).
Frontier data: results/<RUN>/series.jsonl (flow_kw -> loading%) + results.json (KPIs). Default RUN=run_weeks;
pass run_year once the full-year benchmark finishes for the FINAL figures.
Usage: python benchmarks/dlmp_frontier/plot_frontier_figures.py [run_weeks|run_year]
"""
import os, sys, json, glob
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

RUN = sys.argv[1] if len(sys.argv) > 1 else "run_year"
S = 0.4  # MVA rated
_HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(_HERE, "..", ".."))
DATA = os.path.join(_HERE, "results")                         # benchmark run outputs (run_year, ...)
FIGDIR = os.path.join(_HERE, "figures"); os.makedirs(FIGDIR, exist_ok=True)

# per-design Carbon palette + labels (from paper_plots/analysis.py), order 1..8
DCOL = {1: "#6929C4", 2: "#1192E8", 3: "#005D5D", 4: "#9F1853",
        5: "#FA4D56", 6: "#570408", 7: "#198038", 8: "#002D9C"}
FRONT = "#808080"                      # NEW frontier gray (unused elsewhere)
EDGE, MED_C, WHISK, GRID_C, THR_C, OPMK = "#2F2F2F", "#2F2F2F", "#6B6B6B", "#C9C9C9", "#8A8A8A", "#B0B0B0"

# ---------------- data ----------------
def design_loading(n):
    df = pd.read_csv(glob.glob(os.path.join(REPO, f"results_paper/{n}_*/grids/electricity/res_trafo.csv"))[0])
    return np.abs(df["p_lv_mw"].to_numpy(float)) / S * 100.0, df["p_lv_mw"].to_numpy(float)

def redispatch(p):
    ex = np.maximum(0.0, np.abs(p) - S)
    return float((ex * (p < 0)).sum()), float((ex * (p > 0)).sum())   # demand-red, pv-curt (MWh)

def operational(load):
    return float(np.sort(load)[::-1][:max(1, len(load) // 10)].mean())   # mean of the top 10% (paper caption)

loads, dr, pv, oper = {}, {}, {}, {}
for n in range(1, 9):
    L, p = design_loading(n)
    loads[n] = L; oper[n] = operational(L)
    dr[n], pv[n] = redispatch(p)

# frontier from the benchmark run
ser = [json.loads(l) for l in open(os.path.join(DATA, RUN, "series.jsonl")) if l.strip()]
fflow = np.abs(np.concatenate([np.asarray(r["flow_kw"], float) for r in ser])) / 1000.0   # MW
floadF = fflow / S * 100.0
res = json.load(open(os.path.join(DATA, RUN, "results.json")))
def rk(*keys, default=0.0):                       # robust to old (EENS_kwh/LOLE_h) & new (eens_kwh/lole_h) schema
    for k in keys:
        if k in res: return res[k]
    return default
eens_kwh = rk("eens_kwh", "EENS_kwh")
F = dict(peak=float(floadF.max()), median=float(np.median(floadF)), oper=operational(floadF),
         t100=float(100 * np.mean(floadF > 100 + 1e-6)),
         eens=eens_kwh / 1000.0, lole=rk("lole_h", "LOLE_h"),
         dr=eens_kwh / 1000.0, pv=rk("pv_curtail_kwh") / 1000.0,
         premium=rk("cost_premium_eur"))

cols = [str(n) for n in range(1, 9)] + ["F"]
face = [DCOL[n] for n in range(1, 9)] + [FRONT]

# ---------------- item 1: loading box-plot + table ----------------
def fig_boxplot():
    fig = plt.figure(figsize=(14, 7), layout="constrained")
    gs = fig.add_gridspec(2, 1, height_ratios=[4.8, 1.4])
    ax = fig.add_subplot(gs[0]); axt = fig.add_subplot(gs[1]); axt.axis("off")
    data = [loads[n] for n in range(1, 9)] + [floadF]
    bp = ax.boxplot(data, tick_labels=cols, patch_artist=True, widths=0.5, showfliers=True, whis=1.5)
    for patch, c in zip(bp["boxes"], face):
        patch.set(facecolor=c, edgecolor=EDGE, linewidth=1.0, alpha=0.7)
    for m in bp["medians"]: m.set(color=MED_C, linewidth=1.6)
    for w in bp["whiskers"]: w.set(color=WHISK, linewidth=1.0)
    for cap in bp["caps"]: cap.set(color=WHISK, linewidth=1.0)
    for fl in bp["fliers"]:
        fl.set(marker="o", markersize=4, markerfacecolor="none", markeredgecolor="#4D4D4D", alpha=0.6)
    ax.axhline(100, color=THR_C, linestyle="--", linewidth=1.3)
    ax.scatter(range(1, 10), [oper[n] for n in range(1, 9)] + [F["oper"]], marker="^", s=55,
               facecolor=OPMK, edgecolor=EDGE, zorder=5)
    ax.set_ylabel("Loading Percentage [%]"); ax.set_ylim(0, max(460, F["peak"] * 1.1))
    ax.grid(True, axis="y", color=GRID_C, linewidth=0.9); ax.set_axisbelow(True)
    ax.legend([Line2D([0], [0], marker="^", color="none", markerfacecolor=OPMK, markeredgecolor=EDGE, markersize=9),
               Line2D([0], [0], color=THR_C, linestyle="--"),
               Patch(facecolor=FRONT, edgecolor=EDGE, alpha=0.7)],
              ["Operational load (mean top-10%)", "Threshold 100%", "Frontier (constrained optimum)"],
              loc="upper right", fontsize=11, edgecolor=EDGE)
    # no baked-in title (paper puts it in \caption{})
    # embedded table
    rowlabels = ["Peak Load [%]", "Median Load [%]", "Operational Load [%]", "Time > 100% [%]"]
    tbl = [[f"{loads[n].max():.0f}" for n in range(1, 9)] + [f"{F['peak']:.0f}"],
           [f"{np.median(loads[n]):.0f}" for n in range(1, 9)] + [f"{F['median']:.0f}"],
           [f"{oper[n]:.0f}" for n in range(1, 9)] + [f"{F['oper']:.0f}"],
           [f"{100*np.mean(loads[n]>100):.0f}" for n in range(1, 9)] + [f"{F['t100']:.0f}"]]
    t = axt.table(cellText=tbl, rowLabels=rowlabels, colLabels=cols, loc="center", cellLoc="center")
    t.auto_set_font_size(False); t.set_fontsize(10); t.scale(1, 1.35)
    for (r, cc), cell in t.get_celld().items():
        cell.set_edgecolor("#B5B5B5")
        if r == 0: cell.set_facecolor("#F0F0F0")
        elif cc == 8: cell.set_facecolor("#EDEDED")           # frontier column tint
        else: cell.set_facecolor("#FFFFFF" if r % 2 else "#FAFAFA")
    for ext in ("pdf", "png"): fig.savefig(os.path.join(FIGDIR, f"fig_power_flow_frontier.{ext}"), dpi=200, bbox_inches="tight")
    plt.close(fig)

# ---------------- item 2: redispatch stacked bars ----------------
def fig_redispatch():
    fig, ax = plt.subplots(figsize=(14, 8), layout="constrained")
    x = np.arange(9); w = 0.62
    pos = [dr[n] for n in range(1, 9)] + [F["dr"]]
    neg = [pv[n] for n in range(1, 9)] + [F["pv"]]
    for i in range(9):
        ax.bar(x[i], pos[i], w, color=face[i], edgecolor=EDGE, linewidth=0.8, alpha=0.7)
        ax.bar(x[i], neg[i], w, bottom=pos[i], color=face[i], edgecolor=EDGE, linewidth=0.8, alpha=0.45, hatch="//")
        ax.text(x[i], pos[i] + neg[i] + max(pos) * 0.012, f"{pos[i]+neg[i]:.1f}", ha="center", va="bottom",
                fontsize=11, color=EDGE)
    ax.set_xticks(x); ax.set_xticklabels(cols, fontsize=13)
    ax.set_ylabel("Redispatch energy [MWh]", fontsize=14)
    ax.grid(True, axis="y", color=GRID_C, linewidth=0.9); ax.set_axisbelow(True)
    ax.legend([Patch(facecolor=OPMK, edgecolor=EDGE, alpha=0.7),
               Patch(facecolor=OPMK, edgecolor=EDGE, alpha=0.45, hatch="//"),
               Patch(facecolor=FRONT, edgecolor=EDGE, alpha=0.7)],
              ["Demand reduction", "PV curtailment", "Frontier (preventive shed)"],
              loc="upper left", fontsize=13, edgecolor=EDGE)
    # no baked-in title (paper puts it in \caption{})
    for ext in ("pdf", "png"): fig.savefig(os.path.join(FIGDIR, f"fig_redispatch_frontier.{ext}"), dpi=200, bbox_inches="tight")
    plt.close(fig)

# ---------------- item 4: frontier KPI table (LaTeX + preview) ----------------
def kpi_table():
    hdr = ["Design", "Peak [%]", "Time>100% [%]", "EENS [MWh]", "LOLE [h]",
           "Demand-red. [MWh]", "PV-curt. [MWh]", "Cost of security [€/yr]"]
    rows = []
    names = {1: "1 uniform, no HEMS", 2: "2 uniform + HEMS", 3: "3 dynamic price", 4: "4 price bands",
             5: "5 + grid-fee levels", 6: "6 + dynamic grid fee", 7: "7 LEM (levels)", 8: "8 LEM (dynamic fee)"}
    for n in range(1, 9):
        rows.append([names[n], f"{loads[n].max():.0f}", f"{100*np.mean(loads[n]>100):.0f}",
                     "— (overloads)", "—", f"{dr[n]:.1f}", f"{pv[n]:.1f}", "—"])
    rows.append(["Frontier (DLMP)", f"{F['peak']:.0f}", f"{F['t100']:.0f}", f"{F['eens']:.2f}",
                 f"{F['lole']:.0f}", f"{F['dr']:.2f}", f"{F['pv']:.2f}", f"{F['premium']:,.0f}"])
    # LaTeX (booktabs)
    tex = ["\\begin{tabular}{lrrrrrrr}", "\\toprule",
           " & ".join(hdr) + " \\\\", "\\midrule"]
    for r in rows[:-1]: tex.append(" & ".join(str(x) for x in r) + " \\\\")
    tex.append("\\midrule"); tex.append("\\textbf{" + rows[-1][0] + "} & " +
               " & ".join(f"\\textbf{{{x}}}" for x in rows[-1][1:]) + " \\\\")
    tex += ["\\bottomrule", "\\end{tabular}"]
    open(os.path.join(FIGDIR, "frontier_kpi_table.tex"), "w", encoding="utf-8").write("\n".join(tex))
    # preview png
    fig, ax = plt.subplots(figsize=(15, 4.2)); ax.axis("off")
    t = ax.table(cellText=[r for r in rows], colLabels=hdr, loc="center", cellLoc="center")
    t.auto_set_font_size(False); t.set_fontsize(10.5); t.scale(1, 1.5)
    for (r, cc), cell in t.get_celld().items():
        cell.set_edgecolor("#B5B5B5")
        if r == 0: cell.set_facecolor("#F0F0F0")
        elif r == 9: cell.set_facecolor("#E7E7E7")            # frontier row
        else: cell.set_facecolor("#FFFFFF" if r % 2 else "#FAFAFA")
    fig.savefig(os.path.join(FIGDIR, "frontier_kpi_table.png"), dpi=200, bbox_inches="tight")
    plt.close(fig)

fig_boxplot(); fig_redispatch(); kpi_table()
print(f"RUN={RUN} | frontier peak {F['peak']:.0f}% t>100 {F['t100']:.1f}% EENS {F['eens']:.2f} MWh "
      f"LOLE {F['lole']:.0f}h dr {F['dr']:.2f} pv {F['pv']:.2f} premium €{F['premium']:,.0f}")
print(f"wrote {FIGDIR}/: fig_power_flow_frontier.* , fig_redispatch_frontier.* , frontier_kpi_table.*")
