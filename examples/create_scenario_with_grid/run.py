import sys
sys.path.insert(1, '../../')

from hamlet import Creator, Executor

name = "scenario_with_grid"
# path_configs = f"./{name}"
# creator = Creator(path=path_configs)
# creator.new_scenario_from_grids()

path_scenario = f"../../scenarios/{name}"
executor = Executor(path_scenario, num_workers=1)
executor.run()
