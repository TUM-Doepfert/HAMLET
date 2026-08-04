# DLMP frontier benchmark — capacity-constrained central optimum: paper-ready results

**Branch:** `paper/option-a-feasibility-test` · **Scenario:** the Design 1–8 case-study feeder
(104 all-electric SFH agents, 400 kVA transformer, Forchheim, 2023). **Solver:** HiGHS (simplex),
LP relaxation. **Code:** [`frontier_run.py`](frontier_run.py), physics in
[`frontier_model.py`](frontier_model.py).

**Status:** full year **complete** (365/365 days) and 3 representative weeks complete. **Energy priced
at the raw ENTSO-E DE 2023 day-ahead price** (symmetric, no retail premium / feed-in offset / grid fee;
floored at 0 — the ≈301 negative-price hours otherwise trigger a non-physical shed), VOLL median
**13.35 €/kWh** (Kachirayil 2025 × CPI 1.21). Data in `results/run_year/` (DA), `results/run_year_flat/`
(flat-price reference). Runtime ~26.7 h (HiGHS simplex, Gurobi fallback on solve failures; checkpoint/
resume across restarts).

---

## Results — full year 2023 (headline, day-ahead price)

| Metric | Annual value |
|---|---|
| **EENS** (unserved firm electrical energy) | **0.86 MWh/yr (864 kWh)** = **0.057 %** of 1,506 MWh demand |
| **LOLE** (hours/year with unserved energy) | **9 h/yr** (early-December cold spell) |
| unserved heat · EV-target miss · PV curtailment | 0 · 0 · 0 |
| **Cost premium of security** (constrained − unconstrained) | **€37,886/yr** |
| Transformer loading | feeder **at the cap (100 %) for 4,497 h/yr (51 %)** — the day-ahead price drives synchronized cheap-hour charging; of these, **4,292 h (49 %) carry a nonzero DLMP** (priced congestion; import 2,781 / export 1,511), the rest sit at the cap with μ≈0 |
| **DLMP** `λ = P_DA + μ` | off-peak λ **tracks the day-ahead price** (~0.10 €/kWh); congestion μ rises to the (night-scaled) VOLL, **max λ 9.06 €/kWh** at binding-import hours; export-binding gives **negative μ (to −0.38 €/kWh)**, pricing summer PV down |
| Peak import / export | 400 / −400 kW (held at the cap by construction) |

**Reading:** under a real day-ahead price, the constrained central optimum still **hard-secures** the
400 kW feeder for essentially the whole year — peak ≤100 % every hour, only **864 kWh (0.057 %)** of
firm demand unhostable (9 loss-of-load hours in the December cold spell). But the day-ahead price
creates genuine **energy-vs-capacity tension**: the *unconstrained* optimum would arbitrage flexible
load hard into cheap hours, and respecting the transformer forgoes that — so the **security premium is
€37,886/yr** and the feeder binds **4,292 h/yr** (≈49 % of hours). The DLMP now varies with the
day-ahead price off-peak and spikes to VOLL only when firm load is actually shed. Even the cooperative
optimum is pulled toward cheap-hour synchronization — the paper's thesis — but the hard constraint
converts that into *priced congestion*, not the 149–435 % overloads the price-based designs incur.

**One-line diff vs. flat-price run** (`run_year_flat`): **what moved a lot** — premium €3,451 → **€37,886
(~11×)**, binding hours 218 → **4,292 (~20×)**, DLMP now genuinely time-varying (was flat 0/VOLL);
**what moved moderately** — EENS 493 → **864 kWh (+75 %)**, LOLE 7 → **9 h**; **what held** — peak
≤100 %, time>100 % = 0, PV curtailment 0, and the qualitative securability result. The flat price had
hidden the real cost of the capacity constraint.

### Policy statement: shed or reinforce

The feeder can be hard-secured for the whole year either way:

> **Shed ~0.86 MWh/yr (0.057 % of demand), *or* reinforce the transformer by ~120–155 kW (to ~520–555 kW).**

The upper bound, **155 kW**, is anchored on the **trajectory-independent firm peak of 555 kW** =
`max(inflexible load + heat-pump electricity)` over the year — the electrical demand that cannot be
shifted or shed; a transformer at 555 kW hosts it even with *zero* flexibility available. The lower
bound (~120 kW) reflects the flexibility that is realistically available at the peak (the cold-day
shed peak was ~120 kW). Either figure is a small, tangible reinforcement.

**Nature of the shed (state explicitly).** The annual 0.86 MWh is an **event-driven, trajectory-sensitive**
quantity: it arises only because a **sustained late-autumn storage depletion** left the batteries/heat-
stores low when the Dec 2–3 cold snap hit. A fresh-warmup window enters December with headroom and sheds
nothing. So the **magnitude is weather-year-specific**, whereas the **qualitative result (the feeder is
essentially securable under coordination) and the firm-peak reinforcement bracket (≤155 kW) are robust**
— the firm peak is a raw-demand quantity independent of the storage trajectory or the VOLL.

---

## Frontier vs. Designs 1–8 — grid KPIs (the headline comparison)

Grid KPIs in the paper's own terms (transformer loading distribution + redispatch). Design values are
computed from each design's `res_trafo.csv`; the redispatch split (demand-reduction = import/winter
relief, PV-curtailment = export/summer relief) reproduces the paper's stated D4→D7/D8 deltas
(5.9 / 4.2 MWh), confirming the method. The **frontier holds peak loading = 100 % by construction**;
its "redispatch" is the *minimum* preventive redispatch (0.86 MWh shed, 0 curtailment — the surplus
is stored, not spilled).

| Design | Peak | Median | Operational¹ | Time >100 % | Redispatch demand-red.² | Redispatch PV-curt.² | **Total redispatch** | Unserved firm load |
|---|---|---|---|---|---|---|---|---|
| 1 — uniform, no HEMS | 149 % | 34 % | 103 % | 5.0 % | 16.2 | 4.3 | **20.5 MWh** | 0 (overloads) |
| 2 — uniform + HEMS | 163 % | 32 % | 102 % | 4.6 % | 15.8 | 4.2 | **20.0 MWh** | 0 |
| 3 — dynamic price | 427 % | 28 % | 125 % | 7.0 % | 91.1 | 2.2 | **93.3 MWh** | 0 |
| 4 — price bands | 435 % | 30 % | 118 % | 6.4 % | 68.2 | 1.8 | **70.0 MWh** | 0 |
| 5 — + grid-fee levels | 405 % | 28 % | 131 % | 8.1 % | 109.9 | 1.6 | **111.5 MWh** | 0 |
| 6 — + dynamic grid fee | 434 % | 29 % | 118 % | 6.5 % | 67.7 | 1.5 | **69.2 MWh** | 0 |
| 7 — LEM (levels) | 280 % | 21 % | 116 % | 6.1 % | 62.5 | 1.6 | **64.1 MWh** | 0 |
| 8 — LEM (dynamic fee) | 289 % | 22 % | 116 % | 6.3 % | 63.8 | 2.0 | **65.8 MWh** | 0 |
| **Frontier (DLMP)** | **100 %** | 100 % | 100 % | **0 %** | **0.86** | **0** | **0.86 MWh** | **0.86 MWh + €37,886/yr** |

¹ Operational = **mean loading of the 10 % highest |transformer flows|** (paper caption definition).
Redispatch in MWh/yr. Frontier median = operational = 100 % under the day-ahead price: the feeder sits
*at* the cap **51 % of the year** (4,497 h — hence the median is exactly 100 %; ~49 % of those carry a
nonzero DLMP) but is never driven above it. NB: the paper's *figure* legend labels this "q=0.90" and plots the 90th-percentile (~89 %);
the figure/legend and this caption disagree — worth reconciling in the paper (use the mean here per the caption).
² Direction verified from `p_lv_mw`: the overload hours are winter overnight import (p_lv<0, Jan/Feb/Nov/Dec, synchronized charging) → demand-reduction; summer midday export (p_lv>0, May–Sep, PV) → curtailment.

**The complexity–performance paradox, quantified.** Every price-based design secures "zero unserved
energy" only by silently overloading the 400 kVA transformer to **149–435 % of rating for 4.6–8.1 %
of the year**, which would require **20–112 MWh/yr of curative redispatch** to relieve. The
capacity-constrained optimum instead holds the feeder at **≤100 % every hour** with just **0.86 MWh/yr
of preventive redispatch**, at a security premium of **€37,886/yr**. The gap between the designs'
20–112 MWh and the frontier's 0.86 MWh is the *coordination waste*: redispatch that better coordination
eliminates. The redispatch is dominated by **winter demand-reduction from synchronized charging**
(demand-reduction 16–110 MWh vs PV-curtailment only 1.5–4.3 MWh) — and the dynamic-price designs (3–6)
are the **worst** (peaks to 435 %, 68–110 MWh demand-reduction), because global price signals
**synchronize** the flexible fleet into the same low-price overnight hours, the exact paradox the paper
argues. The frontier reduces this winter demand-reduction to **0.86 MWh** (firm-load shedding in the
December cold spell) and the small PV-curtailment to **0**.

---

## Methods (drop-in paragraph)

We compute the capacity-constrained social optimum as a single linear program over all 104 agents,
reusing HAMLET's own asset models (inflexible load, PV, heat pump + heat-storage, EV, battery,
market) composed into one shared `linopy` model with per-agent-prefixed market/balance variables.
Each agent's physics and per-agent energy balances (electricity and heat) are retained exactly; the
only coupling added is the transformer limit, `−S̄ ≤ Σₐ (importₐ,ₜ − exportₐ,ₜ) ≤ S̄` for all t, with
`S̄ = 400 kW` (the transformer apparent-power rating; DC/real-power convention, matching the paper's
loading KPI). The binary operating-mode flags are relaxed to [0,1], so the model is a convex LP whose
dual on the transformer constraint is the distribution-level locational price (DLMP); this makes the
frontier an optimistic (best-achievable) bound, as intended. Demand is served under perfect foresight
over a 48 h **receding horizon** committed one day at a time (storage state carried across days),
matching the designs' 24 h MPC horizon while avoiding end-of-horizon storage-draining. Unserved firm
load — **electrical and heat alike** — is penalised at the temporally-scaled residential
value-of-lost-load of Kachirayil et al. (2025), `VOLLₜ = VOLL · SLPₜ/SLP̄` (Eq. 2), with
`VOLL = 11.03 €/kWh` (German median, €2017; **13.35 €/kWh** inflated to €2023 at **+21 % CPI**, Destatis
VPI 2020=100: 96.4→116.7) and `SLPₜ` the aggregate residential load profile; unserved-energy results are
reported across their €2017 county band 7.75/11.03/14.01 (€2023: **9.38/13.35/16.96**). Heat is firm
(these are all-electric heat-pump homes with no gas
boiler), so it can only be served by grid electricity through the heat pump.

---

## Results — 3 representative weeks (winter / shoulder / summer)

Weeks are 7-day SoC-linked runs centred on the highest-heat, median, and highest-PV days of 2023
(2023-12-04, 2023-03-24, 2023-05-27).

### 1. DLMP time series (the network-aware price)

| period | DLMP behaviour |
|---|---|
| **Shoulder** | **0** — transformer never binds. |
| **Summer** (high PV) | export pins the feeder at **−400 kW** for 4–5 midday hours/day; DLMP ≈ **0** (−0.002 €/kWh) — the surplus above the cap is self-consumed by shifting flexible charging into the PV hours, **no curtailment** (see mechanisms). |
| **Winter** (cold spell) | binds most hours; **daytime congestion DLMP ≈ 0.014 €/kWh (median)**; **spikes to the VOLL ceiling 8.2–8.4 €/kWh** on the hours that shed. |

Cold day (2023-12-04), hourly DLMP €/kWh: `7.7 7.7 8.2 7.8 8.2 8.2 8.2 8.3 8.4 · 0 0 0.01 0.01 0.01
0.05 0.04 0.04 0.04 0.04 0.04 0.04 0.04 0 0`. → shedding is concentrated in the overnight/early-morning
hours (feeder pinned at 400 kW, storage depleted → firm load shed at VOLLₜ); the daytime peak is met
from storage at a near-zero congestion price. Consistency check holds: DLMP ceiling = VOLLₜ − marginal
energy price (e.g. 8.44 ≈ VOLLₜ≈8.8 − 0.35). Note the shed lands overnight (low SLP ⇒ VOLLₜ ≈ 8–9),
*not* at the higher-VOLLₜ evening peak (which storage covers), so the DLMP peak is ~8.8, not the
evening ceiling of ~20.

**Figure:** [`fig_dlmp.pdf`](fig_dlmp.pdf) — DLMP (with the VOLLₜ ceiling) and feeder flow for
representative winter / shoulder / summer days: winter DLMP pinned at VOLLₜ on the overnight shed hours
(feeder at +400 kW); shoulder flat at 0 (feeder inside ±400); summer feeder pinned at −400 kW (export
at cap) with DLMP ≈ 0 (surplus self-consumed, priced near zero).

### 2. Reliability indicators (headline)

| metric | 3-week value |
|---|---|
| **EENS** (unserved firm electrical energy) | **459 kWh** (entirely in the winter cold spell) |
| &nbsp;&nbsp;cold day (Dec 4) / Dec 3 / Dec 2 | 342 / 117 / 0 kWh |
| **LOLE** (hours with unserved energy) | **6 h** |
| unserved heat · EV-target miss · PV curtailment | 0 · 0 · 0 kWh |
| EENS as % of period demand (109.2 MWh) | 0.42 % |
| **Annual electrical demand served** (EENS denominator) | **1,506 MWh** (base + heat-pump electricity + EV) |

This unserved electrical energy is the firm demand the 400 kW transformer cannot host even under
perfect central coordination — a lower bound on required reinforcement. *(Annual EENS/LOLE and
EENS-%-of-1,506-MWh come from the full-year run.)*

### 3. Cost premium of security

**€3,267** over the 3 weeks (constrained optimum − unconstrained optimum), essentially all in the
winter week (€3,277; summer −€10; shoulder €0). It is dominated by VOLLₜ·(unserved energy); the
constrained optimum's *energy* bill is actually lower (it buys less when it sheds).

### 4. Minimum redispatch the optimum uses

**459 kWh demand-reduction, 0 kWh PV-curtailment** (3 weeks). The best-achievable coordination secures
the feeder purely by shedding firm load in the winter cold spell; it never needs to curtail PV
(summer surplus is absorbed by storage). Directly comparable to `fig:redispatch`.

### 5. Frontier vs. Designs 1–8 (framing)

By construction the optimum holds **peak loading = 100 %** every hour (feeder never exceeds 400 kW).
The comparison is therefore *what it costs* to guarantee that: **459 kWh unserved + €3,267 premium
(3 weeks)** — versus the transformer **overloads** the market-based designs incur while never shedding
firm load. Populate against the eight designs' peak-loading / overload-hours KPIs from
`results_paper/` for the final table.

---

## Findings / caveats (for methods & limitations)

1. **Firm heat is decisive.** Pricing unserved heat cheaply (gas backup) collapses the benchmark —
   the planner curtails ~all heat pumps and the feeder never binds. There is no gas boiler in the
   case study, so heat is firm at VOLL; the shed then lands on electrical load (unmet heat = 0). This
   choice must be stated and justified by the all-electric premise.
2. **Receding horizon matters.** Non-overlapping daily blocks drain storage at each horizon end,
   over-stating the cold-spell shed (cold-day EENS 1,122 → **342 kWh** once a 48 h/commit-24 h
   receding horizon is used). The reported numbers use the receding horizon.
3. **Optimistic bound.** LP relaxation (fractional HP/EV/battery modes) + perfect foresight ⇒ the
   frontier is a best-case; real decentralized designs do worse. This is the intended interpretation.
4. **VOLL is doubly justified and the result is VOLL-robust.** The ~10–13.5 €/kWh ceiling is both the
   MPC's numerical "don't-shed" penalty (≈ German price-cap) and the economic residential VOLL
   (Kachirayil). *Sensitivity (verified on a shedding window):* unserved energy varies only **1.5 %
   across the 7.75 → 14.01 €/kWh band** (shedding is a feasibility outcome — the planner only cuts when
   the transformer is full and all flexibility is exhausted, and any VOLL in this range ≫ the 0.35 €/kWh
   tariff, so serving is always cheaper than cutting). **Only the € premium scales with VOLL**
   (~linearly: 1.91× for a 1.81× VOLL increase). So the EENS/LOLE headline does not depend on the VOLL
   assumption.
   *Trajectory note:* the annual 0.86 MWh shed is also storage-state-sensitive — it appears only because
   the storage was depleted by a preceding late-autumn cold period when the Dec 2–3 snap hit; a
   fresh-warmup window enters December with headroom and sheds nothing. This makes the unserved energy a
   rare multi-day-depletion event, reinforcing that the feeder is essentially securable.
5. **Runtime.** ~280 s per committed day (48 h LP; HiGHS simplex; machine-load-sensitive) ⇒ full year
   ≈ 28 h. IPM is faster but returned duals unreliably, so simplex is used for the DLMP.

### Premium decomposition (day-ahead price)

**€37,886/yr = €31,011 (foregone energy arbitrage) + €6,875 (VOLL-on-shed).** The premium is now
**dominated (82 %) by the arbitrage the transformer *prevents***, not by lost load: the unconstrained
optimum shifts flexible load hard into cheap day-ahead hours, and respecting the 400 kW cap forgoes
€31,011 of that. VOLL-on-shed = `Σₜ VOLLₜ·shedₜ` = 864 kWh × **7.96 €/kWh effective** (shed-hour-weighted,
night-scaled — the December shed is overnight, where SLP and hence VOLLₜ are low). Only this €6,875 part
scales with the VOLL assumption; the €31,011 arbitrage part does not — so the premium is **less
VOLL-sensitive** than under the flat price. *(Flat-price reference: €3,451 = €4,023 VOLL-on-shed −
€572 reshuffle saving — no arbitrage term, because a flat price offers nothing to arbitrage.)*

### Flexibility mechanisms (verified from the dispatch; there is no V2G)

The assets can **charge** but EVs cannot discharge (v2g = v2h = 0) and batteries cannot export to grid
or charge from grid (b2g = g2b = 0; batteries charge only from on-site PV, discharge only to own load).
So two distinct mechanisms, not one "9 MWh buffer":

- **Winter (import relief):** battery *discharge to own load* (~97 kW aggregate, limited because it can
  only pre-charge from the weak winter PV), **EV charge-deferral** out of the peak (aggregate EV
  charging ≈ 0 kW at the peak — deferred, not discharged), and heat-pump load-shifting through the
  thermal store. The residual firm heat-pump load that none of these can cover is what sheds.
- **Summer (export relief):** the surplus that would push export past −400 kW is **self-consumed by
  shifting flexible charging into the midday PV hours** (battery charging ~75 kW, EV charging), not by
  storing 900 kW in a 1.9 MWh battery. This is a load-shift/self-consumption result and is best-case
  (perfect foresight). Its magnitude is small — PV-curtailment is only 1.5–4.3 MWh even in the designs.

Redispatch comparison chart: [`fig_redispatch.pdf`](fig_redispatch.pdf) (drop-in for `fig:redispatch`).

---

## Comparability to Designs 1–8 (verified)

The benchmark loads the **byte-identical** scenario as all eight designs: same 104 connection-point agents,
identical component counts (battery 59, heat-store 75, HP 75, EV 96, PV 129, 148 inflexible loads) and
sizings, identical input timeseries — confirmed against all eight designs' executed inputs. The load
structure matches `case_study.tex` exactly: **104 connection points = 101 residential + 3 commercial**,
with 145 dwellings (74 single-load points = 71 SFH + 3 commercial, 21 DFH, 9 MFH totalling 32
dwellings). The paper's "444 MWh" is the *residential* household-electricity line; total electrical
demand served (base + HP electricity + EV = the EENS denominator) is 1,506 MWh.

*Small manuscript-vs-run note:* in the executed scenario all 148 loads (including the 3 commercial
points) use the measured `NS_Last` LV profiles — the G0 commercial profile described in the manuscript
was not applied in this generated version. Effect is negligible (3/148 loads); residential VOLL is
applied to all, as flagged.
