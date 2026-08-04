# DLMP frontier — capacity-constrained central-optimum benchmark

A standalone **constrained-optimum (DLMP) benchmark** for the paper *"The complexity–performance
paradox in electricity market design"*. It answers the reviewers' request for a binding capacity
mechanism with an **endogenous** price: a single cooperative dispatch over the same 104-agent Forchheim
feeder and 2023 data as Designs 1–8, co-optimizing every household asset against the wholesale day-ahead
price **subject to the 400 kVA transformer rating as a hard constraint**. The dual of that constraint is
the **distribution locational marginal price (DLMP)** — the network-aware signal the price-based designs
omit. It bounds how far the eight decentralized designs sit from efficient, network-aware coordination.

It reuses HAMLET's `Database`, forecaster, and linopy component classes for real data and physics, but
**bypasses the executor** — it is a standalone social-planner LP, not a ninth market design.

## Headline result (full-year 2023, day-ahead price)

| Metric | Value |
|---|---|
| Peak transformer loading / time > 100 % | **100 % / 0 %** (held by construction) |
| At the cap (loading = 100 %) | 4,497 h/yr (**51 %**); of these 4,292 h carry a nonzero DLMP |
| EENS (unserved firm energy) | **864 kWh/yr = 0.057 %** of 1,506 MWh |
| LOLE | **9 h/yr** (December cold spell) |
| Cost of security (constrained − unconstrained) | **€37,886/yr** = €31,011 forgone arbitrage + €6,875 VOLL-on-shed |
| Preventive redispatch / PV curtailment | **0.86 MWh / 0** (vs. designs' 20–112 MWh curative) |
| DLMP `λ = P_DA + μ` | off-peak tracks the day-ahead price; `μ → VOLL` only on shed hours |

Full write-up and derivations: **`OPTION_A_RESULTS.md`**; formulation in the paper appendix `app:benchmark`.

## Files

| File | Purpose |
|---|---|
| `option_a_probe.py` | physics/model: per-agent linopy build, two-sided transformer coupling, LP relaxation, VOLL, DLMP extraction |
| `option_a_run.py` | production runner (`MODE=weeks`/`year`), 48 h receding horizon committing 24 h, checkpoint/resume |
| `plot_frontier_figures.py` | loading box-plot + redispatch bars + KPI table (frontier vs. 8 designs) |
| `fig_load_duration.py` | load-duration curve, 9 scenarios (`abs` or `signed`) |
| `fig_dlmp_week.py` | DLMP over a winter binding week (day-ahead vs. flat-price frontier) |
| `OPTION_A_RESULTS.md` | full paper-ready results write-up (source of truth) |
| `results/`, `figures/` | regenerable outputs (git-ignored) |

## Reproduce

Run from the repo root with the project environment (conda env `hamlet311`, or `env.yml`). The scripts add
the repo root to `sys.path` themselves, so they resolve `hamlet` and the inputs regardless of the launch cwd.

```bash
# Full year (writes results/run_year/). ~1–2 days wall-clock; resumable — just rerun to continue.
PYTHONPATH="$PWD" MODE=year python benchmarks/dlmp_frontier/option_a_run.py

# Three representative weeks (winter/shoulder/summer), fast:
PYTHONPATH="$PWD" MODE=weeks python benchmarks/dlmp_frontier/option_a_run.py

# Figures (into figures/), after a run exists in results/:
python benchmarks/dlmp_frontier/plot_frontier_figures.py run_year
python benchmarks/dlmp_frontier/fig_load_duration.py run_year signed
python benchmarks/dlmp_frontier/fig_dlmp_week.py
```

**Inputs:** wholesale price `input_data/retailers/electricity/energy_da_raw.csv` (raw ENTSO-E DE 2023
day-ahead, symmetric, **floored at 0** — negative-price hours would otherwise create a non-physical shed);
scenario `scenarios/1_centralized_uniform_uniform_false`; design comparison data `results_paper/`.

## Method notes (non-obvious choices)

- **DLMP = dual** of the two-sided coupling `−S ≤ Σ_agents net ≤ S` (400 kW). `λ = P_DA + μ`.
- **LP relaxation** of the MILP device-mode binaries → the dual is well defined and the frontier is a
  convex, *optimistic* bound.
- **Firm heat**: all-electric homes, no gas backup → unserved heat priced at the same VOLL as electricity.
- **VOLL**: German residential (Kachirayil 2025), 2017 basis inflated to 2023 (CPI 116.7/96.4 = 1.21,
  median 13.35 €/kWh, band [9.38, 16.96]), temporally scaled by the aggregate inflexible load (H25-shaped).
- **48 h receding horizon, commit 24 h**; storage state carried across days.
- **Solver**: HiGHS simplex (reliable duals) with an automatic **Gurobi fallback** on solve failure.
- **No V2G/b2g**: EVs/batteries do not export to grid; batteries charge only from on-site PV.
