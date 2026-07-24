# HAMLET revision plan — Phase-0 profiling + capacity-constrained (DLMP) benchmark

Prepared for the ADAPEN-D-26-00354 resubmission. Two reviewers independently flagged the
absence of a binding capacity mechanism with an endogenous price (Reviewer 1: "transformer
capacity as a hard constraint, dual variable = local flexibility price"; Reviewer 2: distribution
LMP). This document covers (1) what actually makes the §14a path slow, measured against the real
grid, (2) a fix plan for §14a, and (3) an in-depth design for the standalone capacity-constrained
benchmark that answers the reviewers without rebuilding the simulator.

---

## Part 1 — Phase 0: where the time goes

**Measurement setup.** Benchmarked against the real scenario-1 pandapower grid
(`scenarios/1_centralized_uniform_uniform_false/general/grid.json`): **246 buses, 251 lines,
1 transformer, 469 loads, 263 sgen**. pandapower 3.4, DC power flow (as configured in
`grids.yaml`). Hourly simulation → **8760 timesteps/year**.

Two caveats, stated up front so the numbers aren't over-read:
- The sandbox has **no numba**, so absolute power-flow times are an *upper bound*; with numba a DC
  solve is typically 2–5× faster. The **relative** costs and the structure are unaffected.
- The agent-side HEMS stage (104 agents × a 24-step MILP each, via Gurobi) **could not be measured
  here** (no solver/linopy in the sandbox). It is the baseline-dominant cost and the thing the
  §14a iteration multiplies — see the profiler in Part 4 to close this number locally.

### Measured unit costs (minimum of repeated runs)

| Operation | Cost | Where |
|---|---|---|
| 1× DC power flow | **13.5 ms** | `grids/electricity.py:155`, `enwg_14a` |
| 1× AC power flow | n/a (DC configured; AC net did not converge) | — |
| `deepcopy(net)` (pandapower net) | **16 ms** | `enwg_14a.py:78,236,346,517` |
| `create_nxgraph` + shortest path, all 246 buses | **19 ms** | `enwg_14a.py:659` (`__calculate_shortest_path_to_trafo`) |
| Horizon power flow = 24× DC (run_timeseries proxy) | **384 ms** | `enwg_14a.py:99` (`run_timeseries`) |

### The four cost drivers, ranked by impact

1. **The iteration multiplier — the "runs several times" you flagged.**
   `setup.py:112` `while not grid_ok:` re-runs the **entire timestep** — all 104 agent MILP solves
   + market clearing + grid + two database deepcopies — up to `max_iteration+1` times
   (`max_iteration: 10` in `grids.yaml`). On every overloaded timestep, direct power control records
   curtailment, rolls the database back (`setup.py:182`), and re-executes everything. This multiplies
   the (dominant) agent-solve stage by up to ~11×. **This is the single biggest §14a-specific cost**,
   and it is exactly the behaviour you described.

2. **Per-timestep full-database deepcopy — a cross-cutting cost hitting all 8 designs.**
   `setup.py:110` `initial_db = deepcopy(self.database)` runs **every timestep, unconditionally**
   (plus the rollback copy at `:182`). The database grows as results accumulate: agent data alone is
   **35 MB at the start (inputs) → 197 MB after a full year (inputs+outputs)**, and the in-memory
   polars/pandas footprint is larger still (markets and grids on top). So this deepcopy gets steadily
   more expensive through the year. Estimated cost on the order of **tens of minutes to a few hours/yr**
   depending on object structure — and it penalises even the simple designs (D1, D2) that have no grid
   restriction at all.

3. **Variable-grid-fee `run_timeseries` over the 24 h horizon — pure, removable waste.**
   `__calculate_variable_grid_fees` (`enwg_14a.py:99`) runs a full pandapower time series over the
   whole forecast horizon every time fees update. With `update: 3600` = the timestep, that is **24
   power flows every hour**. Measured: **384 ms/step → ≈ 56 min/yr per design** that has variable fees
   on (D6, D8). This computes nothing that the agents' own scheduled set-points don't already imply —
   the paper itself describes the fee as `clip(g0 + α·(loading − u_base))`, i.e. an analytic function
   of net power, not a power-flow result.

4. **Topology rebuild + grid deepcopy — minor here, scales with grid size.**
   `create_nxgraph` is rebuilt inside the per-trafo loop every step although topology is static
   (`enwg_14a.py:659`), and the net is deep-copied at four sites. At 1 transformer this is **≈ 5
   min/yr**; on a feeder with more transformers/buses it grows.

### Annual extrapolation (8760 hourly steps, grid stage only, no-numba upper bound)

```
variable-grid-fee path per step :  ~419 ms  ->  ~61 min/yr   (D6, D8)
  run_timeseries(24)            :  ~384 ms  ->  ~56 min/yr    <-- 92% of it
  deepcopy(net)                 :   ~16 ms  ->   ~2.4 min/yr
  nxgraph + shortest path       :   ~19 ms  ->   ~2.8 min/yr
direct-control per pass         :   ~35 ms  ->  0.3–10 min/yr (× overloaded steps × iters)
```

**Bottom line.** The grid stage is now quantified and clearly fixable. But the dominant §14a cost is
not the grid stage at all — it is **(iterations) × (full agent-solve stage)** plus the **unconditional
full-DB deepcopy**. The grid PF / `run_timeseries` adds ~1 h/yr per fee-design on top. None of this is
fundamental; all four drivers have concrete fixes (Part 2).

---

## Part 2 — §14a fix plan

| # | Fix | What | Measured / expected saving | Effort | Risk |
|---|---|---|---|---|---|
| A | Analytic loading proxy | Replace the horizon `run_timeseries` (`enwg_14a.py:99`) with transformer loading = aggregate scheduled net power / rating (the paper's own formula). | ~56 min/yr per fee-design | 1–2 d | Med (transformer-only is quick; line-level loading needs a LinDistFlow-type approx) |
| B | Cache topology | Compute `create_nxgraph` + per-bus shortest paths **once** at grid setup; replace the two call sites. | ~3–5 min/yr now, more on bigger grids | 0.5 d | Low |
| C | Drop grid deepcopies | Snapshot only `load['p_mw']`/`sgen['p_mw']` instead of `deepcopy(net)` (4 sites). | small here, scales | 0.5 d | Low–Med |
| D | Conditional / cheap DB snapshot | Only snapshot+rollback when a re-runnable restriction is active; or reuse the existing **DuckDB snapshot** (`duckdb_polars_improvements.md`) instead of `deepcopy(self.database)` (`setup.py:110,182`). | potentially the largest cross-cutting win; **helps all 8 designs** | 1 d | Med (touches rollback) |
| E | Stop re-optimising every agent on iteration | On a re-run, only re-solve the agents that were curtailed (or cap `max_iteration`, or replace the iterate-to-feasible loop with a single constrained solve). | removes the up-to-11× multiplier on overloaded steps | 1–2 d | Med |
| — | Validation | Confirm results match pre/post on a short scenario. | — | 1 d | — |

**Total ≈ 3–5 days.** Expected: §14a designs **~3–10× faster**; fix D alone gives a meaningful
speedup to *all* designs. Do **A + D** first (biggest wins), confirm with the Part-4 profiler.

Caveat that drives the strategy: even fully optimised, §14a gives a *binding technical result but no
price / dual*. It is a good **secondary** "real German regulation (§14a EnWG)" anchor (and helps the
editor's applied-value ask), but it does **not** answer Reviewer 1's request for the flexibility price.
The Part-3 benchmark does.

---

## Part 3 — The capacity-constrained / DLMP benchmark (the "third way"), in depth

### 3.1 What it is, and why it is *not* "turning HAMLET centralized"

HAMLET stays decentralized for D1–D8. The benchmark is a **separate, standalone solve** that reuses
HAMLET's existing per-agent asset physics. Conceptually: one optimization decides the dispatch of
*every* flexible asset in the feeder over a rolling horizon, minimizing total energy cost, subject to
each asset's constraints **plus one coupling line** — net power across the transformer ≤ rating at
every step. The solution is the **achievable frontier** (best any coordination scheme could do); the
**dual of the transformer constraint is the local flexibility price / DLMP**. Under convexity the
capacity-constrained optimum is exactly the allocation a DLMP-based local flexibility market would
reach — so you get Reviewer 1's mechanism without simulating a market.

### 3.2 Formulation

```
min  Σ_t Σ_a ( price_buy_t · import_{a,t} − price_sell_t · export_{a,t} )      (+ slack penalty)
s.t.  per agent a:  battery SoC dynamics, EV availability/energy-by-deadline,    ← REUSED components
                    HP–COP coupling, PV cap, per-agent power balance
      coupling:     Σ_a ( import_{a,t} − export_{a,t} )  ≤  S_rated     ∀t        ← the ONE new line
dual( coupling_t ) = λ_t = local flexibility price (DLMP) at time t
```

`S_rated` = transformer `sn_mva` (the trafo rating column; scenario 1 has exactly 1 transformer).

### 3.3 Integration design — step by step, with reuse points

All asset logic lives in
`hamlet/executor/utilities/controller/fbc/mpc/linopy/components.py`. Each component exposes
`define_variables(model)` / `define_constraints(model)` and prefixes every variable with a
**globally-unique 15-char plant ID**, so all agents can go into one shared `linopy.Model` with **no
name collisions** and **no need for an "agent" dimension**.

1. **Build one fresh model.** `model = Model(force_dim_names=True)`. Do **not** call
   `get_model`/`save_model` (that is the single-agent netCDF warm-start cache — bypass it so all
   constraints build fresh). Use one shared integer `timesteps` index of length H (replicate the
   window slicing in `fbc_base.py:45–49` once, globally, so every agent aligns).

2. **Loop agents, reuse components.** Iterate `region_db.agents` (`{type:{id:AgentDB}}`). For each
   agent, read `agent.plants` (params), `agent.forecasts`, `agent.socs`; instantiate each plant from
   `AVAILABLE_PLANTS` (`mpc_linopy.py:16`) and call its existing `define_variables` /
   `define_constraints` against the shared model. No physics rewrite.

3. **Per-agent market + balance — the one real refactor.** Market / balance / slack variables use
   **non-unique** names (`{market}_costs`, `balance_{energy}`, `{energy}_gen/load_slack`). Instantiate
   one `Market` per agent with an **agent-prefixed** name and keep **one balance per agent**. This is
   the only namespacing change required (plant vars are already safe).

4. **Per-agent net grid exchange.** `g_{a,t} = market_in_{a,t} − market_out_{a,t}` (the meter).

5. **Add the coupling constraint.** `Σ_a g_{a,t} ≤ S_rated` for every t. Mind units — HAMLET works in
   Wh with explicit Δt; convert energy↔power consistently (rating in W vs energy/Δt).

6. **Objective.** `Σ_a (market_costs − market_revenue)` + the `1e5·slack` penalty — exactly the
   pattern in `mpc_linopy.py:158–185`; just sum across agents.

7. **Duals require an LP — the key scientific choice.** The existing models are **MILPs** (binary
   `_mode` flags on Market, EV, Battery, storage). **MILPs have no duals.** To get λ_t you must solve
   an **LP relaxation**: drop/fix the binaries and the mode mutual-exclusion constraints. Implication:
   under the relaxation a battery/EV can in principle charge and discharge simultaneously; damp this
   with the existing round-trip efficiency losses (usually enough to keep it physical) or accept it as
   a benchmark idealization and state it. Solve with `model.solve(solver_name='gurobi')` (or `highs`),
   then read `model.dual` on the coupling constraint.

8. **Rolling horizon.** Step the window across the year, carrying SoC between windows (read back the
   end-of-window SoC the way `fbc_base.py` does and feed it as the next window's `soc_init`).

9. **Outputs → existing KPI pipeline.** Emit, in the `results/<scenario>/` layout: per-agent
   `setpoints.ft`, a `market_transactions.ft` (so price/equity/bill KPIs work), and a `res_trafo.csv`
   with `timestamp, loading_percent` computed as `Σ_a g_{a,t} / S_rated` (loading ≤ 100% by
   construction). The analyzer then produces the four KPIs — with three small additions that are
   needed **regardless of who produces the data**: median (not mean) retail price, the P90–P10 equity
   metric, and a **carbon** factor (CO₂ intensity × import) which is currently absent everywhere.

### 3.4 Where it lives

A standalone module — e.g. `scripts/benchmark_dlmp.py` or under `hamlet/analyzer/` — that loads the
scenario database and writes design-format results. **Not** in the executor loop ⇒ no
`while not grid_ok`, no pandapower, one LP solve per window.

### 3.5 Validation

- Feasibility: transformer loading ≤ 100% at all t (by construction).
- Frontier property: total system cost ≤ every decentralized design (D1–D8); peak loading ≤ D2.
- Dual sanity: λ_t = 0 when the transformer is unconstrained, > 0 (and spiking) when it binds.
- Spot-check one window by hand against a single-agent HEMS solve to confirm the reused constraints
  behave identically.

### 3.6 Solve size & effort

Per window: ~104 agents × ~9 plants × 24 steps ≈ low-tens-of-thousands of variables — a comfortable
LP for Gurobi/HiGHS (sub-second to seconds each). × 8760 windows = the full year in well under an hour
on a workstation; if it is ever tight, run **representative/extreme days** (the constraint only binds
in the winter heat-pump peaks and sunny PV-export hours, which you can pull from existing results).

**Effort ≈ 4–7 days:** ~1 d multi-agent assembly loop, ~1 d per-agent market/balance namespacing,
~0.5 d coupling constraint + objective, ~1 d LP relaxation + dual extraction, ~1 d output wiring +
the three KPI additions, ~1 d validation. Half-day spike first: instantiate the components for 2–3
agents into one model and confirm they build without collisions.

### 3.7 Risks

1. **MILP→LP relaxation for duals** (the main scientific decision; document the simultaneity caveat).
2. **Market/balance/slack namespacing** per agent (the main code change; plant vars are safe).
3. **Horizon alignment** across agents (one shared `timesteps` index).
4. **Carbon KPI** needs a new emission-factor input — but that gap exists for all designs already.

---

## Part 4 — Sequencing & the one number still to measure

- **For the paper:** Part 3 (the benchmark) is what answers Reviewer 1 — do it. Part 2 (§14a perf)
  is optional and reuses validated code; if you also want §14a as a regulatory anchor, apply fixes
  **A + D** first.
- **Close Phase 0:** run `profile_phase0.py` (provided) on ~2 simulated days in your Gurobi
  environment to get the agent-solve stage and the exact split — that is the only cost I could not
  measure remotely. It sorts cumulative time so `enwg_14a`, `deepcopy`, `run_timeseries`, and the
  linopy solve surface immediately.
