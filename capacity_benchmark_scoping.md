# Capacity-constrained benchmark — effort & runtime scoping

**Purpose.** Decide whether to keep the reframe-only defence, or actually produce the
capacity-constrained number a reviewer might insist on. This is a *scoping* document — no
simulation was run. It verifies the two implementation options against the real HAMLET code and
brackets their cost. It reconciles with (and does not duplicate) `REVISION_PLAN.md`, whose "Part 3"
is essentially Option A below; the code claims that plan makes were spot-checked and hold.

**Scope note / one number to confirm.** `REVISION_PLAN.md` Part 1 measured the scenario-1 grid at
**246 buses, 1 transformer, 469 loads, 263 sgen, ~104 agents**; this handover says ~145 households.
The gap doesn't change any order-of-magnitude below, but confirm the exact agent count before
quoting a runtime in the rebuttal.

---

## 1. The capacity point (sanity-check the framing)

Two reviewers independently flagged that none of the eight compared designs enforces the transformer
apparent-power limit as a **hard constraint**, and none derives a **price from that constraint** (a
distribution LMP, or a local flexibility market where the transformer limit binds and its dual sets
the local price). Every design uses tariffs, grid fees, or a corridor-bounded local energy market —
all *indirect* signals. Designs 6 and 8 come closest with a feeder-state-dependent dynamic grid fee
computed from a DC power-flow forecast (`enwg_14a.py:__calculate_variable_grid_fees`, following
Chu2025), but that fee is capped at 200 % of the base fee (`enwg_14a.py:179`) and **saturates** — it
never hard-enforces the limit. The reviewer's ask is a mechanism where the limit *cannot* be
violated and the price is the shadow value of that limit. Producing that number requires either a
constrained central optimum whose dual is the price (**Option A**), or a ninth agent-based design
that clears a market against the constraint (**Option B**).

---

## 2. Option A — Constrained central optimum (a bound + its dual)

A single social-planner optimization over a rolling 24 h horizon that dispatches every flexible asset
in the feeder to minimize total energy cost, subject to each asset's existing physics **plus one
coupling line**: `Σ_agents net_power_t ≤ S_rated ∀t`. The optimum is the achievable frontier ("best
any network-aware mechanism could do"); **the dual of the coupling constraint is the local
flexibility price / DLMP**. Under convexity this allocation is exactly what a DLMP-based local
flexibility market would reach — so it answers R1's request *without* simulating a market.

**Can HAMLET express this?** Yes, by reuse — and it is cleaner as a standalone solve *outside* the
executor loop, reusing HAMLET's time series and asset constraints as inputs. It is **not** "turning
HAMLET centralized"; D1–D8 stay decentralized.

**Where the code lands.**
- **Reused as-is:** `hamlet/executor/utilities/controller/fbc/mpc/linopy/components.py` — every plant
  exposes `define_variables` / `define_constraints` and prefixes each variable with a globally-unique
  15-char plant ID, so all agents' plants drop into one shared `linopy.Model` with **no name
  collisions and no "agent" dimension needed** (verified against `mpc_linopy.py:63–86`).
- **Reused objective pattern:** `mpc_linopy.py:158–185` — market `_costs` added, `_revenue`
  subtracted, `1e5·slack` penalty. Sum this across agents.
- **The one real refactor — per-agent namespacing:** market/balance/slack variables use
  **non-unique** names (`balance_{energy}`, `{energy}_generation_slack`, `{market}_costs`;
  `mpc_linopy.py:93–149`). Instantiate one `Market`/balance per agent with an **agent-prefixed** name.
  Plant vars are already safe; this is the only namespacing change.
- **The one new line:** `Σ_agents (market_in_{a,t} − market_out_{a,t}) ≤ S_rated` (transformer
  `sn_mva`; scenario 1 has exactly 1 transformer). Mind units — HAMLET works in Wh with explicit Δt.
- **New standalone module:** e.g. `scripts/benchmark_capacity.py`, loading the scenario DB and writing
  results in the existing `results/<scenario>/` layout (`setpoints.ft`, `market_transactions.ft`,
  `res_trafo.csv` with `loading_percent = Σ net / S_rated`). Not in the executor loop ⇒ **no
  `while not grid_ok`, no per-timestep DB deepcopy, no pandapower**.

**Solver & problem size.** LP (see risk 1), solved with Gurobi or HiGHS — both present
(`gurobipy==11.0.2`, `highspy==1.10.0`, `linopy==0.3.11`). Per 24 h window: ~104 agents × ~9 plants ×
24 steps ≈ **low-tens-of-thousands of continuous variables**, one coupling constraint per step. This
is a trivial LP for Gurobi/HiGHS (sub-second to a few seconds each).

**Estimated runtime.** Dramatically below the 4-day agent-based anchor. The heavy machinery that makes
the anchor 4 days — per-agent RTC+MPC re-solves, double-auction clearing, the per-timestep full-DB
`deepcopy` (`setup.py:110`), and the up-to-11× `while not grid_ok` iteration — is **all absent** here;
it's one LP per window. Dominant cost is likely **linopy model construction in Python**, not the solve.
Bracket: **~1–5 hours single-threaded** for the full 8760-window year; **minutes** if run on
representative/extreme days only (the constraint binds only in winter HP peaks and sunny PV-export
hours, pullable from existing results). Call it **well under a day of compute** either way.

**Effort: ≈ 4–7 person-days.** ~0.5 d spike (2–3 agents into one model, confirm no collisions),
~1 d multi-agent assembly loop, ~1 d per-agent market/balance namespacing, ~0.5 d coupling +
objective, ~1 d LP relaxation + dual extraction, ~1 d output wiring + KPI additions, ~1 d validation.

**Risks / unknowns.**
1. **MILP→LP relaxation (the main scientific decision).** The existing models are MILPs — `_mode`
   flags are `binary=True` (`components.py` `define_mode_flag`, plus Battery/EV/Market mode vars,
   verified). **MILPs have no duals.** To get λ_t you must relax/fix the binaries and drop the
   mode mutual-exclusion constraints. Under the relaxation a battery/EV can in principle
   charge+discharge simultaneously; round-trip efficiency usually suppresses this, else document it
   as a benchmark idealization. This is defensible and standard, but must be stated in the paper.
2. **Per-agent market/balance/slack namespacing** — the main code change (plant vars are safe).
3. **Horizon alignment** across agents — one shared `timesteps` index (replicate `fbc_base.py:45–49`
   once, globally); carry end-of-window SoC between windows.
4. **KPI additions needed regardless of who produces the data:** median (not mean) retail price,
   P90–P10 equity metric, and a **carbon** factor (CO₂ intensity × import), currently absent everywhere.
5. **DC / apparent-power-at-transformer only** — consistent with the existing peak-utilization KPI and
   the D6/D8 loading signal. Voltage / full AC is explicitly out of scope.

---

## 3. Option B — Ninth agent-based design (local flexibility market, hard capacity constraint)

Extend the D7/D8 local-market clearing so the transformer limit enters clearing as a hard constraint
and its dual sets the local price — the literal thing R1 asked for, as a real ninth competitor that
slots into the design vector as `9_decentralized_..._capacity_...` (naming confirmed from
`results_paper/`).

**Feasibility against the actual clearing code — this is the crux.** The LEM clearing is **not an
optimization**. `electricity.py:__method_none` (the live clearing method; `__method_community` is
`NotImplementedError`) is a **merit-order matcher**: sort bids/offers, cumulative-sum the energy,
match where bid price ≥ offer price. It runs **per delivery timestep independently**, has **no
solver**, and the bids/offers schema carries **no bus / network / transformer information** (only
region, market, agent, energy_in/out, price_pu — verified in `strategies.py` and
`__split_bids_offers`). Consequences:

- **A dual requires an optimization; a merit-order matcher has no dual.** You cannot bolt the
  transformer constraint onto the existing matcher and read a price off it. Option B needs a **new
  optimization-based clearing routine** (per-step LP: maximize gains-from-trade s.t.
  `Σ net ≤ S_rated`, dual = local price) registered as a new clearing method.
- **The price must feed back into agents.** A flexibility market's whole value is intertemporal
  (batteries/EVs shifting load). The clearing is per-step, but the shifting happens in each agent's
  own rolling MPC. For the local price to actually change behaviour, agents must re-forecast it and
  re-bid — i.e. a **price-feedback iteration** layered on the already-expensive rolling-horizon
  RTC+MPC loop. Convergence of that loop is a genuine research risk, not just engineering.
- **You inherit the full agent-based cost profile**: per-agent RTC+MPC every step, per-timestep DB
  `deepcopy` (`setup.py:110`), and the `while not grid_ok` iteration (`setup.py:112`).

**Where the code lands.** New clearing method in `hamlet/executor/markets/electricity.py` (+ a
locational tag on bids/offers if you ever generalize past one transformer); price wired into
`hamlet/executor/utilities/forecasts/` so agents see the local price; a new config/design entry.

**Solver & size.** Per-step welfare-maximization LP (small — one timestep of bids), but solved
**inside** the executor loop for every step of every iteration, on top of every agent's MPC MILP.

**Estimated runtime.** ≈ the **4-day single-core anchor per design run**, plausibly worse if the
price-feedback iteration adds passes (each extra pass re-runs the dominant agent-solve stage, the same
multiplier that makes §14a slow). Single-core beats multi-core here because the workload is dominated
by per-step serialization / per-agent Python overhead rather than parallelizable compute, so
multiprocessing's IPC + per-worker DB overhead outweighs the gains — you'd budget a **multi-day run**,
not a one-day job. Add development time before you can even start that run.

**Effort: ≈ 3–4 person-weeks + a multi-day run**, and higher scientific risk (a genuinely new market
mechanism + convergence of the price-feedback loop + validation that it's a fair competitor).

**Risks.** New clearing routine correctness; price-feedback convergence; fairness of comparison
(a new mechanism must be tuned as carefully as the other eight or the comparison is attackable);
full 4-day+ runtime per configuration; same MILP-duality caveat if you want a clean shadow price.

---

## 4. Recommendation

**Do Option A if you do anything. Do not do Option B unless a reviewer explicitly rejects the bound.**

- Option A delivers precisely the object R1 asked for — a hard transformer constraint and the dual
  as the local flexibility price — and, under convexity, the constrained central optimum **is** the
  allocation a DLMP local flexibility market would reach. So it answers *both* reviewers (R1's
  flexibility price and R2's distribution LMP) with one solve.
- It is **~1 week of work and < 1 day of compute**, versus Option B's **~3–4 weeks + multi-day run**
  for a result that would land at essentially the same qualitative conclusion.
- Framing bonus: Option A is naturally presented as the **achievable frontier / hard-safeguard
  hybrid** the paper already recommends — i.e. a *consequence* of the finding, exactly the drafted
  written defence, now with a number attached. Option B reads as "we should have built a ninth
  competitor," which concedes more than the paper needs to.

**Is Option A alone sufficient to satisfy the reviewer?** For a reviewer who wants to *see the number*
(the price and the achievable cost/peak frontier): **yes** — it produces the flexibility price and the
best-case dispatch. The only residual is a reviewer who insists specifically on a *simulated
decentralized market process* rather than its optimum; that is the sole case that forces Option B, and
it can be pre-empted in the rebuttal by stating the convexity equivalence (constrained optimum = DLMP
market outcome) and the LP-relaxation caveat up front.

---

## 5. Go / no-go

The reframe-only defence already exists and is sound: the capacity mechanism is the hard-safeguard
hybrid the results recommend, a consequence of the finding, not a missing competitor. Against that
baseline:

- **Option B: no-go** as a fallback. Multi-week build + multi-day run + real convergence/fairness
  risk, for marginal risk-reduction over Option A. Only revisit if a reviewer explicitly demands a
  simulated market process.
- **Option A: conditional go — build-ready, hold the trigger.** The marginal risk-reduction is high
  relative to its ~1-week cost: it converts the rebuttal from "we argue the mechanism is implied" to
  "here is the flexibility price and the achievable frontier, and it confirms the argument." Recommended
  posture: **submit with the reframe-only defence now; keep Option A as a spec'd, ready-to-build
  fallback** and start it only if a reviewer insists on seeing the number. De-risk cheaply *before*
  committing the full week by running the **half-day spike** (2–3 agents' components into one shared
  model, confirm no name collisions and a clean LP solve) — that spike retires the two biggest
  unknowns (namespacing + LP relaxation) at minimal cost and makes the "1-day vs multi-day" call
  concrete.

**Bottom line for the founder:** Option A is a ~1-week job (not 1 day, but nowhere near multi-day
compute); Option B is a multi-week + multi-day-run job. Neither is needed to *submit* — the reframe
holds — but Option A is the only one worth keeping loaded as a fallback, and a half-day spike will tell
you exactly how firm the 1-week estimate is before you spend it.
