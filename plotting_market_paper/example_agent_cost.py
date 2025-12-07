import pandapower as pp
import pandapower.networks as nw
import pandapower.plotting.plotly as pplotly
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
import plotly.express as px
import os
from copy import deepcopy
import hamlet.functions as f
import hamlet.constants as c
from matplotlib import rc
import numpy as np
from analysis import grid_analysis, plant_analysis
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd
import plotly.express as px
import matplotlib.ticker as ticker
import random
import os
from copy import deepcopy
import json
import hamlet.constants as c

plt.rcParams['ps.useafm'] = True
rc('font',**{'family':'sans-serif','sans-serif':['Helvetica']})
plt.rcParams['pdf.fonttype'] = 42


def agents_statistics(results_path, plot_agent_type=None, plot=True):
    """
    Total statistics for agents. How many agents has what?

    Args:
        results_path (string): path to results file
        plot_agent_type (string): type of agent to plot, if None, plot all agents types
        plot (bool): if True, plot the agents' statistics.

    Returns:
        agent_types_count (pd.Series): number of each type of agent.
                     | number
            -----------------
            sfh      | int
            mfh      | int
            industry | int
            ...

        plants_count (pd.DataFrame): plant count statistic, each agent has how many what plant.
                     | agent_type | agent_id | plant_name (e.g. pv) | plant_name (e.g. ev) | ...
            ------------------------------------------------------------------------------------
            index    | str        | str      | int                  | int                  | ...
            ...

        plant_power (pd.DataFrame): plant power statistic, each agent has plants of how much power.
                     | agent_type | agent_id | plant_name (e.g. pv) | plant_name (e.g. ev) | ...
            ------------------------------------------------------------------------------------
            index    | str        | str      | float                | float                | ...
            ...

    """
    plant_count = pd.DataFrame(columns=[c.TC_ID_AGENT, 'bus'])

    load_shifting = pd.read_csv(os.path.join(results_path, 'grids/electricity/load_shifting.csv'))['agent_id'].unique()

    agent_types = f.get_all_subdirectories(os.path.join(results_path, 'agents'))
    for agent_type in agent_types:
        agents = f.get_all_subdirectories(os.path.join(results_path, 'agents', agent_type))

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
        key_name = ''
        for plant_type in plant_count.columns.drop(['bus']):
            if int(plant_count.loc[agent_id, plant_type]) > 0:
                key_name += '_' + plant_type    # + str(int(plant_count.loc[agent_id, plant_type]))

        if key_name not in distribution_dict.keys():
            distribution_dict[key_name] = []

        distribution_dict[key_name].append(int(plant_count.loc[agent_id, 'bus']))

    for key in distribution_dict.keys():
        random_select = []
        for id_agent in distribution_dict[key]:
            if id_agent in load_shifting:
                random_select.append(id_agent)

        if len(random_select) == 0:
            distribution_dict[key] = random.choice(distribution_dict[key])
        else:
            distribution_dict[key] = random.choice(random_select)

    # del distribution_dict['_inflexible-load_heat_hp_ev_heat-storage']
    # del distribution_dict['_inflexible-load_heat_pv_hp_heat-storage']
    # del distribution_dict['_inflexible-load_pv_ev_battery']
    del distribution_dict['_inflexible-load_heat_pv_hp_ev_heat-storage']
    del distribution_dict['_inflexible-load_heat_pv_hp_heat-storage']
    # del distribution_dict['_inflexible-load_heat_pv_hp_battery_heat-storage']
    del distribution_dict['_inflexible-load_pv_ev_battery']
    # del distribution_dict['_inflexible-load_pv_battery']

    return distribution_dict


plant_setup_dict = agents_statistics('../../05_results/pess_final/Urban_winter_variable_individual')

# plant_setup_dict = {'_inflexible-load_heat_pv_hp_ev_battery_heat-storage': 20874,
#  '_inflexible-load_heat_hp_ev_heat-storage': 18994,
#  '_inflexible-load_heat_pv_hp_battery_heat-storage': 17137,
#  '_inflexible-load_pv_battery': '#4'}

# 16724, 18896, 15068, 16051

agent_number_lookup = {'_inflexible-load_heat_pv_hp_ev_battery_heat-storage': '#1',
 '_inflexible-load_heat_hp_ev_heat-storage': '#2',
 '_inflexible-load_heat_pv_hp_battery_heat-storage': '#3',
 '_inflexible-load_pv_battery': '#4'}

plant_availability = {'Heat': [], 'EV': [], 'Battery': []}

for plant in plant_availability.keys():
    for agent_setup in agent_number_lookup.keys():
        if plant.lower() in agent_setup:
            plant_availability[plant].append('√')
        else:
            plant_availability[plant].append('x')


# results_path = {
#     'benchmark': {'winter': '../05_results/Urban_winter_benchmark',
#                   'transition': '../05_results/Urban_transition_benchmark',
#                   'summer': '../05_results/Urban_summer_benchmark'},
#     'variable': {'winter': '../05_results/Urban_winter_variable',
#                  'transition': '../05_results/Urban_transition_variable',
#                  'summer': '../05_results/Urban_summer_variable'},
#     'variable + individual': {'winter': '../05_results/Urban_winter_variable_direct',
#                               'transition': '../05_results/Urban_transition_variable_direct',
#                               'summer': '../05_results/Urban_summer_variable_direct'},
#     'variable + EMS': {'winter': '../05_results/Urban_winter_variable_ems',
#                        'transition': '../05_results/Urban_transition_variable_ems',
#                        'summer': '../05_results/Urban_summer_variable_ems'}
#     }

results_path = {
    'benchmark': {'winter': '../05_results/trafo_310kVA/Urban_winter_benchmark'},
    'variable': {'winter': '../05_results/trafo_310kVA/Urban_winter_variable'},
    # 'variable + individual': {'winter': '../05_results/Urban_winter_variable_individual_archiv'},
    'variable + EMS': {'winter': '../05_results/trafo_310kVA/Urban_winter_variable_ems'}
    }

fig, ax = plt.subplots(1, 1, figsize=(9.5, 6))
season_num = 0

price_pu_each_agent = pd.DataFrame(index=list(agent_number_lookup.values()),
                                   columns=list(results_path.keys()))

for scenario in results_path.keys():
    scenario_num = 0

    for plant_setup in plant_setup_dict.keys():
        total_energy = 0
        total_cost = 0

        for season in results_path[scenario].keys():
            bus_id = plant_setup_dict[plant_setup]

            # get agent id at bus
            load_df = pp.from_excel(
                os.path.join(results_path[scenario][season], 'grids/electricity/electricity.xlsx')).load

            agent_id = load_df[load_df['bus'] == bus_id]['id_agent'].unique()[0]

            market_transactions = pd.read_csv(os.path.join(results_path[scenario][season],
                                                               'markets/lem/lem_continuous/market_transactions.csv'))

            date_to_remove = np.sort(market_transactions['timestamp'].unique())[:24]
            market_transactions = market_transactions[~market_transactions['timestep'].isin(date_to_remove)]
            date_to_remove = np.sort(market_transactions['timestep'].unique())[-24:]
            market_transactions = market_transactions[~market_transactions['timestep'].isin(date_to_remove)]
            # market_transactions = market_transactions[~market_transactions['timestep'].str.startswith('2019-11-11T')]
            # market_transactions = market_transactions[~market_transactions['timestep'].str.startswith('2019-11-18T')]

            mt_agent = market_transactions[market_transactions[c.TC_ID_AGENT] == agent_id]
            mt_agent_market = mt_agent[mt_agent[c.TC_TYPE_TRANSACTION] == 'market']

            market_cost = 0
            energy_market = 0
            for timestep in mt_agent_market[c.TC_TIMESTEP].unique():
                energy_in = mt_agent_market[mt_agent_market[c.TC_TIMESTEP] == timestep][c.TC_ENERGY_IN].sum()
                energy_out = mt_agent_market[mt_agent_market[c.TC_TIMESTEP] == timestep][c.TC_ENERGY_OUT].sum()

                if energy_in > energy_out:
                    market_cost += (energy_in - energy_out) * 1470

                    energy_market += energy_in - energy_out

            grid_cost = mt_agent[mt_agent[c.TC_TYPE_TRANSACTION] == 'grid']['price_in'].sum()
            levies_cost = mt_agent[mt_agent[c.TC_TYPE_TRANSACTION] == 'levies']['price_in'].sum()

            total_cost += grid_cost + levies_cost + market_cost
            total_cost += (mt_agent[mt_agent[c.TC_TYPE_TRANSACTION] == 'balancing']['price_in'].sum() -
                          mt_agent[mt_agent[c.TC_TYPE_TRANSACTION] == 'balancing']['price_out'].sum())

            # total energy obtained
            total_energy += mt_agent[mt_agent[c.TC_TYPE_TRANSACTION] == 'grid']['energy_in'].sum()

        price_pu_each_agent.loc[agent_number_lookup[plant_setup], scenario] = total_cost / total_energy / 10000

# Plot the bar chart
price_pu_each_agent.drop(columns='benchmark', inplace=True)
reduced_price = (price_pu_each_agent / 0.3467 - 1) * 100
reduced_price = reduced_price.astype(float).round(2).astype(str) + '%'

bars = price_pu_each_agent.plot.bar(ax=ax, stacked=False, rot=0, width=0.9)

width = 0.9
margin = (1 - width) + width / 2
ax.set_xlim(-margin, 4 - 1 + margin)

columns = price_pu_each_agent.columns.tolist()

# Adding value annotations to each bar
i = 0
for container in ax.containers:
    index = '#' + str(i)
    ax.bar_label(container, label_type='edge', fmt='%.4f')
    ax.bar_label(container, labels=reduced_price.loc[:, columns[i]], label_type='edge', padding=-15)
    i += 1

# ax.set_ylim([0.33, 0.365])
ax.legend(loc='upper center', ncol=4)
ax.set(ylabel='average price [€/kWh]', xlabel='', ylim=[0.33, 0.365]) #, yticks=np.arange(0, 0.3568, 0.002))
# ax.set(ylabel='average price [€/kWh]', xlabel='', ylim=[0, 0.4])
ax.get_xaxis().set_visible(False)

secax = ax.twinx()
secax.set(ylabel='percentage increase [%]', ylim=[0, 2.89])

tb = ax.table(cellText=list(plant_availability.values()), loc='bottom', colLabels=list(agent_number_lookup.values()),
              rowLabels=list(plant_availability.keys()),bbox=[0, -0.2, 1, 0.2], cellLoc='center')


fig.tight_layout()
fig.savefig('results_fig/agent_cost' + str(list(plant_setup_dict.values())) + '.pdf')
plt.show()