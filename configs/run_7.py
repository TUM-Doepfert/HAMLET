import os
from tqdm import tqdm
from hamlet import Creator, Executor, Analyzer

name = "./7_decentralized_levels_levels_true"

path_configs = f"./{name}"
Creator(path_configs).new_scenario_from_grids(fill_from_config=False)

path_scenario = f"../../scenarios/{name}"
Executor(path_scenario).execute()

