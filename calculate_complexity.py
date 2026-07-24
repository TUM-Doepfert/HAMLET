#!/usr/bin/env python3
"""
Script to calculate the complexity of a HAMLET model.

This script loads a scenario and calculates its complexity using the
ComplexityCalculator implemented in the hamlet.analyzer.complexity module.
"""

import os
import sys
import argparse
from hamlet import Analyzer


def main():
    """
    Main function to calculate model complexity.
    """
    # Parse command line arguments
    parser = argparse.ArgumentParser(description='Calculate the complexity of a HAMLET model.')
    parser.add_argument('--scenario', type=str, default='simple_scenario_rb',
                        help='Name of the scenario to analyze (default: simple_scenario_rb)')
    args = parser.parse_args()

    # Path to simulation results
    scenario_name = args.scenario
    results_path = os.path.join('results', scenario_name)

    # Check if the results directory exists
    if not os.path.exists(results_path):
        print(f"Error: Results directory '{results_path}' not found.")
        print("Please make sure the scenario has been run before calculating complexity.")
        sys.exit(1)

    # Create the analyzer object
    path_results = {scenario_name: results_path}
    analyzer = Analyzer(path_results)

    # Calculate complexity
    complexity = analyzer.calculate_complexity()

    # Print complexity metrics
    print("\nModel Complexity Metrics:")
    print("=" * 50)
    print(f"Total Complexity Score: {complexity['total']:.2f}")
    print("-" * 50)
    print("Component Scores:")
    print(f"  Agents:       {complexity['agents']:.2f}")
    print(f"  Components:   {complexity['components']:.2f}")
    print(f"  Controllers:  {complexity['controllers']:.2f}")
    print(f"  Forecasting:  {complexity['forecasting']:.2f}")
    print(f"  Markets:      {complexity['markets']:.2f}")
    print("=" * 50)

    return 0


if __name__ == "__main__":
    sys.exit(main())