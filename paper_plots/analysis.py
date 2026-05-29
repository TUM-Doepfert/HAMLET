import pandas as pd
from hamlet import Analyzer
from kpi_comparison import plot_kpi_comparison

scenarios = {
    "1": f"../results_paper/1_centralized_uniform_uniform_false_0101_365_60",
    "2": f"../results_paper/2_centralized_uniform_uniform_true_0101_365_60",
    "3": f"../results_paper/3_centralized_dynamic_uniform_true_0101_365_60",
    "4": f"../results_paper/4_centralized_levels_uniform_true_0101_365_60",
    "5": f"../results_paper/5_centralized_levels_levels_true_0101_365_60",
    "6": f"../results_paper/6_centralized_levels_dynamic_true_0101_365_60",
    "7": f"../results_paper/7_decentralized_levels_levels_true_0101_365_60",
    "8": f"../results_paper/8_decentralized_levels_dynamic_true_0101_365_60",
}

colors = {
    "1": "#6929C4",  # Purple 70
    "2": "#1192E8",  # Cyan 50
    "3": "#005D5D",  # Teal 70
    "4": "#9F1853",  # Magenta 70
    "5": "#FA4D56",  # Red 50
    "6": "#570408",  # Red 90
    "7": "#198038",  # Green 60
    "8": "#002D9C",  # Blue 80
}

limits = [pd.Timestamp("2023-02-07", tz="UTC"), pd.Timestamp("2023-02-14", tz="UTC")]

sim = Analyzer(scenarios)
# sim.grids.plot_power_boxplot_paper(absolute=True, operational=0.1, colors=colors)
# sim.grids.plot_redispatch_paper(colors=colors)
# sim.grids.plot_load_duration_curve(absolute=True, max_loading=150, limit=88, colors=colors)
# df = pd.read_csv("benchmark.csv")
# sim.markets.plot_weighted_prices_paper(benchmark=df, colors=colors)
# sim.markets.plot_equity_index_paper(colors=colors)
sim.markets.plot_agent_cost_matrix_paper()
# df = pd.read_csv("co₂-emissionen_der_stromerzeugung.csv",
#                        usecols=["Datetime", "CO₂-Emissionsfaktor des Strommix"],
#                        parse_dates=["Datetime"], index_col="Datetime")
# df.index = pd.to_datetime(df.index, utc=True) - pd.Timedelta(hours=1)  # Adjust for time zone if necessary
# sim.grids.plot_carbon_reduction(carbon_ts=df, colors=colors)
kpi_df = pd.read_csv("kpi.csv", index_col="KPI")
plot_kpi_comparison(kpi_data=kpi_df, colors=colors)

# Agents
#sim.agents.plot_all_meters_data(dates=limits)
# sim.agents.plot_load_duration_curve(dates=limits)
# sim.agents.plot_load_duration_curve(absolute=True)
# Markets
# sim.markets.plot_average_balancing()
# sim.markets.plot_agent_balancing()
# sim.markets.plot_total_balancing()
# Grids
#sim.grids.plot_electricity_transformer_loading(dates=limits)
# sim.grids.plot_load_duration_curve()
# sim.grids.plot_load_duration_curve(absolute=True)
# sim.grids.plot_load_duration_curve(absolute=True, max_loading=100, limit=88)
#sim.grids.plot_power_boxplot()
#sim.grids.plot_electricity_grid_topology()