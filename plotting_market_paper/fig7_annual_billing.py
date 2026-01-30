from matplotlib import rc
import matplotlib.pyplot as plt
import pandas as pd
import os
import hamlet.constants as c
plt.rcParams['ps.useafm'] = True
rc('font',**{'family':'sans-serif','sans-serif':['Helvetica']})
plt.rcParams['pdf.fonttype'] = 42


results_path = {
    '1': '../results_paper/1_centralized_uniform_uniform_false_0101_365_60',
    '2': '../results_paper/2_centralized_uniform_uniform_true_0101_365_60',
    '3': '../results_paper/3_centralized_dynamic_uniform_true_0101_365_60',
    '4': '../results_paper/4_centralized_levels_uniform_true_0101_365_60',
    #'5': '../results_paper/5_centralized_levels_levels_true_0101_365_60',
    #'6': '../results_paper/6_centralized_levels_dynamic_true_0101_365_60',
    '7': '../results_paper/7_decentralized_levels_levels_true_0101_365_60',
    #'8': '../results_paper/8_decentralized_levels_dynamic_true_0101_365_60'
    }

scenario_num = 0

results = []

for scenario in results_path.keys():
    market_transactions = pd.read_feather(os.path.join(results_path[scenario],
                                                   'markets/electricity/intraday/market_transactions.ft'))
    market_transactions = market_transactions[market_transactions[c.TC_ID_AGENT] != 'retailer']

    # iterate each agent
    agents_results = {}
    for agent_id in market_transactions[c.TC_ID_AGENT].unique():
        market_transactions_agent = market_transactions[market_transactions[c.TC_ID_AGENT] == agent_id]

        cost = 0
        revenue = 0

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
            cost += ((diff > 0) * diff * result_df[c.TC_PRICE_PU_IN]).sum()
            revenue += ((diff < 0) * (-diff) * result_df[c.TC_PRICE_PU_OUT]).sum()

        # levis, grid fees, and balancing fees in transaction df are the fees that must be applied
        market_transactions_agent_other = market_transactions_agent[
            market_transactions_agent[c.TC_TYPE_TRANSACTION].isin(
                [c.TT_GRID, c.TT_BALANCING, c.TT_LEVIES]
            )
        ]
        cost += market_transactions_agent_other[c.TC_PRICE_IN].sum()
        revenue += market_transactions_agent_other[c.TC_PRICE_OUT].sum()

        agents_results[agent_id] = cost - revenue

    results.append(pd.Series(agents_results))

# Create the violin plot
plt.figure(figsize=(6, 4), layout='constrained')
plt.boxplot(results, labels=list(results_path.keys()))
plt.ylabel('Annual household bill [€]')
plt.xlabel('Market Design')
plt.tight_layout()
plt.savefig('figures/fig7_annual_billing.pdf')


plt.show()