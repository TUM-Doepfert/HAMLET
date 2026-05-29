import pandas as pd
import os
import json
from tqdm import tqdm
import math

def main(path: str) -> None:
    agents = os.path.join(path, "agents", "sfh")
    dfs = []
    for agent in tqdm(os.listdir(agents)):
        path_agent = os.path.join(agents, agent)
        info = {}
        info['agent'] = agent
        # Get heat pump size
        with open(os.path.join(path_agent, 'plants.json'), 'r') as f:
            plants = json.load(f)
            for plant_id, plant in plants.items():
                if plant['type'] == 'hp':
                    info['hp_size'] = int(plant['sizing']['power'])
        # Get peak heat demand
        df_loads = pd.read_feather(os.path.join(path_agent, 'timeseries.ft'))
        # Select columns that contain 'heat' or 'dhw' but exclude 'COP100' columns
        heat_dhw_cols = [col for col in df_loads.columns
                         if ('heat' in col.lower() or 'dhw' in col.lower())
                         and 'COP100' not in col]

        if heat_dhw_cols:
            # Sum heat and dhw columns row-wise and find the maximum
            row_sums = df_loads[heat_dhw_cols].sum(axis=1)
            info['peak_heat_demand'] = row_sums.max()
        else:
            info['peak_heat_demand'] = 0

        dfs.append(info)

    results = pd.DataFrame(dfs)
    results['hp_demand_ratio'] = results['hp_size'] / results['peak_heat_demand']
    results['min_hp_factor'] = (1 / results['hp_demand_ratio']).round(2)
    results.to_csv('hp_sizing_results.csv', index=False)

if __name__ == '__main__':
    path = os.path.join('.', 'scenarios', '1_centralized_uniform_uniform_false')
    print(os.listdir(path))
    main(path)
