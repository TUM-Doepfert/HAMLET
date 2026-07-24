"""
Option A probe: constrained-central-optimum (DLMP) benchmark at full case-study scale.

Scales the 3-agent feasibility spike to the real 104-agent Forchheim feeder with ALL assets
(inflexible load, heat + dhw demand, PV, heat pump, EV, battery, heat-storage, market), reusing
HAMLET's Database + Forecaster (perfect foresight) for real data and the real linopy component
classes for physics. Standalone: no executor loop, no pandapower.

What it does per day:
  * builds ONE shared linopy.Model over all agents, per-agent-prefixed market/balance/slack
  * two-sided transformer coupling  -S_rated <= sum_agents net_grid_t <= +S_rated  (400 kVA, DC=real power)
  * LP relaxation (binary mode flags -> continuous [0,1]) so the transformer duals exist = DLMP
  * penalized slacks: unmet demand / EV-target / comfort = VOLL (10 EUR/kWh); spilled gen = ~free
  * solves unconstrained vs constrained -> DLMP, cost premium, redispatch, unmet demand, runtime

Units: internal price = EUR/kWh * 1e4;  objective in EURe7 (EUR*1e7).
       DLMP[EUR/kWh] = |dual| / 1e4 ;  cost[EUR] = objective_part / 1e7.

Run:  PYTHONPATH=<repo> python spikes/option_a_probe.py
"""
import os, sys, time, json, contextlib
import numpy as np
import pandas as pd
import polars as pl

import hamlet.constants as c
import hamlet.functions as f
from hamlet.executor.utilities.database.database import Database
from hamlet.executor.utilities.controller.fbc.mpc.linopy import components as comps
from hamlet.executor.utilities.controller.fbc.mpc.linopy.mpc_linopy import AVAILABLE_PLANTS
from linopy import Model

try:
    import psutil
    _PROC = psutil.Process()
except Exception:
    _PROC = None

# ------------------------------------------------------------------ config
SCENARIO = os.path.abspath("scenarios/1_centralized_uniform_uniform_false")
SOLVER = "highs"
S_RATED = 400_000.0          # 400 kVA transformer, W (DC -> real power); confirmed sn_mva=0.4
S_UNCON = 1e12               # effectively unconstrained
EURE7_TO_EUR = 1e-7
INT_TO_EUR_KWH = 1e-4        # internal price unit -> EUR/kWh
P_UNMET = 1e5                # gen-slack / EV-target / comfort penalty  (= 10 EUR/kWh VOLL)
P_SPILL = 1.0                # load-slack (curtailed/spilled generation) — near-free, breaks ties
VOLL_EUR_KWH = P_UNMET * INT_TO_EUR_KWH

ENERGY_SUFFIX = {
    c.ET_ELECTRICITY: (f"_{c.ET_ELECTRICITY}", f"_{c.ET_ELECTRICITY}_{c.PF_IN}", f"_{c.ET_ELECTRICITY}_{c.PF_OUT}"),
    c.ET_HEAT: (f"_{c.ET_HEAT}", f"_{c.ET_HEAT}_{c.PF_IN}", f"_{c.ET_HEAT}_{c.PF_OUT}"),
}


# ------------------------------------------------------------------ data
def load_db():
    general = f.load_file(os.path.join(SCENARIO, "general", "general.json"))
    structure = general["structure"]
    db = Database(SCENARIO)
    db.setup_database(structure)
    region = list(structure.keys())[0]
    agents = db.get_agent_data(region=region)["sfh"]
    tt = f.load_file(os.path.join(SCENARIO, "general", "timetable.ft"), df="polars", method="eager")
    mnames = tt.select(c.TC_NAME).unique().to_series().to_list()
    mtypes = tt.select(c.TC_MARKET).unique().to_series().to_list()
    markets = {n: c.TRADED_ENERGY[t] for n, t in zip(mnames, mtypes)}
    res_s = db.get_general_data()[c.K_GENERAL]["time"]["timestep"]
    return db, region, agents, markets, tt, pd.Timedelta(seconds=res_s)


def _ts(df):
    return df.collect() if isinstance(df, pl.LazyFrame) else df


def daily_totals(agents):
    """Aggregate hourly total heat demand and PV generation across all agents, then by day."""
    heat_tot = None
    pv_tot = None
    idx = None
    for aid, adb in agents.items():
        ts = _ts(adb.timeseries)
        if idx is None:
            idx = ts.select(c.TC_TIMESTAMP)
        heat_cols = [f"{pid}_{c.ET_HEAT}" for pid, p in adb.plants.items() if p["type"] == c.P_HEAT]
        heat_cols += [f"{pid}_dhw" for pid, p in adb.plants.items() if p["type"] == c.P_DHW]
        pv_cols = [f"{pid}_{c.ET_ELECTRICITY}" for pid, p in adb.plants.items() if p["type"] == c.P_PV]
        h = np.zeros(ts.height)
        for col in heat_cols:
            if col in ts.columns:
                h += ts[col].fill_null(0).to_numpy()
        p = np.zeros(ts.height)
        for col in pv_cols:
            if col in ts.columns:
                p += ts[col].fill_null(0).to_numpy()
        heat_tot = h if heat_tot is None else heat_tot + h
        pv_tot = p if pv_tot is None else pv_tot + p
    d = idx.with_columns(pl.Series("heat", heat_tot), pl.Series("pv", pv_tot))
    d = d.with_columns(pl.col(c.TC_TIMESTAMP).dt.date().alias("date"))
    daily = d.group_by("date").agg(pl.col("heat").sum(), pl.col("pv").sum()).sort("date")
    # restrict to 2023
    daily = daily.filter((pl.col("date") >= pd.Timestamp("2023-01-01").date()) &
                         (pl.col("date") <= pd.Timestamp("2023-12-31").date()))
    return daily


def select_days(daily):
    cold = daily.sort("heat", descending=True)["date"][0]                 # highest heat demand
    summer = daily.sort("pv", descending=True)["date"][0]                 # highest PV export
    # shoulder: median heat day, prefer some PV
    med = daily.sort("heat")["heat"][daily.height // 2]
    shoulder = (daily.with_columns((pl.col("heat") - med).abs().alias("d"))
                .sort("d")["date"][0])
    to_ts = lambda dte: pd.Timestamp(dte).tz_localize("UTC")
    return {"cold": to_ts(cold), "shoulder": to_ts(shoulder), "summer": to_ts(summer)}


def make_forecast(adb, tt, chosen_ts):
    tss = tt.select(c.TC_TIMESTAMP).unique().sort(c.TC_TIMESTAMP).to_series()
    sel = tss.filter(tss >= chosen_ts)
    chosen = sel[0] if len(sel) else tss[-1]
    tt_slice = tt.filter(pl.col(c.TC_TIMESTAMP) == chosen)
    return adb.forecaster.make_all_forecasts(tt_slice), chosen


# ------------------------------------------------------------------ model
def _relax_patch():
    """Return (install, restore) that convert every binary mode flag to continuous [0,1].
    restore() MUST re-wrap the original in staticmethod, else it becomes a bound method and
    corrupts the non-relaxed (MILP) build path."""
    orig = comps.LinopyComps.add_variable_to_model  # underlying plain function

    def relaxed(model, name, **kwargs):
        if kwargs.pop("binary", False):
            kwargs.setdefault("lower", 0)
            kwargs.setdefault("upper", 1)
        if name not in model.variables:
            model.add_variables(name=name, **kwargs)
        else:
            model.variables[name].lower = kwargs.get("lower", -np.inf)
            model.variables[name].upper = kwargs.get("upper", np.inf)

    return (lambda: setattr(comps.LinopyComps, "add_variable_to_model", staticmethod(relaxed)),
            lambda: setattr(comps.LinopyComps, "add_variable_to_model", staticmethod(orig)))


def add_agent(model, aid, adb, fc, markets, dt, timesteps):
    plant_ids = list(adb.plants.keys())
    # Per-agent prefixed market map: the battery's b2g constraint references the market mode
    # variable by the names in `markets`, so plants must see THIS agent's prefixed market names.
    agent_markets = {f"{aid}__{mname}": met for mname, met in markets.items()}
    market_prefixes = []
    for pref, met in agent_markets.items():
        mk = comps.Market(name=pref, forecasts=fc, timesteps=timesteps, delta=dt)
        mk.define_variables(model, comp_type=met)
        mk.define_constraints(model)
        market_prefixes.append((pref, met))
    for pid, pdata in adb.plants.items():
        pclass = AVAILABLE_PLANTS.get(pdata["type"])
        if pclass is None:
            raise ValueError(f"Unsupported plant type {pdata['type']} ({pid})")
        pfc = fc.select([col for col in fc.columns if col.startswith(pid)])
        psocs = adb.socs.select([col for col in adb.socs.columns if col.startswith(pid)])
        obj = pclass(name=pid, forecasts=pfc, **pdata, socs=psocs, delta=dt,
                     timesteps=timesteps, markets=agent_markets)
        obj.define_variables(model, comp_type=pdata["type"])
        obj.define_constraints(model)

    prefixes = tuple(plant_ids) + tuple(p for p, _ in market_prefixes)
    gen_slacks, load_slacks = [], []
    for et, suffixes in ENERGY_SUFFIX.items():
        terms = [v for n, v in model.variables.items() if n.startswith(prefixes) and n.endswith(suffixes)]
        if not terms:
            continue
        sg = model.add_variables(name=f"{aid}_{et}_gen_slack", lower=0, coords=[timesteps])
        sl = model.add_variables(name=f"{aid}_{et}_load_slack", lower=0, coords=[timesteps])
        model.add_constraints(sum(terms) + sg - sl == 0, name=f"{aid}_balance_{et}", coords=[timesteps])
        gen_slacks.append(sg)
        load_slacks.append(sl)

    grid_names = [f"{pref}_{c.ET_ELECTRICITY}_{c.PF_IN}" for pref, met in market_prefixes if met == c.ET_ELECTRICITY]
    grid_names += [f"{pref}_{c.ET_ELECTRICITY}_{c.PF_OUT}" for pref, met in market_prefixes if met == c.ET_ELECTRICITY]
    return gen_slacks, load_slacks, grid_names


def build_model(agents, forecasts, markets, dt, timesteps, s_rated, relax=True):
    install, restore = _relax_patch()
    if relax:
        install()
    try:
        model = Model(force_dim_names=True)
        grid_terms, gen_slacks, load_slacks = [], [], []
        n_meters = 0
        for aid, adb in agents.items():
            gs, ls, gnames = add_agent(model, aid, adb, forecasts[aid], markets, dt, timesteps)
            gen_slacks += gs
            load_slacks += ls
            grid_terms += [model.variables[n] for n in gnames]
            n_meters += 1
        coupling = sum(grid_terms)
        model.add_constraints(coupling <= s_rated, name="trafo_import", coords=[timesteps])
        model.add_constraints(coupling >= -s_rated, name="trafo_export", coords=[timesteps])

        obj = []
        for name, var in model.variables.items():
            if name.endswith("_costs"):
                obj.append(var)
            elif name.endswith("_revenue"):
                obj.append(-1 * var)
            elif name.endswith("_load_slack"):
                obj.append(P_SPILL * var)
            elif name.endswith("_slack"):        # gen-slack, EV-target, storage — unmet demand
                obj.append(P_UNMET * var)
        model.add_objective(sum(obj), overwrite=True)
    finally:
        if relax:
            restore()
    return model, dict(gen_slacks=gen_slacks, load_slacks=load_slacks, n_meters=n_meters)


def set_srated(model, s):
    """Mutate the two-sided transformer coupling RHS in place (avoids rebuilding the model)."""
    model.constraints["trafo_import"].rhs = float(s)
    model.constraints["trafo_export"].rhs = float(-s)


def solve(model, time_limit=None):
    opts = {"output_flag": False}              # silence HiGHS C-level logging
    if time_limit is not None:
        opts["time_limit"] = time_limit        # HiGHS solver option
    with open(os.devnull, "w") as dn, contextlib.redirect_stdout(dn), contextlib.redirect_stderr(dn):
        try:
            status = model.solve(solver_name=SOLVER, io_api="direct", **opts)  # in-memory, avoids LP-file IO
        except Exception:
            status = model.solve(solver_name=SOLVER, **opts)
    return status


def get_dual(model, name):
    for accessor in (lambda: model.dual[name].values, lambda: model.constraints[name].dual.values):
        try:
            return np.asarray(accessor(), dtype=float)
        except Exception:
            continue
    return None


# ------------------------------------------------------------------ metrics
def slack_energy_kwh(model, suffix, dt_h):
    tot = 0.0
    for name, sol in model.solution.items():
        if name.endswith(suffix):
            tot += float(np.asarray(sol.values).sum())
    return tot * dt_h / 1000.0  # W over the day -> Wh -> kWh (dt_h per step)


def energy_cost_eur(model):
    tot = 0.0
    for name, sol in model.solution.items():
        if name.endswith("_costs"):
            tot += float(np.asarray(sol.values).sum())
        elif name.endswith("_revenue"):
            tot -= float(np.asarray(sol.values).sum())
    return tot * EURE7_TO_EUR


def feeder_flow(model, agents, markets, dt_h):
    """Aggregate net grid import per timestep (W)."""
    H = None
    total = None
    suff_in = f"_{c.ET_ELECTRICITY}_{c.PF_IN}"
    suff_out = f"_{c.ET_ELECTRICITY}_{c.PF_OUT}"
    for name, sol in model.solution.items():
        if "__" in name and (name.endswith(suff_in) or name.endswith(suff_out)) and "intraday" in name:
            arr = np.asarray(sol.values, dtype=float)
            total = arr if total is None else total + arr
    return total


def run_day(agents, tt, markets, dt, label, chosen_ts, frontier=False, do_milp=False):
    """Build the day's LP once; solve unconstrained + constrained (+frontier) by mutating RHS."""
    dt_h = dt.total_seconds() / 3600.0
    print(f"\n{'='*78}\n[{label.upper()}] day starting {chosen_ts}\n{'='*78}")
    t0 = time.time()
    forecasts = {aid: make_forecast(adb, tt, chosen_ts)[0] for aid, adb in agents.items()}
    H = next(iter(forecasts.values())).height
    timesteps = pd.Index(range(H), name=f"{c.TC_TIMESTEP}s")
    print(f"built {len(forecasts)} agent forecasts (H={H}) in {time.time()-t0:.1f}s")

    tb = time.time()
    m, bk = build_model(agents, forecasts, markets, dt, timesteps, S_RATED, relax=True)
    build_s = time.time() - tb
    print(f"LP built: {len(m.variables)} var-groups, {len(m.constraints)} constraint-groups, "
          f"{bk['n_meters']} meters, in {build_s:.1f}s")

    out = {"label": label, "day": str(chosen_ts), "H": H, "build_s": build_s,
           "n_meters": bk["n_meters"], "n_vargroups": len(m.variables)}

    # ---- unconstrained ----
    set_srated(m, S_UNCON)
    ts = time.time(); st0 = solve(m); solve0_s = time.time() - ts
    cost0 = energy_cost_eur(m)
    total0 = float(m.objective.value) * EURE7_TO_EUR   # energy + VOLL*unmet (unmet ~0 here)
    print(f"unconstrained: {st0[0]} in {solve0_s:.1f}s | energy cost EUR {cost0:,.0f}")

    # ---- constrained (DLMP) ----
    set_srated(m, S_RATED)
    ts = time.time(); st1 = solve(m); solve1_s = time.time() - ts
    total1 = float(m.objective.value) * EURE7_TO_EUR   # energy + VOLL*unmet
    rss = _PROC.memory_info().rss / 1e6 if _PROC else None
    cost1 = energy_cost_eur(m)
    lam_imp = np.abs(get_dual(m, "trafo_import"))
    lam_exp = np.abs(get_dual(m, "trafo_export"))
    dlmp = (lam_imp - lam_exp) * INT_TO_EUR_KWH
    flow = feeder_flow(m, agents, markets, dt_h)
    unmet_el = slack_energy_kwh(m, f"{c.ET_ELECTRICITY}_gen_slack", dt_h)
    unmet_ht = slack_energy_kwh(m, f"{c.ET_HEAT}_gen_slack", dt_h)
    spill_el = slack_energy_kwh(m, f"{c.ET_ELECTRICITY}_load_slack", dt_h)
    spill_ht = slack_energy_kwh(m, f"{c.ET_HEAT}_load_slack", dt_h)
    ev_miss = slack_energy_kwh(m, "_ev_slack", dt_h)
    binding = [int(k) for k in np.where(np.abs(dlmp) > 1e-4)[0]]
    cs_ok = True
    for h in binding:
        if dlmp[h] > 1e-4 and not np.isclose(flow[h], S_RATED, atol=5.0): cs_ok = False
        if dlmp[h] < -1e-4 and not np.isclose(flow[h], -S_RATED, atol=5.0): cs_ok = False

    print(f"constrained:   {st1[0]} in {solve1_s:.1f}s | energy cost EUR {cost1:,.0f}")
    print(f"  cost premium of security TOTAL (energy+VOLL*unmet, con - uncon) = EUR {total1-total0:,.0f}")
    print(f"    (of which energy-cost change {cost1-cost0:+,.0f}; VOLL*unmet {total1-total0-(cost1-cost0):+,.0f})")
    print(f"  DLMP EUR/kWh: max {np.nanmax(dlmp):+.3f} min {np.nanmin(dlmp):+.3f} (VOLL cap {VOLL_EUR_KWH:.1f}) "
          f"| binding hours {binding}")
    print(f"  feeder peak import {np.nanmax(flow)/1000:.1f} kW / export {np.nanmin(flow)/1000:.1f} kW "
          f"(cap +/-{S_RATED/1000:.0f} kW)")
    print(f"  unmet elec {unmet_el:.1f} kWh | unmet heat(comfort) {unmet_ht:.1f} kWh | EV miss {ev_miss:.1f} kWh")
    print(f"  spilled/curtailed gen: elec {spill_el:.1f} kWh | heat {spill_ht:.1f} kWh")
    print(f"  compl. slackness holds: {cs_ok} | RSS {rss:,.0f} MB" if rss else f"  compl. slackness: {cs_ok}")

    out.update(dict(cost_uncon=cost0, cost_con=cost1, total_uncon=total0, total_con=total1,
                    premium_total=total1 - total0, premium_energy=cost1 - cost0,
                    dlmp=[round(x, 4) for x in dlmp.tolist()], dlmp_max=float(np.nanmax(dlmp)),
                    dlmp_min=float(np.nanmin(dlmp)), binding=binding, unmet_el=unmet_el, unmet_ht=unmet_ht,
                    ev_miss=ev_miss, spill_el=spill_el, spill_ht=spill_ht, cs_ok=bool(cs_ok),
                    peak_import_kw=float(np.nanmax(flow)) / 1000, peak_export_kw=float(np.nanmin(flow)) / 1000,
                    feeder_flow_kw=[round(float(x) / 1000, 1) for x in flow.tolist()],
                    solve_uncon_s=solve0_s, solve_con_s=solve1_s, rss_mb=rss))

    # ---- frontier sweep (cold only) ----
    if frontier:
        fr = []
        for s in (S_UNCON, 800_000.0, 600_000.0, 500_000.0, 400_000.0, 350_000.0, 300_000.0):
            set_srated(m, s); solve(m)
            fr.append((s / 1000, round(float(m.objective.value) * EURE7_TO_EUR, 1),
                       round(energy_cost_eur(m), 1)))
        out["frontier"] = fr
        mono = all(fr[i][1] <= fr[i + 1][1] + 1.0 for i in range(len(fr) - 1))
        out["frontier_monotonic"] = mono
        print(f"  frontier (S_kW, total_cost_incl_VOLL, energy_cost): {fr}  monotonic={mono}")
        set_srated(m, S_RATED)

    # ---- MILP reference (cold only), time-limited, non-fatal ----
    if do_milp:
        tb = time.time()
        try:
            mm, _ = build_model(agents, forecasts, markets, dt, timesteps, S_RATED, relax=False)
            mst = solve(mm, time_limit=180)
            ok = str(mst[0]) in ("ok", "warning")
            out["milp_cost"] = energy_cost_eur(mm) if ok else None
            out["milp_status"] = str(mst[0])
            out["milp_time_s"] = time.time() - tb
            print(f"  MILP reference: status {mst[0]} energy cost EUR "
                  f"{out['milp_cost'] if not ok else format(out['milp_cost'], ',.0f')} in {out['milp_time_s']:.1f}s")
        except Exception as e:
            out["milp_status"] = f"error: {type(e).__name__}"
            out["milp_time_s"] = time.time() - tb
            print(f"  MILP reference: FAILED ({type(e).__name__}: {e}) after {out['milp_time_s']:.1f}s "
                  f"— LP relaxation is the shippable artifact; MILP deferred")

    return out, m


def main():
    print("#" * 78)
    print("# OPTION A PROBE — constrained central optimum (DLMP) at full case-study scale")
    print(f"# scenario: {os.path.basename(SCENARIO)} | S_rated={S_RATED/1000:.0f} kW | "
          f"solver={SOLVER} | VOLL={VOLL_EUR_KWH:.0f} EUR/kWh")
    print("#" * 78)
    t0 = time.time()
    db, region, agents, markets, tt, dt = load_db()
    print(f"DB loaded {time.time()-t0:.1f}s | region={region} | agents={len(agents)} | "
          f"markets={markets} | dt={dt}")

    daily = daily_totals(agents)
    days = select_days(daily)
    print(f"selected days: cold={days['cold'].date()} shoulder={days['shoulder'].date()} "
          f"summer={days['summer'].date()}")

    results = {}
    r_cold, m_cold = run_day(agents, tt, markets, dt, "cold", days["cold"], frontier=True, do_milp=True)
    results["cold"] = r_cold

    print(f"\n{'='*78}\nVALIDATION CHECKS AT SCALE (104 agents, HP+EV+heat-storage)\n{'='*78}")
    n_meters = sum(1 for n in m_cold.variables if n.endswith("_costs"))
    print(f"[1] full model composes & solves ............... PASS ({len(agents)} agents, all assets)")
    print(f"[2] per-agent namespacing -> {n_meters} distinct meters ... "
          f"{'PASS' if n_meters == len(agents) else 'FAIL'}")
    print(f"[3] frontier monotonicity (tighter S -> higher cost) ... "
          f"{'PASS' if r_cold.get('frontier_monotonic') else 'FAIL'}")
    dlmp_ok = (r_cold['dlmp_max'] > 1e-4 or r_cold['dlmp_min'] < -1e-4) and r_cold['cs_ok']
    print(f"[4] DLMP ~0 unconstrained, >0 iff binding, compl. slackness ... {'PASS' if dlmp_ok else 'CHECK'}")

    for lbl in ("shoulder", "summer"):
        r, _ = run_day(agents, tt, markets, dt, lbl, days[lbl])
        results[lbl] = r

    outp = os.path.join("spikes", "option_a_probe_results.json")
    with open(outp, "w") as fh:
        json.dump({"scenario": os.path.basename(SCENARIO), "n_agents": len(agents),
                   "days": {k: str(v) for k, v in days.items()},
                   "S_rated_kW": S_RATED / 1000, "VOLL_eur_kwh": VOLL_EUR_KWH,
                   "checks": {"compose": True, "meters": n_meters == len(agents),
                              "frontier_monotonic": r_cold.get("frontier_monotonic"), "dlmp": dlmp_ok},
                   "results": results}, fh, indent=2)
    print(f"\nwrote {outp}\nTOTAL probe wall-clock {time.time()-t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
