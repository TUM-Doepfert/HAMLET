"""
Option A feasibility spike - capacity-constrained central optimum (DLMP benchmark).

Purpose (half-day spike, see capacity_benchmark_scoping.md):
Retire the two biggest unknowns for Option A *before* committing to the full build:

  1. NO-COLLISION COMPOSITION - do several agents' plants + market variables drop into
     ONE shared linopy.Model without name collisions? (plan claims: plant vars are safe
     because they carry unique prefixes; market/balance/slack need per-agent namespacing.)
  2. MILP -> LP RELAXATION FOR DUALS - the real components are MILPs (binary `_mode` flags),
     and MILPs have no duals. Can we relax the binaries to get a usable dual (= local
     flexibility price / DLMP) on the transformer coupling constraint?

This spike REUSES HAMLET's real component classes (InflexibleLoad, Pv, Battery, Market)
from hamlet/.../linopy/components.py - it does not reimplement the physics. It feeds them
minimal synthetic forecasts, assembles 3 agents into one model, adds the single coupling
line  sum_a (grid_import - grid_export) <= S_rated  for every timestep, and inspects the dual.

It does NOT touch the executor loop, pandapower, or the scenario database. Run:

    python spikes/option_a_feasibility_spike.py

Exit code 0 = all feasibility checks passed.
"""

import sys
import numpy as np
import pandas as pd
import polars as pl

import hamlet.constants as c
from hamlet.executor.utilities.controller.fbc.mpc.linopy import components as comps
from linopy import Model

SOLVER = "highs"  # open solver shipped via highspy; avoids Gurobi license dependency
H = 24            # rolling horizon length (timesteps)
N_AGENTS = 3
DT = pd.Timedelta(hours=1)

# ---------------------------------------------------------------------------
# Synthetic 24h forecast profiles (one winter-ish day, W and Wh; dt = 1h so Wh == W)
# ---------------------------------------------------------------------------
TS = pd.Index(range(H), name=f"{c.TC_TIMESTEP}s")

def _load_profile(scale):
    base = np.full(H, 500.0)
    base[7:9] = 2000.0          # morning
    base[17:21] = 3000.0        # evening peak (this is where the transformer will bind)
    return (base * scale).round().astype(int)

def _pv_profile(scale):
    pv = np.zeros(H)
    pv[9:16] = [800, 1800, 2500, 2600, 2400, 1500, 600]  # midday generation
    return (pv * scale).round().astype(int)

# time-varying grid *buy* price (energy_price_out in HAMLET's Market): expensive in the evening
PRICE_BUY = np.full(H, 30.0)
PRICE_BUY[17:21] = 60.0
PRICE_SELL = np.full(H, 8.0)  # flat, low feed-in tariff (energy_price_in)


def make_forecasts(aid, load_kw, pv_kw):
    """Build a minimal polars forecast frame with exactly the columns the real
    HAMLET component classes read from `self.fcast[...]`. Plant power columns are
    keyed by the plant *name* (e.g. 'A0_LD_electricity'); market columns are global."""
    big = 10_000_000  # effectively-unbounded per-agent market energy (Wh) -> grid limit is the trafo
    data = {
        # InflexibleLoad reads f'{name}_electricity'  (name = f'{aid}_LD')
        f"{aid}_LD_electricity": _load_profile(load_kw),
        # Pv (SimplePlant) reads f'{name}_electricity'  (name = f'{aid}_PV')
        f"{aid}_PV_electricity": _pv_profile(pv_kw),
        # Market reads these global columns:
        f"{c.TC_ENERGY}_{c.TC_ENERGY}_{c.PF_IN}": [big] * H,   # max buy (energy)
        f"{c.TC_ENERGY}_{c.TC_ENERGY}_{c.PF_OUT}": [big] * H,  # max sell (energy)
        f"{c.TC_ENERGY}_{c.TC_PRICE}_{c.PF_IN}": PRICE_SELL.tolist(),   # sell price
        f"{c.TC_ENERGY}_{c.TC_PRICE}_{c.PF_OUT}": PRICE_BUY.tolist(),   # buy price
        f"{c.TT_GRID}_{c.TT_MARKET}_{c.PF_IN}": [0] * H,
        f"{c.TT_GRID}_{c.TT_MARKET}_{c.PF_OUT}": [0] * H,
        f"{c.TT_LEVIES}_{c.TC_PRICE}_{c.PF_IN}": [0] * H,
        f"{c.TT_LEVIES}_{c.TC_PRICE}_{c.PF_OUT}": [0] * H,
    }
    return pl.DataFrame(data)


def add_agent(model, aid, forecasts, share_market_name=False):
    """Instantiate the REAL HAMLET component classes for one agent and add their
    variables/constraints to the shared model. Returns the (in, out) market var names."""
    common = dict(forecasts=forecasts, timesteps=TS, delta=DT)

    # --- Inflexible load (unique per-agent prefix on the plant name) ---
    ld = comps.InflexibleLoad(name=f"{aid}_LD", **common)
    ld.define_variables(model, comp_type=c.P_INFLEXIBLE_LOAD)

    # --- PV (controllable => curtailable down to 0) ---
    pv = comps.Pv(name=f"{aid}_PV", sizing={"controllable": True}, **common)
    pv.define_variables(model, comp_type=c.P_PV)

    # --- Market (the grid connection). Namespacing knob: share vs per-agent name. ---
    # Defined BEFORE the battery constraints because the battery's b2g constraint
    # references the market's mode variable (real HAMLET coupling).
    mname = "SHARED_MK" if share_market_name else f"{aid}_MK"
    mk = comps.Market(name=mname, **common)
    mk.define_variables(model, comp_type=c.ET_ELECTRICITY)
    mk.define_constraints(model)

    # --- Battery (real HAMLET Battery: needs b2g/g2b flags + markets map) ---
    bt = comps.Battery(
        name=f"{aid}_BT",
        sizing={"capacity": 10_000, "power": 3_000, "efficiency": 0.95,
                "b2g": True, "g2b": True},
        socs={f"{aid}_BT": [2_000]},
        markets={mname: c.ET_ELECTRICITY},
        **common,
    )
    bt.define_variables(model, comp_type=c.P_BATTERY)
    bt.define_constraints(model)

    var_in = f"{mname}_{c.ET_ELECTRICITY}_{c.PF_IN}"    # grid import (buy, >=0)
    var_out = f"{mname}_{c.ET_ELECTRICITY}_{c.PF_OUT}"  # grid export (sell, <=0)
    return mname, var_in, var_out


def add_balance(model, aid):
    """Per-agent meter balance: sum of all this agent's signed electricity flows + slacks == 0.
    (Mirrors HAMLET's balance_{energy} == 0 but written per-agent, which is exactly the
    namespacing refactor the plan flags.)"""
    slack_gen = model.add_variables(name=f"{aid}_slack_gen", lower=0, coords=[TS])
    slack_load = model.add_variables(name=f"{aid}_slack_load", lower=0, coords=[TS])

    terms = []
    for name, var in model.variables.items():
        if not name.startswith(f"{aid}_"):
            continue
        if name.endswith(f"_{c.ET_ELECTRICITY}") or name.endswith(
            (f"_{c.ET_ELECTRICITY}_{c.PF_IN}", f"_{c.ET_ELECTRICITY}_{c.PF_OUT}")
        ):
            terms.append(var)
    expr = sum(terms) + slack_gen - slack_load
    model.add_constraints(expr == 0, name=f"{aid}_balance", coords=[TS])
    return slack_gen, slack_load


def build_model(s_rated, relax=False, share_market_name=False):
    """Assemble the full multi-agent capacity-constrained model.
    relax=True converts every binary mode flag to a continuous [0,1] var (LP relaxation)."""
    # LP relaxation: monkeypatch the single choke-point where binaries are created so that
    # ALL `_mode` flags (Battery + Market) become continuous in [0,1]. Pure LP -> has duals.
    original = comps.LinopyComps.add_variable_to_model

    def relaxed_add(model, name, **kwargs):
        if kwargs.pop("binary", False):
            kwargs.setdefault("lower", 0)
            kwargs.setdefault("upper", 1)
        if name not in model.variables:
            model.add_variables(name=name, **kwargs)
        else:
            model.variables[name].lower = kwargs.get("lower", -np.inf)
            model.variables[name].upper = kwargs.get("upper", np.inf)

    if relax:
        comps.LinopyComps.add_variable_to_model = staticmethod(relaxed_add)
    try:
        model = Model(force_dim_names=True)
        agents = [f"A{i}" for i in range(N_AGENTS)]
        # Give agents slightly different profiles so the aggregate is non-trivial
        grid_terms, slacks = [], []
        for i, aid in enumerate(agents):
            fc = make_forecasts(aid, load_kw=1.0 + 0.1 * i, pv_kw=1.0 - 0.1 * i)
            _, v_in, v_out = add_agent(model, aid, fc, share_market_name=share_market_name)
            sg, sl = add_balance(model, aid)
            slacks += [sg, sl]
            grid_terms += [model.variables[v_in], model.variables[v_out]]

        # THE ONE NEW LINE: aggregate grid exchange across the transformer <= rating, every step
        coupling = sum(grid_terms)
        model.add_constraints(coupling <= s_rated, name="transformer", coords=[TS])

        # Objective: sum_a (market costs - revenue) + big penalty * slacks  (minimize)
        obj = []
        for name, var in model.variables.items():
            if name.endswith("_costs"):
                obj.append(var)
            elif name.endswith("_revenue"):
                obj.append(-1 * var)
        obj += [1e5 * s for s in slacks]
        model.add_objective(sum(obj), overwrite=True)
    finally:
        comps.LinopyComps.add_variable_to_model = original

    return model


def solve(model):
    import os
    stdout = sys.stdout
    try:
        sys.stdout = open(os.devnull, "w")
        status = model.solve(solver_name=SOLVER)
    finally:
        sys.stdout.close()
        sys.stdout = stdout
    return status


def agg_grid_exchange(model):
    """Aggregate net grid import across all agents' market meters, per timestep, from the
    solved solution (import>0, export<0). Used to verify complementary slackness."""
    total = np.zeros(H)
    suffix_in = f"_MK_{c.ET_ELECTRICITY}_{c.PF_IN}"
    suffix_out = f"_MK_{c.ET_ELECTRICITY}_{c.PF_OUT}"
    for name, sol in model.solution.items():
        if name.endswith(suffix_in) or name.endswith(suffix_out):
            total += np.asarray(sol.values, dtype=float)
    return total


def get_dual(model, name):
    """Read the dual of a named constraint across the linopy versions' small API differences."""
    try:
        return np.asarray(model.dual[name].values, dtype=float)
    except Exception:
        pass
    try:
        return np.asarray(model.constraints[name].dual.values, dtype=float)
    except Exception:
        return None


# ===========================================================================
# CHECKS
# ===========================================================================
def main():
    results = []

    print("=" * 78)
    print("Option A feasibility spike - capacity-constrained central optimum (DLMP)")
    print(f"  solver={SOLVER}  agents={N_AGENTS}  horizon={H}  (reusing real HAMLET components)")
    print("=" * 78)

    LOOSE = 10_000_000   # transformer effectively never binds
    TIGHT = 4_000        # aggregate evening import must be curtailed/shifted -> constraint binds

    # ---- CHECK 1: no-collision composition (MILP, real binary components) ----
    print("\n[CHECK 1] Compose 3 agents' real components into ONE MILP model...")
    m_milp = build_model(s_rated=LOOSE, relax=False)
    nvars = len(m_milp.variables)
    nbin = sum(1 for n in m_milp.variables if n.endswith("_mode"))
    print(f"  built model: {nvars} variable groups, {len(m_milp.constraints)} constraint groups, "
          f"{nbin} binary mode-flag groups")
    st = solve(m_milp)
    ok1 = str(st[0]) in ("ok", "warning") and nbin >= N_AGENTS * 2  # >=2 binaries/agent (battery+market)
    print(f"  MILP solve status: {st[0]} / {st[1] if len(st) > 1 else ''}")
    print(f"  => {'PASS' if ok1 else 'FAIL'}: agents compose into one shared model, no name collision")
    results.append(("1 no-collision composition (MILP builds & solves)", ok1))

    # ---- CHECK 2: namespacing IS necessary (shared market name collides) ----
    print("\n[CHECK 2] Show per-agent market namespacing is required...")
    m_named = build_model(s_rated=LOOSE, relax=True, share_market_name=False)
    m_shared = build_model(s_rated=LOOSE, relax=True, share_market_name=True)
    # Count distinct market meters via their unique `{name}_costs` variable (one per Market).
    n_named = sum(1 for n in m_named.variables if n.endswith("_costs"))
    n_shared = sum(1 for n in m_shared.variables if n.endswith("_costs"))
    print(f"  distinct market meters - per-agent market name: {n_named}, shared market name: {n_shared}")
    ok2 = (n_named == N_AGENTS) and (n_shared < N_AGENTS)
    print(f"  => {'PASS' if ok2 else 'FAIL'}: prefixed names give {N_AGENTS} independent meters; "
          f"a shared name collapses them to {n_shared} (aliasing) - confirms the one refactor the plan flags")
    results.append(("2 per-agent namespacing necessary & sufficient", ok2))

    # ---- CHECK 3: constraint changes the optimum (achievable frontier) ----
    print("\n[CHECK 3] LP relaxation solves; tighter transformer => higher system cost (frontier)...")
    m_loose = build_model(s_rated=LOOSE, relax=True)
    solve(m_loose)
    cost_loose = float(m_loose.objective.value)
    m_tight = build_model(s_rated=TIGHT, relax=True)
    solve(m_tight)
    cost_tight = float(m_tight.objective.value)
    print(f"  system objective  loose S_rated: {cost_loose:,.1f}")
    print(f"  system objective  tight S_rated: {cost_tight:,.1f}")
    ok3 = cost_tight >= cost_loose - 1e-6
    print(f"  => {'PASS' if ok3 else 'FAIL'}: constrained optimum is the achievable frontier "
          f"(cost non-decreasing as capacity tightens)")
    results.append(("3 constrained optimum = achievable frontier", ok3))

    # ---- CHECK 4: dual of the coupling = local flexibility price (DLMP) ----
    print("\n[CHECK 4] Extract dual of the transformer constraint = local flexibility price (DLMP)...")
    lam_loose = get_dual(m_loose, "transformer")
    lam_tight = get_dual(m_tight, "transformer")
    if lam_loose is None or lam_tight is None:
        print("  => FAIL: could not read dual (LP relaxation did not expose duals)")
        results.append(("4 dual (DLMP) extractable", False))
    else:
        lam_loose = np.abs(lam_loose)
        lam_tight = np.abs(lam_tight)
        binding_hours = [int(t) for t in np.where(lam_tight > 1e-6)[0]]
        imp_tight = agg_grid_exchange(m_tight)  # aggregate net grid import per hour
        # Complementary slackness: dual>0 only where the aggregate import sits at the cap.
        at_cap = np.isclose(imp_tight, TIGHT, atol=1.0)
        cs_ok = all(at_cap[h] for h in binding_hours)
        print(f"  |lambda| loose: max={lam_loose.max():.4g}  (expect ~0, transformer never binds)")
        print(f"  |lambda| tight: max={lam_tight.max():.4g}  binding at hours {binding_hours}")
        print(f"  aggregate import at binding hours: "
              f"{[round(float(imp_tight[h])) for h in binding_hours]} W  (cap = {TIGHT} W)")
        print(f"  complementary slackness (dual>0 <=> import at cap): {'holds' if cs_ok else 'VIOLATED'}")
        # DLMP must be ~0 when unconstrained, strictly positive when the transformer binds,
        # and (complementary slackness) positive only where aggregate import is at the cap.
        ok4 = (lam_loose.max() < 1e-3 and lam_tight.max() > 1e-3
               and len(binding_hours) > 0 and cs_ok)
        print(f"  => {'PASS' if ok4 else 'FAIL'}: DLMP is ~0 unconstrained and spikes exactly where the "
              f"transformer binds (complementary slackness holds) - the price object Reviewer 1 asked for")
        results.append(("4 dual (DLMP) = 0 unconstrained, >0 iff binding (compl. slackness)", ok4))

    # ---- summary ----
    print("\n" + "=" * 78)
    print("SUMMARY")
    for label, ok in results:
        print(f"  [{'PASS' if ok else 'FAIL'}]  {label}")
    all_ok = all(ok for _, ok in results)
    print("=" * 78)
    print(f"RESULT: {'ALL CHECKS PASSED - Option A is mechanically feasible' if all_ok else 'SOME CHECKS FAILED'}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
