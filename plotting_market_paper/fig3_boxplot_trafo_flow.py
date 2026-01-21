import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
import os
plt.rcParams['ps.useafm'] = True
plt.rcParams["font.family"] = "Times New Roman"
plt.rcParams['pdf.fonttype'] = 42


def trafo_loading_directional(path: str) -> pd.DataFrame:
    res_trafo = pd.read_csv(os.path.join(path, 'grids/electricity/res_trafo.csv'), index_col=1).rename(
        columns={'Unnamed: 0': 'trafo'})[['trafo', 'p_lv_mw']]
    res_trafo.drop(columns=['trafo'], inplace=True)
    res_trafo.index = pd.DatetimeIndex(res_trafo.index)
    res_trafo = res_trafo[~res_trafo.index.duplicated(keep='last')]

    return res_trafo


results_path = {
    '1': '../results_paper_market/1_centralized_uniform_uniform_false',
    '2': '../results_paper_market/2_centralized_uniform_uniform_true',
    '3': '../results_paper_market/3_centralized_dynamic_uniform_true',
    '4': '../results_paper_market/4_centralized_levels_uniform_true',
    '5': '../results_paper_market/5_centralized_levels_levels_true',
    '6': '../results_paper_market/6_centralized_levels_dynamic_true',
    '7': '../results_paper_market/7_decentralized_levels_levels_true',
    '8': '../results_paper_market/8_decentralized_levels_dynamic_true'}

scenario_num = 0
results_df = pd.DataFrame(columns=list(results_path.keys()))


for scenario in results_path.keys():
    trafo_loading = trafo_loading_directional(results_path[scenario])
    results_df[scenario] = trafo_loading.abs() * 1000
    scenario_num += 1

# Create the violin plot
plt.figure(figsize=(6, 4), layout='constrained')
sns.boxplot(data=results_df)
plt.ylabel('Net Power Flow [kW]')
plt.xlabel('Market Design')
plt.tight_layout()
plt.show()
plt.savefig('figures/fig3_trafo_power.pdf')
