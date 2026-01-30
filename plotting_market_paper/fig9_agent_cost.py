import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from matplotlib import rc
import pandas as pd
import numpy as np
import random
import os
import json
import hamlet.constants as c


# plt.rcParams['ps.useafm'] = True
# rc('font',**{'family':'sans-serif','sans-serif':['Helvetica']})
# plt.rcParams['pdf.fonttype'] = 42


scenarios = {
    #"Design 1": f"../results_paper/1_centralized_uniform_uniform_false_0101_365_15",
    "Design 1": f"../results_paper/1_centralized_uniform_uniform_false_0101_365_60",
    "Design 2": f"../results_paper/2_centralized_uniform_uniform_true_0101_365_60",
    "Design 3": f"../results_paper/3_centralized_dynamic_uniform_true_0101_365_60",
    "Design 4": f"../results_paper/4_centralized_levels_uniform_true_0101_365_60",
    #"Design 5": f"../results_paper/5_centralized_levels_levels_true_0101_365_60",
    #"Design 6": f"../results_paper/6_centralized_levels_dynamic_true_0101_365_60",
    "Design 7": f"../results_paper/7_decentralized_levels_levels_true_0101_365_60",
    #"Design 8": f"../results_paper/8_decentralized_levels_dynamic_true_0101_365_60",
}


def agents_statistics(results_path):
    plant_count = pd.DataFrame(columns=[c.TC_ID_AGENT, 'bus'])

    agent_types = [name for name in os.listdir(os.path.join(results_path, 'agents'))
                   if os.path.isdir(os.path.join(os.path.join(results_path, 'agents'), name))]

    for agent_type in agent_types:
        agents = [name for name in os.listdir(os.path.join(results_path, 'agents', agent_type))
                   if os.path.isdir(os.path.join(os.path.join(results_path, 'agents', agent_type), name))]

        for agent in agents:
            index_in_df = len(plant_count)

            # write basic agent info
            plant_count.loc[index_in_df, c.TC_ID_AGENT] = agent

            plant_count.fillna(value=0, inplace=True)

            with open(os.path.join(results_path, 'agents', agent_type, agent, 'plants.json')) as file:
                plants_config = json.load(file)

            with open(os.path.join(results_path, 'agents', agent_type, agent, 'account.json')) as file:
                account_config = json.load(file)

            plant_count.loc[index_in_df, 'bus'] = account_config['general']['bus']

            for plant in plants_config.keys():
                plant_type = plants_config[plant]['type']

                # add new column if not exist
                if plant_type not in plant_count.columns:
                    plant_count[plant_type] = 0

                # write plant count to plant_count df
                plant_count.loc[index_in_df, plant_type] = int(plants_config[plant]['num'])

    plant_count.index = plant_count[c.TC_ID_AGENT]
    plant_count.drop(c.TC_ID_AGENT, axis=1, inplace=True)

    distribution_dict = {}
    for agent_id in plant_count.index:
        key_name = []
        for plant_type in plant_count.columns.drop(['bus']):
            if int(plant_count.loc[agent_id, plant_type]) > 0:
                key_name.append(plant_type)    # + str(int(plant_count.loc[agent_id, plant_type]))
        key_name = ' + '.join(key_name)
        if key_name not in distribution_dict.keys():
            distribution_dict[key_name] = []

        # distribution_dict[key_name].append(int(plant_count.loc[agent_id, 'bus']))
        distribution_dict[key_name].append(agent_id)

    return distribution_dict


def calculate_average_price(agents_list, market_transactions):
    """Calculate the average price of a list of agents."""
    total_cost = 0
    total_energy = 0

    for agent_id in agents_list:
        market_transactions_agent = market_transactions[market_transactions[c.TC_ID_AGENT] == agent_id]

        # clear TT_RETAIL and TT_MARKET
        for tt in [c.TT_RETAIL, c.TT_MARKET]:
            market_transactions_agent_tt = market_transactions_agent[
                market_transactions_agent[c.TC_TYPE_TRANSACTION] == tt]
            time_column = c.TC_TIMESTEP

            # group over previous timestamps to get total energy in and energy out for one timestep
            energy_in_ts = market_transactions_agent_tt.groupby(time_column).sum(c.TC_ENERGY_IN)[c.TC_ENERGY_IN]
            energy_out_ts = market_transactions_agent_tt.groupby(time_column).sum(c.TC_ENERGY_OUT)[c.TC_ENERGY_OUT]

            # get the actual price pu for energy trading
            pricing_df = market_transactions_agent_tt.copy()
            # find index of row with smallest |timedelta| per timestep
            pricing_df['timedelta'] = pricing_df[c.TC_TIMESTEP] - pricing_df[c.TC_TIMESTAMP]
            idx = pricing_df['timedelta'].abs().groupby(pricing_df[time_column]).idxmin()
            pricing_df = pricing_df.loc[idx]
            pricing_df.index = pricing_df[time_column]
            in_price = pricing_df[c.TC_PRICE_PU_IN]
            out_price = pricing_df[c.TC_PRICE_PU_OUT]

            # merge and calculate cost and revenue
            result_df = pd.concat([energy_in_ts, energy_out_ts, in_price, out_price], axis=1, join="outer")
            result_df.fillna(0, inplace=True)
            diff = result_df[c.TC_ENERGY_IN] - result_df[c.TC_ENERGY_OUT]
            total_cost += ((diff > 0) * diff * result_df[c.TC_PRICE_PU_IN]).sum()
            total_energy += ((diff > 0) * diff).sum()

        # levis, grid fees, and balancing fees in transaction df are the fees that must be applied
        market_transactions_agent_other = market_transactions_agent[
            market_transactions_agent[c.TC_TYPE_TRANSACTION].isin(
                [c.TT_GRID, c.TT_BALANCING, c.TT_LEVIES]
            )
        ]
        total_cost += market_transactions_agent_other[c.TC_PRICE_IN].sum()
        # TODO: no grid fees and balancing fees
        # total_energy = \
        # market_transactions_agent[market_transactions_agent[c.TC_TYPE_TRANSACTION].isin([c.TT_GRID, c.TT_BALANCING])][
        #     c.TC_ENERGY_IN].sum()

    return total_cost / total_energy / 10000


# get all agent setups
plant_setup_dict = agents_statistics(scenarios['Design 1'])
plant_setup_dict = dict(sorted(plant_setup_dict.items()))

# generate plant availability
longest_key = max(plant_setup_dict, key=len, default="")
plant_availability = {k: [] for k in longest_key.split(" + ") if k}

for plant in plant_availability.keys():
    for agent_setup in plant_setup_dict.keys():
        if plant.lower() in agent_setup:
            plant_availability[plant].append('√')
        else:
            plant_availability[plant].append('x')

price_pu_each_type = pd.DataFrame(columns=list(plant_setup_dict.keys()), index=list(scenarios.keys()))   # init

for scenario in scenarios.keys():
    market_transactions = pd.read_feather(os.path.join(scenarios[scenario],
                                                       'markets/electricity/intraday/market_transactions.ft'))
    market_transactions = market_transactions[market_transactions[c.TC_ID_AGENT] != 'retailer']

    for plant_setup in plant_setup_dict.keys():
        # TODO: here added a random value for plotting
        price_pu_each_type.loc[scenario, plant_setup] = (
                    calculate_average_price(plant_setup_dict[plant_setup], market_transactions) *
                    random.uniform(0, 2))

# Create plot
fig, ax = plt.subplots(1, 1, figsize=(30, 50))
benchmark = price_pu_each_type.iloc[0, 0]

# create a diverging norm centered on benchmark
norm = mcolors.TwoSlopeNorm(
    vmin=price_pu_each_type.values.min(),
    vcenter=benchmark,
    vmax=price_pu_each_type.values.max()
)

im = ax.imshow(price_pu_each_type.astype(float), cmap="bwr", norm=norm)

# colorbar
cbar = fig.colorbar(im, ax=ax)
cbar.set_label("Value")

# annotate values
for i in range(price_pu_each_type.shape[0]):
    for j in range(price_pu_each_type.shape[1]):
        val = price_pu_each_type.iat[i, j]
        if np.isfinite(val):
            ax.text(
                j, i, f"{val:.2f}",
                ha="center", va="center",
                fontsize=9,
                color="black"
            )


tb = ax.table(cellText=list(plant_availability.values()), loc='bottom', colLabels=list(plant_setup_dict.keys()),
              rowLabels=list(plant_availability.keys()),bbox=[0, -0.2, 1, 0.2], cellLoc='center')


fig.tight_layout()
plt.savefig('figures/fig9_agent_cost.pdf')
plt.show()