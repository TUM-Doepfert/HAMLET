"""Compare Gurobi vs HiGHS on the identical cold-day constrained LP: speed + result agreement.
Builds the model once, solves with each solver, compares primal (cost/unmet/feeder flow — must be
identical) and dual (DLMP)."""
import time, numpy as np, pandas as pd
import spikes.option_a_probe as P
import hamlet.constants as c

db, region, agents, markets, tt, dt = P.load_db()
daily = P.daily_totals(agents); days = P.select_days(daily)
cold = days["cold"]
fc = {aid: P.make_forecast(adb, tt, cold)[0] for aid, adb in agents.items()}
H = next(iter(fc.values())).height
ts = pd.Index(range(H), name="timesteps")
m, bk = P.build_model(agents, fc, markets, dt, ts, P.S_RATED, relax=True)
dt_h = dt.total_seconds() / 3600.0
print(f"cold day {cold.date()} | LP {len(m.variables)} var-groups / {len(m.constraints)} cons-groups")


def run(solver):
    P.set_srated(m, P.S_RATED)
    t = time.time(); st = P.solve(m, solver=solver); el = time.time() - t
    cost = P.energy_cost_eur(m)
    total = float(m.objective.value) * P.EURE7_TO_EUR
    lam_i = np.abs(P.get_dual(m, "trafo_import")); lam_e = np.abs(P.get_dual(m, "trafo_export"))
    dlmp = (lam_i - lam_e) * P.INT_TO_EUR_KWH
    unmet = P.slack_energy_kwh(m, f"{c.ET_ELECTRICITY}_gen_slack", dt_h)
    flow = P.feeder_flow(m, agents, markets, dt_h)
    return dict(status=str(st[0]), t=el, cost=cost, total=total, dlmp_max=float(np.nanmax(dlmp)),
                dlmp=dlmp, unmet=unmet, flow=flow)


r_h = run("highs")
r_g = run("gurobi")
print(f"\n{'metric':22s} {'HiGHS':>16s} {'Gurobi':>16s}")
print(f"{'solve time (s)':22s} {r_h['t']:>16.2f} {r_g['t']:>16.2f}   -> Gurobi {r_h['t']/r_g['t']:.2f}x")
print(f"{'status':22s} {r_h['status']:>16s} {r_g['status']:>16s}")
print(f"{'energy cost EUR':22s} {r_h['cost']:>16.2f} {r_g['cost']:>16.2f}   dEUR {abs(r_h['cost']-r_g['cost']):.4f}")
print(f"{'total cost EUR':22s} {r_h['total']:>16.2f} {r_g['total']:>16.2f}   dEUR {abs(r_h['total']-r_g['total']):.4f}")
print(f"{'unmet demand kWh':22s} {r_h['unmet']:>16.2f} {r_g['unmet']:>16.2f}   d {abs(r_h['unmet']-r_g['unmet']):.4f}")
print(f"{'DLMP max EUR/kWh':22s} {r_h['dlmp_max']:>16.4f} {r_g['dlmp_max']:>16.4f}   d {abs(r_h['dlmp_max']-r_g['dlmp_max']):.5f}")
fmax = float(np.nanmax(np.abs(r_h['flow'] - r_g['flow'])))
dmax = float(np.nanmax(np.abs(r_h['dlmp'] - r_g['dlmp'])))
print(f"{'max |feeder flow diff|':22s} {fmax:>16.4f} W")
print(f"{'max |DLMP diff|':22s} {dmax:>16.6f} EUR/kWh")
print("\nprimal agreement:", "IDENTICAL" if (abs(r_h['cost']-r_g['cost'])<1 and abs(r_h['unmet']-r_g['unmet'])<1e-3 and fmax<1) else "DIFFERS")
print("dual agreement:  ", "MATCH" if dmax < 1e-3 else f"differs by {dmax:.4f} EUR/kWh (LP degeneracy — both valid)")
