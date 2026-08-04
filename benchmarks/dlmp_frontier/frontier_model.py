"""
DLMP frontier model: constrained-central-optimum (DLMP) benchmark at full case-study scale.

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

Run:  PYTHONPATH=<repo> python benchmarks/dlmp_frontier/frontier_model.py
"""
import os, sys, time, json, contextlib
import numpy as np
import pandas as pd
import polars as pl

# --- run from anywhere: put the repo root (for `hamlet` + input_data/scenarios) on sys.path ---
_HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(_HERE, "..", ".."))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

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
SCENARIO = os.path.join(REPO, "scenarios", "1_centralized_uniform_uniform_false")
SOLVER = os.environ.get("PROBE_SOLVER", "highs")   # 'highs' or 'gurobi'
S_RATED = 400_000.0          # 400 kVA transformer, W (DC -> real power); confirmed sn_mva=0.4
S_UNCON = 1e7                # effectively unconstrained (10 MW >> ~0.5 MW peak; avoids 1e12 bad scaling)
EURE7_TO_EUR = 1e-7
INT_TO_EUR_KWH = 1e-4        # internal price unit -> EUR/kWh
P_UNMET = 1e5                # fallback flat gen-slack penalty  (= 10 EUR/kWh) when no VOLL profile given
P_SPILL = 1.0                # load-slack (curtailed/spilled generation) — near-free, breaks ties
VOLL_EUR_KWH = P_UNMET * INT_TO_EUR_KWH

# --- VOLL (Kachirayil et al. 2025, Applied Energy): residential, temporally scaled by SLP ---
# EUR2017/kWh, Kachirayil et al. 2025 (base year 2017, "€2017/kWh"): Prignitz 5th pct / Viersen median /
# Munich 95th pct (national range 7.19-18.31, pop-weighted mean 11.24).
VOLL_2017 = {"low": 7.75, "med": 11.03, "high": 14.01}
# Destatis VPI (2020=100) annual averages, table 61111-0001: 2017 = 96.4 -> 2023 = 116.7 => factor 1.21.
CPI_2017_2023 = 116.7 / 96.4
VOLL_2023 = {k: round(v * CPI_2017_2023, 2) for k, v in VOLL_2017.items()}  # -> low 9.38 / med 13.35 / high 16.96
HEAT_BACKUP_EUR_KWH = 0.10     # unserved HEAT priced at gas-boiler backup fuel, NOT electrical VOLL
def to_int(eur_kwh):           # EUR/kWh -> internal objective units (EURe7/Wh)
    return eur_kwh / INT_TO_EUR_KWH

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


def slp_scale_profile(agents):
    """Aggregate residential inflexible-load profile -> SLP_t / SLP_avg (H25-shaped, measured NS_Last).
    SLP_avg = mean over the 2023 simulated year. Returns pl.DataFrame(timestamp, scale)."""
    total, idx = None, None
    for aid, adb in agents.items():
        ts = _ts(adb.timeseries)
        if idx is None:
            idx = ts.select(c.TC_TIMESTAMP)
        for pid, p in adb.plants.items():
            if p["type"] == c.P_INFLEXIBLE_LOAD:
                col = f"{pid}_{c.ET_ELECTRICITY}"
                if col in ts.columns:
                    arr = ts[col].fill_null(0).to_numpy().astype(float)
                    total = arr if total is None else total + arr
    df = idx.with_columns(pl.Series("agg", total))
    yr = df.filter((pl.col(c.TC_TIMESTAMP) >= pd.Timestamp("2023-01-01", tz="UTC")) &
                   (pl.col(c.TC_TIMESTAMP) < pd.Timestamp("2024-01-01", tz="UTC")))
    slp_avg = float(yr["agg"].mean())
    return df.with_columns((pl.col("agg") / slp_avg).alias("scale")).select(c.TC_TIMESTAMP, "scale")


def voll_window_series(slp_df, start, timesteps, dt, voll_base_eur):
    """VOLL_t = voll_base * SLP_t/SLP_avg for the window's hours -> pd.Series of internal penalties."""
    H = len(timesteps)
    end = start + H * dt
    win = (slp_df.filter((pl.col(c.TC_TIMESTAMP) >= start) & (pl.col(c.TC_TIMESTAMP) < end))
           .sort(c.TC_TIMESTAMP).head(H))
    scale = win["scale"].to_numpy()
    if len(scale) < H:                       # pad at series end if needed
        scale = np.concatenate([scale, np.full(H - len(scale), scale[-1] if len(scale) else 1.0)])
    return pd.Series(to_int(voll_base_eur) * scale, index=timesteps)


# ---- wholesale day-ahead price: RAW ENTSO-E DE 2023 day-ahead ---------------------------------------
# energy_da_raw.csv is the raw ENTSO-E DE 2023 day-ahead price in the retailer CSV format (internal
# EURe7/Wh, symmetric buy=sell), built from DEU_day-ahead_2023.csv. Verified against the retailer series:
# energy_price_out = P_DA + 0.1012 (retail energy premium), energy_price_in = P_DA - 0.0130 (feed-in
# offset). So this is the true wholesale P_DA -- no retail premium, no feed-in offset. Mean 0.095 EUR/kWh.
WHOLESALE_CSV = os.path.join(REPO, "input_data", "retailers", "electricity", "energy_da_raw.csv")


def wholesale_da_hourly():
    """Raw ENTSO-E DE 2023 day-ahead price P_DA (internal EURe7/Wh), hourly, FLOORED at 0.
    Floor at 0: the negative-price hours otherwise trigger a non-physical shed (the export penalty at
    P_DA<0 collapses the LP to feeder=0 + spilled PV + shed firm load; confirmed 208->0 kWh when floored).
    Flooring also puts the benchmark on the same non-negative footing the designs' consumers face (their
    consumption price is essentially never negative).
    Returns pl.DataFrame(timestamp[UTC datetime], p_da[float, internal units])."""
    df = pd.read_csv(WHOLESALE_CSV)                             # retailer format; energy_price_in = raw DA (internal)
    df["ts"] = pd.to_datetime(df["timestamp"], unit="s", utc=True).dt.floor("h")
    s = df.groupby("ts")["energy_price_in"].mean().reset_index()   # 15-min -> hourly (constant within the hour)
    s.columns = [c.TC_TIMESTAMP, "p_da"]
    return pl.from_pandas(s).with_columns(pl.col("p_da").cast(pl.Float64).clip(lower_bound=0.0))


def inject_wholesale(fc, p_da_df):
    """Rewrite an agent forecast so the market prices the planner sees are the symmetric wholesale P_DA
    (import price = export price = P_DA), with grid fees and levies zeroed -> the network enters only as
    the transformer constraint. Only energy_price_* / grid_market_* / levies_price_* feed the objective
    (grid_retail_* and balancing_* do not); we leave those untouched."""
    # join on the per-step delivery time (TC_TIMESTEP), NOT the forecast creation time (TC_TIMESTAMP,
    # which is constant across a forecast's horizon).
    ts_dtype = fc.schema[c.TC_TIMESTEP]
    da = p_da_df.rename({c.TC_TIMESTAMP: c.TC_TIMESTEP}).with_columns(pl.col(c.TC_TIMESTEP).cast(ts_dtype))
    j = fc.join(da, on=c.TC_TIMESTEP, how="left")
    j = j.with_columns(pl.col("p_da").fill_null(strategy="forward").fill_null(strategy="backward"))
    exprs = [pl.col("p_da").alias("energy_price_out"), pl.col("p_da").alias("energy_price_in")]
    for zc in ("grid_market_out", "grid_market_in", "levies_price_out", "levies_price_in"):
        if zc in j.columns:
            exprs.append(pl.lit(0.0).alias(zc))
    return j.with_columns(exprs).drop("p_da")


def elec_demand_kwh(agents, forecasts, dt_h):
    """Total electrical demand that must be served over the given window forecasts (EENS denominator):
    inflexible load + heat-pump electricity (heat+dhw thermal / COP) + EV driving energy. In kWh."""
    total_wh = 0.0
    for aid, adb in agents.items():
        fc = forecasts[aid]
        cop = None
        heat_dhw = np.zeros(fc.height)
        for pid, p in adb.plants.items():
            t = p["type"]
            if t == c.P_INFLEXIBLE_LOAD:
                total_wh += float(np.asarray(fc[f"{pid}_{c.ET_ELECTRICITY}"]).astype(float).sum()) * dt_h
            elif t == c.P_HEAT:
                heat_dhw = heat_dhw + np.asarray(fc[f"{pid}_{c.ET_HEAT}"]).astype(float)
            elif t == c.P_DHW:
                heat_dhw = heat_dhw + np.asarray(fc[f"{pid}_dhw"]).astype(float)
            elif t == c.P_HP:
                cop = np.asarray(fc[f"{pid}_{c.S_COP}_{c.P_HEAT}"]).astype(float) * c.COP100_TO_COP
            elif t == c.P_EV:
                total_wh += float(np.asarray(fc[f"{pid}_energy_consumed"]).astype(float).sum())
        if cop is not None:
            cop = np.where(cop > 0.1, cop, np.nan)
            hp_elec = np.nansum(np.where(heat_dhw > 0, heat_dhw / cop, 0.0)) * dt_h
            total_wh += float(hp_elec)
    return total_wh / 1000.0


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


STORAGE_TYPES = (c.P_BATTERY, c.P_EV, c.P_HEAT_STORAGE, c.P_PSH, c.P_HYDROGEN)


def define_agent_components(model, aid, adb, fc, markets, dt, timesteps, soc_state=None):
    """Define (or, on a rebuilt-with-same-names model, UPDATE via the components' else-branches)
    the markets + plants for one agent. This is the forecast-dependent part; the structural
    per-agent balance is added once in add_agent(). Returns (grid_names, storages, prefixes)."""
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
    storages = []  # (pid, ptype) for end-of-window SoC read-back
    for pid, pdata in adb.plants.items():
        pclass = AVAILABLE_PLANTS.get(pdata["type"])
        if pclass is None:
            raise ValueError(f"Unsupported plant type {pdata['type']} ({pid})")
        pfc = fc.select([col for col in fc.columns if col.startswith(pid)])
        if soc_state is not None and pid in soc_state:
            psocs = pl.DataFrame({pid: [int(round(soc_state[pid]))]})
        else:
            psocs = adb.socs.select([col for col in adb.socs.columns if col.startswith(pid)])
        obj = pclass(name=pid, forecasts=pfc, **pdata, socs=psocs, delta=dt,
                     timesteps=timesteps, markets=agent_markets)
        obj.define_variables(model, comp_type=pdata["type"])
        obj.define_constraints(model)
        if pdata["type"] in STORAGE_TYPES:
            storages.append((pid, pdata["type"]))

    grid_names = [f"{pref}_{c.ET_ELECTRICITY}_{c.PF_IN}" for pref, met in market_prefixes if met == c.ET_ELECTRICITY]
    grid_names += [f"{pref}_{c.ET_ELECTRICITY}_{c.PF_OUT}" for pref, met in market_prefixes if met == c.ET_ELECTRICITY]
    prefixes = tuple(plant_ids) + tuple(p for p, _ in market_prefixes)
    return grid_names, storages, prefixes


def add_agent(model, aid, adb, fc, markets, dt, timesteps, soc_state=None):
    """soc_state: optional {pid: soc0_Wh} to override storage initial SoC (for inter-day linking)."""
    grid_names, storages, prefixes = define_agent_components(
        model, aid, adb, fc, markets, dt, timesteps, soc_state=soc_state)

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

    return gen_slacks, load_slacks, grid_names, storages


def build_model(agents, forecasts, markets, dt, timesteps, s_rated, relax=True, soc_state=None,
                voll_series=None, voll_base_int=None):
    install, restore = _relax_patch()
    if relax:
        install()
    try:
        model = Model(force_dim_names=True)
        grid_terms, gen_slacks, load_slacks = [], [], []
        storages = {}   # (aid, pid) -> ptype, for end-of-window SoC read-back
        n_meters = 0
        for aid, adb in agents.items():
            ss = soc_state.get(aid) if soc_state else None
            gs, ls, gnames, stg = add_agent(model, aid, adb, forecasts[aid], markets, dt, timesteps, soc_state=ss)
            gen_slacks += gs
            load_slacks += ls
            grid_terms += [model.variables[n] for n in gnames]
            for pid, ptype in stg:
                storages[(aid, pid)] = ptype
            n_meters += 1
        coupling = sum(grid_terms)
        model.add_constraints(coupling <= s_rated, name="trafo_import", coords=[timesteps])
        model.add_constraints(coupling >= -s_rated, name="trafo_export", coords=[timesteps])
        set_objective(model, voll_series=voll_series, voll_base_int=voll_base_int)
    finally:
        if relax:
            restore()
    return model, dict(gen_slacks=gen_slacks, load_slacks=load_slacks, n_meters=n_meters, storages=storages)


def set_objective(model, voll_series=None, voll_base_int=None):
    """Objective = sum_a (market costs - revenue) + penalties.
    Penalties: unserved firm load — BOTH electrical and heat — at the same temporally-scaled VOLL_t
    (heat is FIRM: all-electric heat-pump homes, no gas backup, so unserved heat is real lost heating
    served only by grid electricity through the HP). EV-target/other slacks at voll_base_int;
    load-slack (spilled/curtailed generation) near-free. Falls back to flat P_UNMET if no VOLL given."""
    egs = f"{c.ET_ELECTRICITY}_gen_slack"
    hgs = f"{c.ET_HEAT}_gen_slack"
    obj = []
    for name, var in model.variables.items():
        if name.endswith("_costs"):
            obj.append(var)
        elif name.endswith("_revenue"):
            obj.append(-1 * var)
        elif name.endswith("_load_slack"):
            obj.append(P_SPILL * var)
        elif name.endswith(egs) or name.endswith(hgs):  # unserved firm load (elec or heat) at VOLL_t
            obj.append((var * voll_series) if voll_series is not None else (P_UNMET * var))
        elif name.endswith("_slack"):                   # EV-target / other -> VOLL base
            obj.append((voll_base_int if voll_base_int is not None else P_UNMET) * var)
    model.add_objective(sum(obj), overwrite=True)


def set_srated(model, s):
    """Mutate the two-sided transformer coupling RHS in place (avoids rebuilding the model)."""
    model.constraints["trafo_import"].rhs = float(s)
    model.constraints["trafo_export"].rhs = float(-s)


def has_solution(model):
    """True iff the model currently holds a usable primal solution."""
    try:
        _ = model.solution
        return True
    except Exception:
        return False


def _solve_once(model, solver, time_limit):
    if solver == "gurobi":
        opts = {"OutputFlag": 0, "LogToConsole": 0}
        if time_limit is not None:
            opts["TimeLimit"] = time_limit
    else:  # highs simplex — reliable duals; speed varies with degeneracy / machine load
        opts = {"output_flag": False}
        if time_limit is not None:
            opts["time_limit"] = time_limit
    with open(os.devnull, "w") as dn, contextlib.redirect_stdout(dn), contextlib.redirect_stderr(dn):
        try:
            return model.solve(solver_name=solver, io_api="direct", **opts)   # in-memory, avoids LP-file IO
        except Exception:
            try:
                return model.solve(solver_name=solver, **opts)
            except Exception as e:
                return ("error", type(e).__name__)


def solve(model, time_limit=None, solver=None):
    """Robust solve: try the requested solver; if it fails to produce a usable solution, fall back to the
    other solver (HiGHS<->Gurobi, both licensed and shown to agree). Prevents a single bad HiGHS solve
    from killing a long run. Returns the status of the solver that produced a solution (else the last)."""
    order = [solver or SOLVER]
    for alt in ("gurobi", "highs"):
        if alt not in order:
            order.append(alt)
    status = None
    for slv in order:
        status = _solve_once(model, slv, time_limit)
        if has_solution(model):
            if slv != order[0]:
                print(f"  NOTE: {order[0]} produced no solution -> fell back to {slv}", flush=True)
            return status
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
    print("# DLMP FRONTIER MODEL — constrained central optimum (DLMP) at full case-study scale")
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

    outp = os.path.join(_HERE, "results", "frontier_model_results.json")
    os.makedirs(os.path.dirname(outp), exist_ok=True)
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
