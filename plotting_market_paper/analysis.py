import pandas as pd
from hamlet import Analyzer

scenarios = {
    #"1": f"../results_paper/1_centralized_uniform_uniform_false_0101_365_15",
    "1": f"../results_paper/1_centralized_uniform_uniform_false_0101_365_60",
    "2": f"../results_paper/2_centralized_uniform_uniform_true_0101_365_60",
    "3": f"../results_paper/3_centralized_dynamic_uniform_true_0101_365_60",
    "4": f"../results_paper/4_centralized_levels_uniform_true_0101_365_60",
    "5": f"../results_paper/5_centralized_levels_levels_true_0101_365_60",
    #"6": f"../results_paper/6_centralized_levels_dynamic_true_0101_365_60",
    "7": f"../results_paper/7_decentralized_levels_levels_true_0101_365_60",
    #"8": f"../results_paper/8_decentralized_levels_dynamic_true_0101_365_60",
}

limits = [pd.Timestamp("2023-02-01", tz="UTC"), pd.Timestamp("2023-02-07", tz="UTC")]

sim = Analyzer(scenarios)
sim.grids.plot_power_boxplot_paper(absolute=True)  # Figure 3
sim.grids.plot_redispatch_paper()  # Figure 4
sim.markets.plot_weighted_prices_paper()  # Figure 5
#sim.markets.plot_welfare()  # Figure 6
#sim.markets.plot_equity_index_paper()  # Figure 7


# Agents
# sim.agents.plot_all_meters_data(dates=limits)
#sim.agents.plot_load_duration_curve()
#sim.agents.plot_load_duration_curve(absolute=True)
# Markets
#sim.markets.plot_average_balancing()
#sim.markets.plot_agent_balancing()
#sim.markets.plot_total_balancing()
# Grids
#sim.grids.plot_electricity_transformer_loading(dates=limits)
#sim.grids.plot_load_duration_curve()
#sim.grids.plot_load_duration_curve(absolute=True)
#sim.grids.plot_load_duration_curve(absolute=True, max_loading=150, limit=20)
#sim.grids.plot_power_boxplot()
#sim.grids.plot_electricity_grid_topology()