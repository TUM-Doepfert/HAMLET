import os
from tqdm import tqdm
from hamlet import Creator, Executor, Analyzer

name = "./2_centralized_uniform_uniform_true"

path_configs = f"./{name}"
Creator(path_configs).new_scenario_from_grids(fill_from_config=False)

path_scenario = f"../scenarios/{name}"
Executor(path_scenario, num_workers=1).run()

