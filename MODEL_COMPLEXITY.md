# Model Complexity in HAMLET

This document explains how to calculate and interpret model complexity in the HAMLET framework.

## Overview

Model complexity in HAMLET is a measure of how intricate and computationally demanding a simulation scenario is. It takes into account various factors including:

1. **Agent Complexity**: The number and types of agents in the model
2. **Component Complexity**: The number and types of components per agent (e.g., PV, batteries, heat pumps)
3. **Controller Complexity**: The types of controllers used (rule-based, optimization-based, etc.)
4. **Forecasting Complexity**: The types of forecasting methods used
5. **Market Complexity**: The market interactions and strategies

Understanding model complexity can help with:
- Estimating computational requirements
- Comparing different scenarios
- Identifying potential bottlenecks
- Planning simulation experiments

## Calculating Model Complexity

### Using the Command-Line Script

The simplest way to calculate model complexity is to use the provided command-line script:

```bash
python calculate_complexity.py --scenario SCENARIO_NAME
```

Where `SCENARIO_NAME` is the name of the scenario you want to analyze (default: 'simple_scenario_rb').

The script will output the total complexity score and the component scores.

### Using the Analyzer API

You can also calculate complexity programmatically using the Analyzer API:

```python
from hamlet import Analyzer

# Path to simulation results
path_results = {'scenario_name': 'path/to/results'}

# Create the analyzer object
analyzer = Analyzer(path_results)

# Calculate complexity
complexity = analyzer.calculate_complexity()

# Access complexity metrics
total_complexity = complexity['total']
agent_complexity = complexity['agents']
component_complexity = complexity['components']
controller_complexity = complexity['controllers']
forecasting_complexity = complexity['forecasting']
market_complexity = complexity['markets']
```

## Interpreting Complexity Scores

The complexity scores are relative measures and should be interpreted as follows:

- **Total Complexity Score**: A weighted sum of all component scores. Higher values indicate more complex models.
- **Agent Complexity**: Reflects the number and diversity of agents. Higher values indicate more agents or more diverse agent types.
- **Component Complexity**: Reflects the number and diversity of components. Higher values indicate more components or more diverse component types.
- **Controller Complexity**: Reflects the sophistication of controllers. Rule-based controllers have lower scores than optimization-based controllers.
- **Forecasting Complexity**: Reflects the sophistication of forecasting methods. Perfect forecasting has a score of 0, while advanced methods like neural networks have higher scores.
- **Market Complexity**: Reflects the number and diversity of markets and market strategies.

## Complexity Weights

The following weights are used to calculate the total complexity score:

- Agents: 1.0
- Components: 1.0
- Controllers: 1.5
- Forecasting: 0.8
- Markets: 1.2

These weights reflect the relative importance of each component in determining the overall complexity of the model.

## Component Complexity Scores

### Controller Types
- Rule-based (rb): 1.0
- Optimization-based: 2.0
- Reinforcement Learning (rl): 3.0
- None: 0.0

### Forecasting Methods
- Perfect: 0.0
- Naive: 0.5
- Average: 0.7
- Smoothed: 0.8
- SARMA: 1.5
- Random Forest Regressor (rfr): 1.8
- Convolutional Neural Network (cnn): 2.0
- Recurrent Neural Network (rnn): 2.2
- ARIMA: 1.7
- Weather-based: 1.0
- Arrival-based: 0.6
- Flat: 0.3
- None: 0.0

### Market Strategies
- Zero Intelligence (zi): 1.0
- Linear: 1.5
- Retailer: 0.8
- None: 0.0

## Example

For a simple scenario with:
- 1 agent type (SFH)
- 3 components per agent (PV, battery, heat pump)
- Rule-based controllers
- Naive forecasting
- Retailer market strategy

The complexity scores might be:
- Agent Complexity: 1.5
- Component Complexity: 3.0
- Controller Complexity: 1.0
- Forecasting Complexity: 0.5
- Market Complexity: 0.8
- Total Complexity Score: 6.8

## Limitations

The complexity calculation is based on the configuration files and does not take into account runtime behavior or actual computational requirements. It is a heuristic measure and should be used as a guide rather than an absolute metric.