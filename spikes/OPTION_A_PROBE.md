# Option A probe — full-scale cold-day DLMP benchmark

**Date:** 2026-07-24 · **Branch:** `paper/option-a-feasibility-test`
**Artifacts:** [`option_a_probe.py`](option_a_probe.py) · [`option_a_probe_results.json`](option_a_probe_results.json) · composition smoke test [`_probe_smoke.py`](_probe_smoke.py)
**Env:** conda `hamlet311`, linopy 0.3.11, HiGHS 1.10, solver `highs` (LP relaxation)

This is the scale-up of the 3-agent feasibility spike ([`SPIKE_RESULTS.md`](SPIKE_RESULTS.md)) to the real
104-agent case-study feeder with **all assets**, adding the two things the spike did not test:
heat pumps (COP + thermal buffer) and EVs (availability windows). It produces a real DLMP + cost
datapoint on the binding regime and firms up the full-scenario runtime estimate.

---

## Verdict

**Option A works end-to-end at full case-study scale. All four validation checks pass with heat
pumps, EVs, and heat-storage in the mix. Nothing surfaced that moves the ~1-week dev / <1-day compute
bracket.** The heat-pump/EV composition risk the spike could not test is **retired**. The probe
produces the reviewer's object — a distribution-level locational price (DLMP) from a hard transformer
constraint's dual — at 104 agents, and it behaves exactly as theory predicts.

The headline physical result is strong and paper-ready: **hard-securing this 400 kVA feeder on the
coldest day of 2023 binds the transformer for 20 of 24 hours and, even with perfect central
coordination of every battery/EV/heat-store, forces ~425 kWh/day of unserved demand, with the local
price spiking to ~9.6 €/kWh (the value-of-lost-load ceiling).** No price-based decentralized design
can beat this frontier — which is precisely the "third way" answer to Reviewer 1.

---

## What was built

A standalone module (`option_a_probe.py`) — **not** in the executor loop, no pandapower — that:

1. **Reuses HAMLET's real data path.** Loads the generated case-study scenario via `Database`, and
   uses each agent's own `Forecaster.make_all_forecasts` (perfect foresight) to build the exact
   forecast frame the MPC uses — including correctly-assembled market prices, HP COP, and EV
   availability. No hand-built inputs; guaranteed identical to what Designs 1–8 see.
   *(Reading inputs, not mutating any scenario YAML/JSON — the 104-agent population is identical to
   the eight designs by construction.)*
2. **Reuses the real component classes** (`InflexibleLoad`, `Heat`, `Dhw`, `Pv`, `Hp`, `Ev`,
   `Battery`, `HeatStorage`, `Market`) instantiated exactly as `MpcBase.create_plants/create_markets`
   do — no physics reimplemented — composed into **one shared `linopy.Model`**.
3. **The namespacing refactor** (the one known refactor): market/balance/slack variables are
   per-agent prefixed. *Finding:* this must also propagate into each plant's `markets` map, because
   the `Battery` b2g constraint references the market **mode** variable by name — plant vars alone
   are not the whole story (see Findings).
4. **Two-sided transformer coupling** `-S_rated ≤ Σ_agents net_grid_t ≤ +S_rated` for all t, at
   `S_rated = 400 kW` (confirmed `sn_mva = 0.4`; DC power flow ⇒ real power, matching the paper's
   transformer-utilization KPI and the Design-6 loading signal). Both directions carry duals, so the
   import-side (winter) and export-side (summer PV) both produce a DLMP.
5. **LP relaxation for duals** — binary mode flags relaxed to continuous [0,1] via a single
   choke-point, so the coupling constraint's dual exists = DLMP. *This makes the frontier an
   optimistic (relaxed) bound* — HP on/off and EV-connection integrality are relaxed — which is
   expected and consistent with DLMP theory; the MILP is kept runnable as a reference (see Runtime).
6. **Penalized slacks** as first-class outputs: unmet demand / EV-target / comfort = VOLL
   (**10 €/kWh**, = HAMLET's internal `1e5` penalty in the confirmed unit scale €/kWh × 1e4);
   spilled/curtailed generation ≈ free (breaks ties). The DLMP is therefore capped by VOLL: it cannot
   exceed the cost of shedding — a deliberate, reported choice.

---

## Validation at scale (repeat of the spike's 4 checks, now with HP + EV + heat-storage)

| # | Check | Result |
|---|---|---|
| 1 | Full 104-agent model, all assets, composes into one model and solves | **PASS** (36,408 rows × 59,534 cols LP; HiGHS optimal) |
| 2 | Per-agent namespacing → N distinct meters (no aliasing) | **PASS** (104 meters) |
| 3 | Frontier monotonicity (tighter `S_rated` → higher total cost) | **PASS** (see frontier) |
| 4 | DLMP ≈ 0 unconstrained, > 0 iff transformer binds, complementary slackness holds | **PASS** |

Composition smoke test (`_probe_smoke.py`) separately confirmed a single real agent with HP + EV +
heat-storage + dual (electricity **and** heat) energy balances solves with zero slack when
unconstrained — i.e. the heat side is modelled correctly.

---

## Results

### Cold day — 2023-12-04 (auto-selected: peak heat demand, near-zero PV)

> The handover said "a cold February day"; auto-selecting the highest-heat / lowest-PV day of 2023
> returns **4 Dec** — same binding regime (deep winter, no PV, peak heat-pump load). Used as the
> conservative worst-case anchor.

| Quantity | Value |
|---|---|
| **DLMP (local flexibility price)** | peak **+9.65 €/kWh**, binding **20 / 24 h** |
| **Cost premium of security** (total, energy + VOLL·unmet; con − uncon) | **+€4,107 / day** |
| &nbsp;&nbsp;of which: energy-cost change | −€139 (sheds ⇒ buys less) |
| &nbsp;&nbsp;of which: VOLL·unmet | +€4,246 |
| **Unmet demand** (electrical) = theoretical-min load shed | **424.6 kWh / day** |
| Unmet heat (comfort) · EV-target miss · PV curtailment | 0 · 0 · 0 kWh |
| Feeder flow | pinned at **400 kW** import (cap) 20 h; unconstrained peak ≤ 500 kW (frontier binds only below 500) |
| Peak process memory | 703 MB RSS |

**DLMP shape (€/kWh, hourly):** `9.6 9.6 9.6 9.6 9.6 9.6 9.6 9.6 9.6 · 0 · 0 · 0.01 0.01 0.01 0.04 0.04
0.04 0.04 0.04 0.04 0.04 0.04 · 0 · 0`. Two regimes:
- **Overnight (h0–8): DLMP ≈ VOLL (9.65 €/kWh)** — flexibility exhausted (battery starts at 10 % SoC,
  no PV, high heat load) ⇒ the optimum **sheds** load. This is where the 425 kWh unmet lands.
- **Day/evening (h11–21): DLMP ≈ 0.01–0.04 €/kWh** — feeder still pinned at 400 kW, but demand is met
  by discharging storage charged earlier ⇒ only a mild congestion price (storage-shifting cost).

Consistency check: DLMP ceiling = VOLL − marginal energy price ≈ 10 − 0.35 = **9.65 €/kWh** ✓ (the
price of transformer capacity is the shed value minus the energy you'd otherwise have bought).

**Frontier (S_rated kW → total cost incl. VOLL, €/day):** `∞→3466 · 800→3466 · 600→3466 · 500→3466 ·
400→7573 · 350→17585 · 300→29024`. The feeder is unconstrained down to ~500 kW; below that the cost
rises steeply as shedding grows — monotone, as required.

### Shoulder day — 2023-03-24

Transformer never binds: feeder peak +121 / −79 kW, **DLMP = 0**, no unmet, cost premium **€0**. The
feeder is comfortable outside the winter peak.

### Summer high-PV day — 2023-05-27 (export side)

Export binds at **−400 kW for 6 midday hours** (h10–15). **DLMP = −0.016 €/kWh** (small negative =
value of export capacity), **no unmet, no curtailment** — batteries/EVs absorb the excess PV at a
cost premium of just **€6/day**. The export-driven overload the reviewer asked about is real but
cheap to manage with storage on this feeder; it does not force curtailment the way the winter import
peak forces shedding.

---

## Composition findings / surprises (heat pumps + EVs)

None move the estimate; all are the expected class of integration detail, reported for the writeup:

1. **HP + EV + heat-storage compose cleanly** with the real classes and real perfect-foresight data —
   the main thing this probe set out to test. Electricity **and** heat balances both work per agent.
2. **Battery `b2g` couples to the market mode variable by name.** `Battery._constraint_b2g`
   (`components.py:922`) references `model.variables['{market}_mode']`, so the per-agent market prefix
   must be threaded into each plant's `markets` map — the namespacing refactor is slightly broader
   than "market/balance/slack vars" alone.
3. **No explicit 1R1C building-temperature model.** HAMLET's MPC meets a **fixed heat-demand time
   series** (from `Heat`/`Dhw`) using the heat pump + a heat-storage buffer; there is no building
   temperature state or 20 °C setpoint to relax. So "comfort loss" is reported as **unmet heat energy
   (kWh)**, not under-temperature degree-hours. On the cold day unmet heat = 0 (HP + buffer met all
   heat; the shedding was **electrical**, i.e. base/EV load). This deviates from the handover's
   "1R1C / 20 °C" framing and should be stated in the paper.
4. **PV is non-curtailable** (`controllable: False`) in the case study — consistent with the eight
   designs. Curtailment, if needed, would appear as a balance slack; on all three probe days storage
   absorbed the excess, so curtailment was 0.
5. **Initial storage state drives the overnight shed.** SoC is seeded from `plants.json` fractions
   (battery **10 %**, EV 80 %, heat-store 50 %) — HAMLET's simulation-start values. The h0–8 shedding
   (hence the 425 kWh and most of the €4,107 premium) is **sensitive to this**: a full run with
   inter-day SoC linking would start the cold day with a fuller battery and shed less. The **daytime
   congestion price (~0.04 €/kWh, h11–21) is the robust part**; the overnight VOLL spike is
   init-SoC-dependent. This is exactly the inter-day-coupling caveat flagged for the production run.
6. **MILP reference does not converge at scale.** The integer model (~10 k binaries at 104 agents ×
   24 h) did not return an optimum in 180 s (status `unknown` after 270 s). The **LP relaxation is the
   shippable artifact** — and is the theoretically-correct choice for duals anyway. The relaxation gap
   vs. the MILP could not be measured here; bound it later on a smaller agent count or a longer MILP
   run if a referee asks.

---

## Runtime + horizon assessment

**Per 24 h window at 104 agents (measured):** model build ≈ **62 s** (linopy Python-side construction,
the dominant cost — *not* the solve), LP solve ≈ **23 s**, peak memory ≈ **0.7–0.9 GB RSS**. Total
probe wall-clock (3 days + 7-point frontier + one non-converging MILP) = **818 s (~14 min)**.

**Full-year extrapolation** using the cold day as a conservative per-day anchor (worst-case binding):

| Horizon option | Feasible? | Est. compute | Note |
|---|---|---|---|
| (i) Monolithic full-year LP | **No** | — | ~365× the 24 h model (≈ 22 M cols); memory ~tens–>100 GB, exceeds a workstation |
| (ii) Rolling 24 h — **daily** windows (365) | **Yes** | **~8.7 h** naive; **~2.3 h** if the model is built once and only coefficients/RHS are updated per day | matches the agent designs' 24 h horizon |
| (ii′) Rolling 24 h — **hourly** re-optimization (8760) | Yes | ~8.6 days | only if receding-horizon *control* fidelity is needed; unnecessary for a frontier |
| (iii) Independent days + SoC linking | **Yes (recommended)** | **~8.7 h** naive | breaks inter-day storage arbitrage (minor for winter congestion; but note the init-SoC sensitivity above) |
| Reduction: 3 representative weeks (21 days) | Yes | **~30 min** | if the full year proves unnecessary |

**Go/no-go on horizon:** rule out the monolithic LP (memory). Use **independent daily 24 h windows
with state-of-charge carried across days** (option iii) — it is the cheapest faithful choice
(~8.7 h, comfortably < 1 day), matches the paper's 24 h perfect-foresight framing, and the ~62 s
build is easily amortized by building once and updating coefficients (→ ~2 h). The single-day
independence only affects multi-day storage arbitrage, which matters most for exactly the overnight
shedding number — so SoC linking is worth the small extra effort for the production cold-week.

**Estimate confirmation:** the **~1-week dev / < 1-day compute** bracket from
`capacity_benchmark_scoping.md` **holds and is now demonstrated at full scale.** This probe (build +
data wiring + HP/EV + duals + three days) was completed in one working session; the remaining
production work is the SoC-linked rolling loop, the KPI wiring (median price, P90–P10 equity, carbon),
and validation against the eight designs — all within the estimated week.

---

## Recommendation

Option A is real and de-risked at case-study scale. If the reframe-only defence is challenged and a
referee wants the number, this is a **~1-week build to a full-year artifact**, and the cold-day probe
already gives a defensible headline: *on this feeder, hard transformer security under perfect
coordination still forces ~425 kWh/day of unserved demand on the coldest day at a local price of
~9.6 €/kWh — a frontier no price-based design can beat.* Before shipping, (a) switch to SoC-linked
daily windows so the overnight shed isn't an init-SoC artifact, (b) state the fixed-heat-demand (no
1R1C) and LP-relaxation caveats explicitly, and (c) decide VOLL deliberately (it caps the DLMP; 10
€/kWh used here).
