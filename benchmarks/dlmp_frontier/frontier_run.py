"""
DLMP frontier production run — paper-ready capacity-constrained (DLMP) benchmark.

Firm heat at VOLL (all-electric homes, no gas backup). Temporally-scaled residential VOLL
(Kachirayil et al. 2025): VOLL_t = VOLL_med * SLP_t/SLP_avg, SLP = aggregate residential load.
SoC-linked daily 24 h windows (matches the designs' MPC horizon; carries battery/EV/heat-store
state across days). Two-sided 400 kW transformer coupling; LP relaxation -> dual = DLMP.

MODE=weeks : 3 representative weeks (winter/shoulder/summer, key day mid-week). Winter week runs in
             UPDATE-coefficient mode, the others in REBUILD mode, to settle which is faster.
MODE=year  : 365 consecutive SoC-linked days over the exact simulated period (rebuild mode).

Outputs (results/run_<mode>/): summary.csv (per day), series.jsonl (per-day DLMP + feeder flow),
results.json (EENS, LOLE, cost premium, redispatch, DLMP stats, denominator).

Run:  PYTHONPATH=<repo> MODE=weeks python benchmarks/dlmp_frontier/frontier_run.py
"""
import os, sys, json, time, csv
import numpy as np
import pandas as pd
import polars as pl

# --- run from anywhere: repo root (for `hamlet`) + this dir (for frontier_model) on sys.path ---
_HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(_HERE, "..", ".."))
for _p in (REPO, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import hamlet.constants as c
import frontier_model as P

MODE = os.environ.get("MODE", "weeks")
SOLVER = os.environ.get("PROBE_SOLVER", "highs")
HORIZON_DAYS = int(os.environ.get("HORIZON_DAYS", "2"))   # receding horizon: solve N days, commit 1
VOLL_YEAR = os.environ.get("VOLL_YEAR", "2023")          # report basis (also compute 2017)
VOLL_LEVEL = os.environ.get("VOLL_LEVEL", "med")
UNMET_H_KWH = 1.0                                         # per-hour feeder unserved threshold for LOLE
MAX_DAYS = int(os.environ.get("MAX_DAYS", "0"))          # 0 = no limit; >0 caps committed days (resume test)
OUTDIR = os.path.join(_HERE, "results", f"run_{MODE}")
os.makedirs(OUTDIR, exist_ok=True)

VOLL_BASE = (P.VOLL_2023 if VOLL_YEAR == "2023" else P.VOLL_2017)[VOLL_LEVEL]


def initial_soc(agents):
    st = {}
    for aid, adb in agents.items():
        st[aid] = {}
        for pid, p in adb.plants.items():
            if p["type"] in P.STORAGE_TYPES:
                s = p.get("sizing", {})
                st[aid][pid] = float(s.get("soc", 0.5)) * float(s.get("capacity", 0.0))
    return st


def read_end_soc(model, storages, idx=-1):
    """SoC at timestep `idx` (default last). For receding horizon, idx = commit-1 (end of committed
    day), so storage carried to the next day reflects only the committed period."""
    out = {}
    for (aid, pid), ptype in storages.items():
        try:
            out.setdefault(aid, {})[pid] = float(np.asarray(model.solution[f"{pid}_{ptype}_soc"].values)[idx])
        except Exception:
            pass
    return out


def unmet_per_hour(model, suffix):
    tot = None
    for name, sol in model.solution.items():
        if name.endswith(suffix):
            arr = np.asarray(sol.values, dtype=float)
            tot = arr if tot is None else tot + arr
    return tot


def make_forecast_window(adb, tt, start, n_days):
    """Perfect-foresight forecast over an n_days window (receding horizon), built by concatenating
    n_days successive 24 h forecaster calls. Lookahead days past the end of the data (e.g. the
    year-end Dec-31 window) are dropped, so the last committed day just uses a shorter window."""
    key = f"{c.TC_ENERGY}_{c.TC_ENERGY}_{c.PF_IN}"
    parts = []
    for d in range(n_days):
        fc = P.make_forecast(adb, tt, start + pd.Timedelta(days=d))[0]
        if d == 0 or (key in fc.columns and fc[key].null_count() == 0):
            parts.append(fc)
        else:
            break
    return pl.concat(parts, how="vertical") if len(parts) > 1 else parts[0]


def update_model(model, agents, markets, forecasts, dt, ts, soc_state, voll_series, voll_base_int):
    install, restore = P._relax_patch()
    install()
    try:
        for aid, adb in agents.items():
            P.define_agent_components(model, aid, adb, forecasts[aid], markets, dt, ts,
                                      soc_state=soc_state.get(aid))
    finally:
        restore()
    P.set_objective(model, voll_series=voll_series, voll_base_int=voll_base_int)


def extract_solution(model, H):
    """Single pass over model.solution -> per-timestep arrays (length H). Slacks in W; net_cost in
    EURe7 per timestep; feeder in W. Caller slices to the committed horizon."""
    egs = f"{c.ET_ELECTRICITY}_gen_slack"; hgs = f"{c.ET_HEAT}_gen_slack"
    els = f"{c.ET_ELECTRICITY}_load_slack"
    mkt_in = f"_{c.ET_ELECTRICITY}_{c.PF_IN}"; mkt_out = f"_{c.ET_ELECTRICITY}_{c.PF_OUT}"
    net_cost = np.zeros(H); feeder = np.zeros(H)
    ue = np.zeros(H); uh = np.zeros(H); ev = np.zeros(H); spill = np.zeros(H)
    for name, sol in model.solution.items():
        arr = np.asarray(sol.values, dtype=float)
        if name.endswith("_costs"):
            net_cost += arr
        elif name.endswith("_revenue"):
            net_cost -= arr
        elif name.endswith(egs):
            ue += arr
        elif name.endswith(hgs):
            uh += arr
        elif name.endswith(els):
            spill += arr
        elif name.endswith("_ev_slack"):
            ev += arr
        elif "intraday" in name and (name.endswith(mkt_in) or name.endswith(mkt_out)):
            feeder += arr
    return dict(net_cost=net_cost, feeder=feeder, ue=ue, uh=uh, ev=ev, spill=spill)


def solve_day(model, agents, markets, dt_h, storages, voll_series, H, commit, voll_base_eur, p_da_eur=None):
    """Receding horizon: solve the H-step window, but record metrics/costs for the first `commit`
    steps only (the committed day). SoC carried from step commit-1. Total cost = committed energy
    cost + VOLL_t * committed unserved (so it matches the DLMP the constraint's dual reports).
    p_da_eur: committed-window wholesale price (EUR/kWh) so the FULL DLMP lambda = P_DA + mu is
    reported alongside the congestion-only component mu (the transformer dual)."""
    voll_eur = voll_series.to_numpy()[:commit] * P.INT_TO_EUR_KWH       # VOLL_t EUR/kWh, committed hours
    p_da = (np.asarray(p_da_eur, dtype=float)[:commit] if p_da_eur is not None else np.zeros(commit))
    conv = dt_h / 1000.0                                                # W -> kWh per step

    def committed(ex):
        return dict(energy=float(ex["net_cost"][:commit].sum()) * P.EURE7_TO_EUR,
                    ue=ex["ue"][:commit] * conv, uh=ex["uh"][:commit] * conv,
                    ev=float(ex["ev"][:commit].sum()) * conv, spill=float(ex["spill"][:commit].sum()) * conv,
                    feeder=ex["feeder"][:commit])

    P.set_srated(model, P.S_RATED)
    P.solve(model, solver=SOLVER)
    di, de = P.get_dual(model, "trafo_import"), P.get_dual(model, "trafo_export")
    if di is None or de is None:                      # defensive: never crash on a missing dual
        lam = np.zeros(commit); print("  WARN: transformer dual unavailable -> DLMP=0", flush=True)
    else:
        lam = ((np.abs(di) - np.abs(de)) * P.INT_TO_EUR_KWH)[:commit]
    cm = committed(extract_solution(model, H))
    energy_con = cm["energy"]; flow = cm["feeder"]
    ue_h = cm["ue"]; unmet_el = float(ue_h.sum())
    unmet_ht = float(cm["uh"].sum()); ev_miss = cm["ev"]; spill_el = cm["spill"]
    voll_cost = float((voll_eur * ue_h).sum() + (voll_eur * cm["uh"]).sum() + voll_base_eur * ev_miss)
    total_con = energy_con + voll_cost
    end_soc = read_end_soc(model, storages, idx=commit - 1)
    lam_full = lam + p_da                              # full DLMP lambda = P_DA + mu (congestion)
    binding = int(np.sum(np.abs(lam) > 1e-4))
    lole_h = int(np.sum(ue_h > UNMET_H_KWH))
    shed_mask = ue_h > UNMET_H_KWH
    cong_mask = (np.abs(lam) > 1e-4) & (~shed_mask)
    dlmp_cong = float(np.nanmax(np.abs(lam[cong_mask]))) if cong_mask.any() else 0.0
    dlmp_cong_med = float(np.nanmedian(np.abs(lam[cong_mask]))) if cong_mask.any() else 0.0
    imp_bind = (lam > 1e-4)                             # import-binding: positive congestion
    exp_bind = (lam < -1e-4)                            # export-binding: negative congestion (PV curt.)
    dlmp_full_max = float(np.nanmax(lam_full)) if len(lam_full) else 0.0   # ~VOLL at binding import
    dlmp_full_min = float(np.nanmin(lam_full)) if len(lam_full) else 0.0   # below P_DA at export bind
    dlmp_cong_min = float(np.nanmin(lam)) if len(lam) else 0.0             # most-negative mu (export)
    if binding:
        P.set_srated(model, P.S_UNCON)
        P.solve(model, solver=SOLVER)
        energy_uncon = committed(extract_solution(model, H))["energy"]
        total_uncon = energy_uncon                    # unconstrained -> ~0 unserved
    else:
        total_uncon, energy_uncon = total_con, energy_con
    rec = dict(energy_con=energy_con, energy_uncon=energy_uncon, total_con=total_con, total_uncon=total_uncon,
               premium=total_con - total_uncon, dlmp_max=float(np.nanmax(np.abs(lam))),
               dlmp_cong_max=dlmp_cong, dlmp_cong_med=dlmp_cong_med, dlmp_cong_min=dlmp_cong_min,
               dlmp_full_max=dlmp_full_max, dlmp_full_min=dlmp_full_min,
               p_da_min=float(np.nanmin(p_da)), p_da_max=float(np.nanmax(p_da)), p_da_mean=float(np.nanmean(p_da)),
               binding_h=binding, imp_bind_h=int(imp_bind.sum()), exp_bind_h=int(exp_bind.sum()), lole_h=lole_h,
               unmet_el=unmet_el, unmet_ht=unmet_ht, ev_miss=ev_miss, spill_el=spill_el,
               peak_import_kw=float(np.nanmax(flow)) / 1000, peak_export_kw=float(np.nanmin(flow)) / 1000)
    return rec, lam_full, lam, flow, end_soc


def window_starts_weeks(agents, tt):
    daily = P.daily_totals(agents)
    days = P.select_days(daily)
    seqs = {}
    for label, key in (("winter", days["cold"]), ("shoulder", days["shoulder"]), ("summer", days["summer"])):
        start = pd.Timestamp(key).tz_convert("UTC") - pd.Timedelta(days=3)     # key day mid-week
        seqs[label] = [start + pd.Timedelta(days=i) for i in range(7)]
    return seqs, days


def window_starts_year(tt):
    tss = tt.select(c.TC_TIMESTAMP).unique().sort(c.TC_TIMESTAMP).to_series()
    return [tss[i] for i in range(0, len(tss), 24)]


def main():
    t0 = time.time()
    db, region, agents, markets, tt, dt = P.load_db()
    dt_h = dt.total_seconds() / 3600.0
    slp = P.slp_scale_profile(agents)
    voll_base_int = P.to_int(VOLL_BASE)
    da = P.wholesale_da_hourly()                        # symmetric wholesale P_DA (ENTSO-E 2023, Design-3 series)
    print(f"MODE={MODE} solver={SOLVER} | VOLL {VOLL_LEVEL} {VOLL_YEAR} = {VOLL_BASE} EUR/kWh (firm heat) | dt={dt}")
    print(f"wholesale P_DA: mean {da['p_da'].mean()*P.INT_TO_EUR_KWH:.4f} min {da['p_da'].min()*P.INT_TO_EUR_KWH:.4f} "
          f"max {da['p_da'].max()*P.INT_TO_EUR_KWH:.4f} EUR/kWh (symmetric, grid+levies=0)")

    if MODE == "weeks":
        seqs, days = window_starts_weeks(agents, tt)
        print(f"weeks: winter~{days['cold'].date()} shoulder~{days['shoulder'].date()} summer~{days['summer'].date()}")
        # rebuild for all: update-mode is bit-identical but ~3x slower (validated on 4 days), so the
        # faster method is rebuild (per the instruction to use whichever is faster).
        plan = [("winter", seqs["winter"], "rebuild"), ("shoulder", seqs["shoulder"], "rebuild"),
                ("summer", seqs["summer"], "rebuild")]
    else:
        starts = window_starts_year(tt)
        plan = [("year", starts, "rebuild")]

    csv_path = os.path.join(OUTDIR, "summary.csv")
    jl_path = os.path.join(OUTDIR, "series.jsonl")
    ckpt_path = os.path.join(OUTDIR, "checkpoint.json")
    resume = json.load(open(ckpt_path)) if os.path.exists(ckpt_path) else None
    if resume:
        print(f"RESUMING: done through plan_idx={resume['plan_idx']} day_idx={resume['day_idx']}; "
              f"demand so far {resume['demand_kwh']:.0f} kWh", flush=True)
        cf = open(csv_path, "a", newline=""); jf = open(jl_path, "a")
        with open(csv_path) as _hf:
            w = csv.DictWriter(cf, fieldnames=next(csv.reader(_hf)))
        demand_kwh = resume["demand_kwh"]
    else:
        cf = open(csv_path, "w", newline=""); jf = open(jl_path, "w"); w = None
        demand_kwh = 0.0
    mode_times = {"update": [], "rebuild": []}
    done = 0; stop = False

    for p_idx, (label, starts, mode) in enumerate(plan):
        if resume and p_idx < resume["plan_idx"]:      # this plan segment already fully done
            continue
        if resume and p_idx == resume["plan_idx"]:     # restore carried SoC at the resume point
            soc = {aid: {pid: float(v) for pid, v in d.items()} for aid, d in resume["soc"].items()}
        else:
            soc = initial_soc(agents)                  # each week/year starts at plants.json init SoC
        model = None; storages = None
        for i, start in enumerate(starts):
            if resume and p_idx == resume["plan_idx"] and i <= resume["day_idx"]:
                continue                               # already committed in a previous run
            ti = time.time()
            fc = {aid: P.inject_wholesale(make_forecast_window(adb, tt, start, HORIZON_DAYS), da)
                  for aid, adb in agents.items()}
            H = next(iter(fc.values())).height                 # e.g. 48 (2 days), or 24 for the last day
            commit = int(round(pd.Timedelta(days=1) / dt))     # steps per day = 24; commit one day
            ts = pd.Index(range(H), name=f"{c.TC_TIMESTEP}s")
            vs = P.voll_window_series(slp, start, ts, dt, VOLL_BASE)
            p_da_eur = next(iter(fc.values()))["energy_price_in"].to_numpy().astype(float) * P.INT_TO_EUR_KWH
            fc_commit = {aid: f.head(commit) for aid, f in fc.items()}   # committed-day demand only
            demand_kwh += P.elec_demand_kwh(agents, fc_commit, dt_h)
            if mode == "rebuild" or model is None:
                model, bk = P.build_model(agents, fc, markets, dt, ts, P.S_RATED, relax=True,
                                          soc_state=soc, voll_series=vs, voll_base_int=voll_base_int)
                storages = bk["storages"]
            else:
                update_model(model, agents, markets, fc, dt, ts, soc, vs, voll_base_int)
            rec, lam_full, lam_cong, flow, end = solve_day(model, agents, markets, dt_h, storages, vs, H,
                                                           commit, VOLL_BASE, p_da_eur=p_da_eur)
            soc = end
            sec = time.time() - ti
            mode_times[mode].append(sec)
            row = {"week": label, "day": i, "date": str(start)[:10], "mode": mode, "solve_s": round(sec, 1), **rec}
            if w is None:
                w = csv.DictWriter(cf, fieldnames=list(row.keys())); w.writeheader()
            w.writerow(row); cf.flush()
            jf.write(json.dumps({"week": label, "date": str(start)[:10],
                                 "dlmp_full": [round(float(x), 4) for x in lam_full],   # lambda = P_DA + mu
                                 "dlmp_cong": [round(float(x), 4) for x in lam_cong],    # mu (transformer dual)
                                 "p_da": [round(float(x), 4) for x in p_da_eur[:commit]],
                                 "flow_kw": [round(float(x) / 1000, 1) for x in flow]}) + "\n"); jf.flush()
            print(f"  [{label} d{i} {str(start)[:10]} {mode}] DLMP full max {rec['dlmp_full_max']:+.2f} "
                  f"cong {rec['dlmp_cong_max']:.3f} (exp {rec['exp_bind_h']}h) | P_DA {rec['p_da_min']:+.3f}..{rec['p_da_max']:+.3f}"
                  f" | unmet_el {rec['unmet_el']:.0f} kWh | bind {rec['binding_h']}h lole {rec['lole_h']}h"
                  f" | peak {rec['peak_import_kw']:.0f}/{rec['peak_export_kw']:.0f} kW | {sec:.0f}s", flush=True)
            # checkpoint (atomic): end-of-day SoC (= start of next day) + progress, so a crash resumes here
            tmp = ckpt_path + ".tmp"
            json.dump({"plan_idx": p_idx, "day_idx": i, "soc": soc, "demand_kwh": demand_kwh}, open(tmp, "w"))
            os.replace(tmp, ckpt_path)
            done += 1
            if MAX_DAYS and done >= MAX_DAYS:
                print(f"MAX_DAYS={MAX_DAYS} reached -> stopping (resumable)", flush=True); stop = True; break
        if stop:
            break
    cf.close(); jf.close()
    if not stop and os.path.exists(ckpt_path):
        os.remove(ckpt_path)                          # completed fully -> clear checkpoint so a re-run starts fresh

    # ---- aggregate ----
    df = pl.read_csv(csv_path)
    def per_week(lbl):
        d = df.filter(pl.col("week") == lbl)
        return dict(days=d.height, eens_kwh=float(d["unmet_el"].sum()), unmet_ht_kwh=float(d["unmet_ht"].sum()),
                    ev_miss_kwh=float(d["ev_miss"].sum()), pv_curt_kwh=float(d["spill_el"].sum()),
                    premium_eur=float(d["premium"].sum()), lole_h=int(d["lole_h"].sum()),
                    binding_h=int(d["binding_h"].sum()), imp_bind_h=int(d["imp_bind_h"].sum()),
                    exp_bind_h=int(d["exp_bind_h"].sum()), dlmp_max=float(d["dlmp_max"].max()),
                    dlmp_full_max=float(d["dlmp_full_max"].max()), dlmp_full_min=float(d["dlmp_full_min"].min()),
                    dlmp_cong_max=float(d["dlmp_cong_max"].max()), dlmp_cong_min=float(d["dlmp_cong_min"].min()),
                    dlmp_cong_med=float(d.filter(pl.col("dlmp_cong_med") > 0)["dlmp_cong_med"].median() or 0.0),
                    peak_import_kw=float(d["peak_import_kw"].max()), peak_export_kw=float(d["peak_export_kw"].min()))
    weeks = {lbl: per_week(lbl) for lbl in df["week"].unique().to_list()}
    ann_demand = annual_demand(agents, dt_h)
    res = dict(
        mode=MODE, solver=SOLVER, voll={"level": VOLL_LEVEL, "year": VOLL_YEAR, "base_eur_kwh": VOLL_BASE,
        "band_2017": P.VOLL_2017, "band_2023": P.VOLL_2023, "cpi_2017_2023": P.CPI_2017_2023},
        firm_heat=True,
        eens_kwh=float(df["unmet_el"].sum()), unmet_ht_kwh=float(df["unmet_ht"].sum()),
        ev_miss_kwh=float(df["ev_miss"].sum()), pv_curtail_kwh=float(df["spill_el"].sum()),
        redispatch_kwh=float(df["unmet_el"].sum()) + float(df["spill_el"].sum()),
        cost_premium_eur=float(df["premium"].sum()), lole_h=int(df["lole_h"].sum()),
        total_binding_h=int(df["binding_h"].sum()), imp_bind_h=int(df["imp_bind_h"].sum()),
        exp_bind_h=int(df["exp_bind_h"].sum()), days_run=df.height,
        wholesale={"symmetric_P_DA": True, "source": "energy_3.csv energy_price_in (ENTSO-E 2023)",
                   "mean_eur_kwh": float(da["p_da"].mean()) * P.INT_TO_EUR_KWH,
                   "min_eur_kwh": float(da["p_da"].min()) * P.INT_TO_EUR_KWH,
                   "max_eur_kwh": float(da["p_da"].max()) * P.INT_TO_EUR_KWH},
        elec_demand_run_kwh=demand_kwh, annual_elec_demand_kwh=ann_demand,
        eens_pct_of_run=100 * float(df["unmet_el"].sum()) / demand_kwh if demand_kwh else 0.0,
        dlmp_max=float(df["dlmp_max"].max()), dlmp_full_max=float(df["dlmp_full_max"].max()),
        dlmp_full_min=float(df["dlmp_full_min"].min()), dlmp_cong_min=float(df["dlmp_cong_min"].min()),
        weeks=weeks,
        mean_solve_update_s=float(np.mean(mode_times["update"])) if mode_times["update"] else None,
        mean_solve_rebuild_s=float(np.mean(mode_times["rebuild"])) if mode_times["rebuild"] else None,
        wall_clock_min=(time.time() - t0) / 60,
    )
    with open(os.path.join(OUTDIR, "results.json"), "w") as fh:
        json.dump(res, fh, indent=2, default=float)
    print("\n==== RESULTS ====")
    print(json.dumps({k: v for k, v in res.items() if k != "weeks"}, indent=2, default=float))
    print("per-week:", json.dumps(weeks, indent=2, default=float))
    print(f"wrote {OUTDIR}/results.json | wall-clock {res['wall_clock_min']:.1f} min")
    if mode_times["update"] and mode_times["rebuild"]:
        print(f"SPEED: update {res['mean_solve_update_s']:.0f}s/day vs rebuild {res['mean_solve_rebuild_s']:.0f}s/day"
              f" -> use {'update' if res['mean_solve_update_s'] < res['mean_solve_rebuild_s'] else 'rebuild'} for the year")
    return 0


def annual_demand(agents, dt_h):
    """Total 2023 electrical demand served (EENS denominator): inflexible + HP-elec + EV, from timeseries."""
    total_wh = 0.0
    lo = pd.Timestamp("2023-01-01", tz="UTC"); hi = pd.Timestamp("2024-01-01", tz="UTC")
    for aid, adb in agents.items():
        ts = P._ts(adb.timeseries).filter((pl.col(c.TC_TIMESTAMP) >= lo) & (pl.col(c.TC_TIMESTAMP) < hi))
        cop = None; heat_dhw = np.zeros(ts.height)
        for pid, p in adb.plants.items():
            t = p["type"]
            if t == c.P_INFLEXIBLE_LOAD and f"{pid}_{c.ET_ELECTRICITY}" in ts.columns:
                total_wh += float(ts[f"{pid}_{c.ET_ELECTRICITY}"].fill_null(0).sum()) * dt_h
            elif t == c.P_HEAT and f"{pid}_{c.ET_HEAT}" in ts.columns:
                heat_dhw = heat_dhw + ts[f"{pid}_{c.ET_HEAT}"].fill_null(0).to_numpy().astype(float)
            elif t == c.P_DHW and f"{pid}_dhw" in ts.columns:
                heat_dhw = heat_dhw + ts[f"{pid}_dhw"].fill_null(0).to_numpy().astype(float)
            elif t == c.P_HP and f"{pid}_{c.S_COP}_{c.P_HEAT}" in ts.columns:
                cop = ts[f"{pid}_{c.S_COP}_{c.P_HEAT}"].fill_null(0).to_numpy().astype(float) * c.COP100_TO_COP
            elif t == c.P_EV and f"{pid}_energy_consumed" in ts.columns:
                total_wh += float(ts[f"{pid}_energy_consumed"].fill_null(0).sum())
        if cop is not None:
            cop = np.where(cop > 0.1, cop, np.nan)
            total_wh += float(np.nansum(np.where(heat_dhw > 0, heat_dhw / cop, 0.0)) * dt_h)
    return total_wh / 1000.0


if __name__ == "__main__":
    sys.exit(main())
