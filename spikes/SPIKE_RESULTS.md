# Option A feasibility spike — results

**Date:** 2026-07-24 · **Branch:** `paper/option-a-feasibility-test`
**Artifact:** [`option_a_feasibility_spike.py`](option_a_feasibility_spike.py) · raw output in [`spike_output.txt`](spike_output.txt)
**Run:** `PYTHONPATH=<repo> conda-env hamlet311 python spikes/option_a_feasibility_spike.py` (linopy 0.3.11, HiGHS 1.10, exit 0)

This is the half-day spike proposed in [`capacity_benchmark_scoping.md`](../capacity_benchmark_scoping.md) §5
and `REVISION_PLAN.md` §3.6 ("half-day spike first"). Its job was **not** to build the benchmark, but to
retire Option A's two biggest unknowns before committing to the ~1-week build.

## Verdict: all checks pass — Option A is mechanically feasible

The spike instantiates HAMLET's **real** component classes (`InflexibleLoad`, `Pv`, `Battery`, `Market`
from `hamlet/.../fbc/mpc/linopy/components.py` — no physics reimplemented), assembles **3 agents into one
shared `linopy.Model`**, adds the single coupling line `Σ_agents (import − export) ≤ S_rated ∀t`, and
inspects the solution and duals.

| # | Check | Result |
|---|---|---|
| 1 | **No-collision composition** — 3 agents' real components build into one MILP and solve | **PASS** (42 var-groups, 28 constraint-groups, 6 binary mode flags; HiGHS → optimal) |
| 2 | **Per-agent namespacing necessary & sufficient** — prefixed market names give 3 independent meters; a shared name collapses them to 1 (aliasing) | **PASS** |
| 3 | **Constrained optimum = achievable frontier** — tightening `S_rated` raises total system cost (1.7235e6 → 1.7395e6) | **PASS** |
| 4 | **Dual = local flexibility price (DLMP)** — LP relaxation yields a dual on the transformer constraint that is ~0 when unconstrained and >0 exactly where import sits at the cap (complementary slackness holds) | **PASS** |

The two unknowns from the scoping doc are retired:
- **Namespacing (risk #2 in the plan).** Confirmed: plant variables carry unique prefixes and never
  collide; the *only* thing that needs per-agent prefixing is the market/balance/slack naming — exactly the
  "one real refactor" the plan called out, no more.
- **MILP→LP relaxation for duals (risk #1, the main scientific decision).** Confirmed: relaxing the binary
  `_mode` flags to continuous [0,1] via a single choke-point (`LinopyComps.add_variable_to_model`) yields a
  pure LP whose dual is extractable (`model.dual['transformer']`) and **economically sensible** — the DLMP
  is 0 when the transformer is slack and spikes to the marginal cost of capacity exactly at the binding
  hours. This is the price object Reviewer 1 asked for.

## What the spike additionally taught us (refines the estimate)

These are small integration details not in the plan, found by using the real classes — they *reduce*
uncertainty and slightly sharpen (do not blow up) the ~1-week estimate:

1. **Build ordering matters.** The real `Battery` is a `SimpleStorage` subclass whose `_constraint_b2g`
   references the **market's** `_mode` variable, so each agent's **market must be defined before its battery
   constraints**. The assembly loop must respect this order (trivial once known).
2. **Battery needs extra sizing keys** (`b2g`, `g2b`) and a `markets={name: energy_type}` map in its kwargs —
   not just capacity/power/efficiency. All available from the scenario DB.
3. **Forecast column keys are mixed:** plant power columns are **plant-name-prefixed**
   (`{plant}_electricity`), while market columns are **global** (`energy_energy_in`, `energy_price_out`, …).
   The assembly must pull each from the right place in `agent.forecasts`.
4. **The LP relaxation is a one-line patch**, not a rewrite — flipping `binary=True` to continuous [0,1] at
   the single `add_variable_to_model` choke-point converts every mode flag at once.
5. **Speed confirms the runtime bracket.** A 3-agent × 24-step MILP solves in ~0.06 s and the LP essentially
   instantly. Extrapolating to ~104 agents the per-window LP stays a sub-second-to-seconds solve, so the
   full-year rolling horizon lands in the **"well under a day of compute"** bracket from the scoping doc.
   Dominant cost will be linopy model *construction* in Python, not the solve — consistent with the estimate.

## Caveats (unchanged from the plan, to state in the paper)

- **Simultaneity under relaxation.** With continuous mode flags a battery could in principle charge and
  discharge at once; round-trip efficiency damps this, but the LP-relaxation idealization must be stated.
  (Not exercised adversarially in this spike — a check worth adding in the full build.)
- **Scope:** synthetic 3-agent / 24 h / single-transformer toy. It proves the **mechanism**, not the
  numbers. The full build still needs: real scenario-DB wiring, rolling-horizon SoC carry-over, the KPI
  additions (median price, P90–P10 equity, carbon), and validation against a single-agent HEMS solve.

## Bottom line

The ~1-week Option A estimate in `capacity_benchmark_scoping.md` **holds and is de-risked**. The core
mechanic Reviewer 1 wants — a hard transformer constraint whose dual is the local flexibility price,
computed by reusing HAMLET's own asset physics — works end-to-end on the real code. Nothing surfaced that
would push Option A toward the multi-day/multi-week profile of Option B. Recommendation from the scoping
doc stands: keep Option A as a ready-to-build fallback; this spike confirms "ready" is real.
