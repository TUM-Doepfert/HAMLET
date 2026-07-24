from hamlet import Creator, Executor, Analyzer

name = "simple_scenario"
path_configs = f"./{name}"

creator = Creator(path=path_configs)
creator.new_scenario_from_configs()
creator.new

# Path to the scenario created
path_scenario = f"../../scenarios/{name}"
# Instantiate Executor and run the simulation
executor = Executor(path_scenario, num_workers=1)
executor.run()

# Path to simulation results (you can add multiple results for plots that compare different scenarios)
path_results = {name: f"../../results/{name}"}
# Create the analyzer object
sim = Analyzer(path_results)
# Plot all meters data for the agents, i.e. when was energy produced and consumed
sim.agents.plot_all_meters_data(save_path=None)  # save_path is None by default