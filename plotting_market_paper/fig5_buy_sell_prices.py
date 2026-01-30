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
result_df_sell = []
result_df_buy = []

for scenario in results_path.keys():
    market_transactions = pd.read_feather(os.path.join(results_path[scenario],
                                                   'markets/electricity/intraday/market_transactions.ft'))
    market_transactions = market_transactions[market_transactions[c.TC_ID_AGENT] != 'retailer']

    # only take actual price
    market_transactions = market_transactions[market_transactions[c.TC_TIMESTAMP] == market_transactions[c.TC_TIMESTAMP]]

    # for buy, sum it with grid fees and levies
    buy_series = market_transactions.groupby([c.TC_TIMESTAMP, c.TC_ID_AGENT]).sum(c.TC_PRICE_PU_IN)[c.TC_PRICE_PU_IN] / 100
    buy_series = buy_series[buy_series != 0]
    result_df_buy.append(buy_series)

    sell_series = market_transactions.groupby([c.TC_TIMESTAMP, c.TC_ID_AGENT]).sum(c.TC_PRICE_PU_OUT)[c.TC_PRICE_PU_OUT] / 100
    sell_series = sell_series[sell_series != 0]
    result_df_sell.append(sell_series)

    scenario_num += 1

# Create the violin plot
plt.figure(figsize=(6, 4), layout='constrained')
plt.boxplot(result_df_buy, labels=list(results_path.keys()))
plt.ylabel('Price [ct/kWh]')
plt.xlabel('Market Design')
plt.tight_layout()
plt.savefig('figures/fig5a_buy_price.pdf')

plt.figure(figsize=(6, 4), layout='constrained')
plt.boxplot(result_df_sell, labels=list(results_path.keys()))
plt.ylabel('Price [ct/kWh]')
plt.xlabel('Market Design')
plt.tight_layout()
plt.savefig('figures/fig5b_sell_price.pdf')

plt.show()