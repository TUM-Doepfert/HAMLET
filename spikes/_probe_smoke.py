"""
Smoke test for the Option A probe: does ONE real case-study agent, with ALL assets
(inflexible load, heat + dhw demand, PV, heat pump, EV, battery, heat-storage, market),
compose into one shared linopy.Model with electricity AND heat balances, and solve?

This retires the heat-pump/EV/heat-storage composition risk the 3-agent spike did not test.
Reuses HAMLET's Database + Forecaster (perfect foresight) for real data, and the real
component classes for physics. No executor loop, no pandapower.

Run:  PYTHONPATH=<repo> python spikes/_probe_smoke.py
"""
import os, sys, time
import numpy as np
import pandas as pd
import polars as pl

import hamlet.constants as c
import hamlet.functions as f
from hamlet.executor.utilities.database.database import Database
from hamlet.executor.utilities.controller.fbc.mpc.linopy import components as comps
from hamlet.executor.utilities.controller.fbc.mpc.linopy.mpc_linopy import AVAILABLE_PLANTS
from linopy import Model

SCENARIO = os.path.abspath("scenarios/1_centralized_uniform_uniform_false")
SOLVER = "highs"
COLD_TARGET = pd.Timestamp("2023-02-08 00:00", tz="UTC")  # provisional cold-ish winter day

ENERGY_SUFFIX = {
    c.ET_ELECTRICITY: (f"_{c.ET_ELECTRICITY}", f"_{c.ET_ELECTRICITY}_{c.PF_IN}", f"_{c.ET_ELECTRICITY}_{c.PF_OUT}"),
    c.ET_HEAT: (f"_{c.ET_HEAT}", f"_{c.ET_HEAT}_{c.PF_IN}", f"_{c.ET_HEAT}_{c.PF_OUT}"),
}


def load_db():
    general = f.load_file(os.path.join(SCENARIO, "general", "general.json"))
    structure = general["structure"]
    db = Database(SCENARIO)
    db.setup_database(structure)
    region = list(structure.keys())[0]
    return db, region


def make_forecast(db, region, agentDB, chosen_ts):
    """Reproduce AgentBase.get_forecasts: hand the agent's forecaster a 1-timestamp task slice."""
    timetable = f.load_file(os.path.join(SCENARIO, "general", "timetable.ft"), df="polars", method="eager")
    # nearest available timestamp >= target
    tss = timetable.select(c.TC_TIMESTAMP).unique().sort(c.TC_TIMESTAMP).to_series()
    chosen = tss.filter(tss >= chosen_ts)[0]
    tt_slice = timetable.filter(pl.col(c.TC_TIMESTAMP) == chosen)
    fc = agentDB.forecaster.make_all_forecasts(tt_slice)
    return fc, chosen


def add_agent(model, aid, agentDB, forecasts, markets, dt, timesteps):
    """Instantiate every plant + one market for this agent into the shared model,
    exactly as MpcBase.create_markets/create_plants do, but with a per-agent market prefix."""
    H = len(timesteps)
    plant_ids = list(agentDB.plants.keys())

    # --- Markets (per-agent prefixed name) ---
    market_prefixes = []
    for mname, met in markets.items():
        pref = f"{aid}__{mname}"
        mk = comps.Market(name=pref, forecasts=forecasts, timesteps=timesteps, delta=dt)
        mk.define_variables(model, comp_type=met)
        mk.define_constraints(model)
        market_prefixes.append((pref, met))

    # --- Plants (real classes, unique global plant-id prefixes already) ---
    for pid, pdata in agentDB.plants.items():
        ptype = pdata["type"]
        pclass = AVAILABLE_PLANTS.get(ptype)
        if pclass is None:
            raise ValueError(f"Unsupported plant type {ptype} ({pid})")
        cols = [col for col in forecasts.columns if col.startswith(pid)]
        pfc = forecasts.select(cols)
        scols = [col for col in agentDB.socs.columns if col.startswith(pid)]
        psocs = agentDB.socs.select(scols)
        obj = pclass(name=pid, forecasts=pfc, **pdata, socs=psocs, delta=dt,
                     timesteps=timesteps, markets=markets)
        obj.define_variables(model, comp_type=ptype)
        obj.define_constraints(model)

    # --- Per-agent energy balances (electricity + heat) with penalized slacks ---
    prefixes = tuple(plant_ids) + tuple(p for p, _ in market_prefixes)
    slack_vars = []
    for et, suffixes in ENERGY_SUFFIX.items():
        terms = []
        for name, var in model.variables.items():
            if not name.startswith(prefixes):
                continue
            if name.endswith(suffixes):
                terms.append(var)
        if not terms:
            continue
        sg = model.add_variables(name=f"{aid}_{et}_gen_slack", lower=0, coords=[timesteps])
        sl = model.add_variables(name=f"{aid}_{et}_load_slack", lower=0, coords=[timesteps])
        expr = sum(terms) + sg - sl
        model.add_constraints(expr == 0, name=f"{aid}_balance_{et}", coords=[timesteps])
        slack_vars += [sg, sl]

    # grid-exchange (electricity market) var names for coupling
    grid_names = []
    for pref, met in market_prefixes:
        if met == c.ET_ELECTRICITY:
            grid_names += [f"{pref}_{c.ET_ELECTRICITY}_{c.PF_IN}", f"{pref}_{c.ET_ELECTRICITY}_{c.PF_OUT}"]
    return slack_vars, grid_names


def main():
    print("=" * 78)
    print("Option A PROBE smoke test — one real agent, ALL assets, elec+heat balance")
    print("=" * 78)
    t0 = time.time()
    db, region = load_db()
    agents = db.get_agent_data(region=region)  # {type: {id: AgentDB}}
    sfh = agents["sfh"]
    aid = sorted(sfh.keys())[0]
    agentDB = sfh[aid]
    print(f"loaded DB in {time.time()-t0:.1f}s; region={region}; sfh agents={len(sfh)}")
    print(f"probe agent {aid}: plants = {[(p['type']) for p in agentDB.plants.values()]}")

    # market map from timetable (name -> energy type), as FbcBase builds it
    timetable = f.load_file(os.path.join(SCENARIO, "general", "timetable.ft"), df="polars", method="eager")
    mnames = timetable.select(c.TC_NAME).unique().to_series().to_list()
    mtypes = timetable.select(c.TC_MARKET).unique().to_series().to_list()
    markets = {n: c.TRADED_ENERGY[t] for n, t in zip(mnames, mtypes)}
    print(f"markets: {markets}")

    fc, chosen = make_forecast(db, region, agentDB, COLD_TARGET)
    H = fc.height
    res_s = db.get_general_data()[c.K_GENERAL]["time"]["timestep"]  # resolution in seconds
    dt = pd.Timedelta(seconds=res_s)
    timesteps = pd.Index(range(H), name=f"{c.TC_TIMESTEP}s")
    print(f"forecast window start={chosen}  rows(H)={H}  dt={dt}")
    print(f"forecast columns ({len(fc.columns)}): {fc.columns}")

    model = Model(force_dim_names=True)
    slacks, grid_names = add_agent(model, aid, agentDB, fc, markets, dt, timesteps)
    nvars = len(model.variables)
    ncons = len(model.constraints)
    nbin = sum(1 for n in model.variables if n.endswith("_mode"))
    print(f"\nmodel built: {nvars} var-groups, {ncons} constraint-groups, {nbin} binary mode flags")
    print(f"grid-exchange vars for coupling: {grid_names}")

    # objective: market costs - revenue + 1e5*slacks
    obj = []
    for name, var in model.variables.items():
        if name.endswith("_costs"):
            obj.append(var)
        elif name.endswith("_revenue"):
            obj.append(-1 * var)
    obj += [1e5 * s for s in slacks]
    model.add_objective(sum(obj), overwrite=True)

    # solve MILP (no coupling yet) — pure composition/feasibility test
    import contextlib
    t1 = time.time()
    with open(os.devnull, "w") as dn, contextlib.redirect_stdout(dn):
        status = model.solve(solver_name=SOLVER)
    print(f"\nMILP solve status: {status[0]} / {status[1] if len(status)>1 else ''}  in {time.time()-t1:.2f}s")
    ok = str(status[0]) in ("ok", "warning")
    if ok:
        print(f"objective = {float(model.objective.value):,.1f}")
        # sanity: total slack (should be ~0 unconstrained)
        tot_slack = 0.0
        for name, sol in model.solution.items():
            if name.endswith("_slack"):
                tot_slack += float(np.asarray(sol.values).sum())
        print(f"total slack (unmet) across all balances = {tot_slack:,.1f}  (expect ~0 with no transformer limit)")
    print("\nRESULT:", "PASS - HP+EV+heat-storage compose and solve" if ok else "FAIL - composition broke")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
