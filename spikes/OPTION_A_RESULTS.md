# Option A — capacity-constrained (DLMP) benchmark: paper-ready results

**Branch:** `paper/option-a-feasibility-test` · **Scenario:** the Design 1–8 case-study feeder
(104 all-electric SFH agents, 400 kVA transformer, Forchheim, 2023). **Solver:** HiGHS (simplex),
LP relaxation. **Code:** [`option_a_run.py`](option_a_run.py), physics in
[`option_a_probe.py`](option_a_probe.py).

**Status:** 3 representative weeks **complete** (below). Full year **running** (~28 h; results
appended when done, from `spikes/run_year/`).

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
`VOLL = 11.03 €/kWh` (German median, €2017; 13.46 €/kWh inflated to €2023 at +22 % CPI) and `SLPₜ`
the aggregate residential load profile; unserved-energy results are reported across their
7.75/11.03/14.01 €/kWh county band. Heat is firm (these are all-electric heat-pump homes with no gas
boiler), so it can only be served by grid electricity through the heat pump.

---

## Results — 3 representative weeks (winter / shoulder / summer)

Weeks are 7-day SoC-linked runs centred on the highest-heat, median, and highest-PV days of 2023
(2023-12-04, 2023-03-24, 2023-05-27).

### 1. DLMP time series (the network-aware price)

| period | DLMP behaviour |
|---|---|
| **Shoulder** | **0** — transformer never binds. |
| **Summer** (high PV) | export pins the feeder at **−400 kW** for 4–5 midday hours/day; DLMP ≈ **0** (−0.002 €/kWh) — storage absorbs the surplus, **no curtailment**. |
| **Winter** (cold spell) | binds most hours; **daytime congestion DLMP ≈ 0.014 €/kWh (median)**; **spikes to the VOLL ceiling 8.2–8.4 €/kWh** on the hours that shed. |

Cold day (2023-12-04), hourly DLMP €/kWh: `7.7 7.7 8.2 7.8 8.2 8.2 8.2 8.3 8.4 · 0 0 0.01 0.01 0.01
0.05 0.04 0.04 0.04 0.04 0.04 0.04 0.04 0 0`. → shedding is concentrated in the overnight/early-morning
hours (feeder pinned at 400 kW, storage depleted → firm load shed at VOLLₜ); the daytime peak is met
from storage at a near-zero congestion price. Consistency check holds: DLMP ceiling = VOLLₜ − marginal
energy price (e.g. 8.44 ≈ VOLLₜ≈8.8 − 0.35).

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
4. **VOLL is doubly justified** — the ~10–13.5 €/kWh ceiling is both the MPC's numerical "don't-shed"
   penalty (≈ German price-cap) and the economic residential VOLL (Kachirayil); the result holds
   across the 7.75/11.03/14.01 band.
5. **Runtime.** ~280 s per committed day (48 h LP; HiGHS simplex; machine-load-sensitive) ⇒ full year
   ≈ 28 h. IPM is faster but returned duals unreliably, so simplex is used for the DLMP.

---

## Comparability to Designs 1–8 (verified)

Option A loads the **byte-identical** scenario: same 104 SFH agents, identical component counts
(battery 59, heat-store 75, HP 75, EV 96, PV 129) and sizings, identical input timeseries — confirmed
against all eight designs' executed inputs. (Manuscript note: the "3 commercial G0 points" text does
not match this scenario — it is all-residential with measured `NS_Last` load profiles.)
