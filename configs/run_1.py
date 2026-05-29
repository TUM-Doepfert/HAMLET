import os
from hamlet import Creator, Executor, Analyzer

name = "1_centralized_uniform_uniform_false"

# DON'T FORGET TO COMMENT IN THE PARTS IN THE COMPONENTS RTC
input('Make sure you have set the RTC parameters in the components. Press Enter to continue...')

method = 'pycharm' # 'cmd' or 'pycharm'
match method:
    case 'pycharm':
        # Define paths relative to the current script location
        path_configs = f"./{name}"
        path_scenario = f"../scenarios/{name}"
        path_results = f"../results/{name}"
    case 'cmd':
        input('Press Enter if you have adjusted the paths in setup.py otherwise press Ctrl+C to abort...')
        # Define the project root
        project_root = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
        os.environ["PROJECT_ROOT"] = project_root  # Optional: Set as environment variable

        # Use absolute paths for all file/directory references
        path_configs = os.path.join(project_root, "configs", name)
        path_scenario = os.path.join(project_root, "scenarios", name)
        path_results = os.path.join(project_root, "results", name)
    case _:
        raise ValueError(f'Method {method} not recognized')

# Create scenario, run executor, analyze results
Creator(path_configs).new_scenario_from_files()
Executor(path_scenario, num_workers=1).run()
#sim = Analyzer({name: path_results})
#sim.agents.plot_all_meters_data()
#sim.agents.plot_load_duration_curve()
#sim.agents.plot_load_duration_curve(absolute=True)
