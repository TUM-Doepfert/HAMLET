import os
from tqdm import tqdm
from hamlet import Creator, Executor, Analyzer

def create_scenarios(scenarios: list) -> None:
    for scenario in tqdm(scenarios):
        Creator(scenario).new_scenario_from_grids()

def execute_scenarios(scenarios: list) -> None:
    for scenario in tqdm(scenarios):
        Executor(scenario).execute()

def analyze_scenarios(scenarios: list) -> None:
    for scenario in tqdm(scenarios):
        analyzer = Analyzer(scenario)


def main(scenarios) -> None:
    print('***Create***')
    create_scenarios(scenarios)
    print('***Execute***')
    execute_scenarios(scenarios)
    exit()
    print('***Analyze***')
    # analyze_scenarios(scenarios)


if __name__ == '__main__':
    scenarios = next(os.walk(os.getcwd()))[1]
    print(scenarios)
    exit()
    main(scenarios)
